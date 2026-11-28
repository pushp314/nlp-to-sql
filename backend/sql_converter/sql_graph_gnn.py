"""
SQL Query Graph construction, Graph-Contrastive GNN Encoder, and Cosine Similarity.

Implements the graph-based demonstration-selection signal described in:
Thakur et al. (April 2025), "Adaptive Demonstration Selection with Reinforcement
Feedback for Enhanced Text-to-SQL Generation", Sections A & B (pp. 13199-13200).

Design choices documented where the paper leaves details open:
  - Graph schema: Typed directed graph with nodes for SQL clauses, operators/
    aggregations, table references, and column references, plus typed edges
    (CLAUSE_CONTAINS, JOIN_EDGE, FILTER_ON, AGGREGATES, SUBQUERY_OF, COL_OF_TABLE).
  - GNN architecture: 2-layer relation-aware message-passing encoder with
    mean+max graph readout and L2-normalized 64-dim projection head.
  - Training objective: Symmetric InfoNCE (NT-Xent) graph-contrastive loss
    with stochastic edge/feature dropout and structural pattern positives
    computed strictly on the training demonstration pool.
  - Intermediate baseline: HeuristicGraphHistogramSimilarity (explicitly named
    fallback/baseline over normalized node-type & edge-type histograms).
"""

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False

try:
    import networkx as nx

    NETWORKX_AVAILABLE = True
except ImportError:
    NETWORKX_AVAILABLE = False


CHECKPOINT_DIR = Path(__file__).resolve().parent / "checkpoints"
DEFAULT_CHECKPOINT_PATH = CHECKPOINT_DIR / "sql_gnn_encoder.pt"

NODE_TYPES = [
    "CLAUSE:SELECT",
    "CLAUSE:FROM",
    "CLAUSE:JOIN",
    "CLAUSE:WHERE",
    "CLAUSE:GROUP_BY",
    "CLAUSE:HAVING",
    "CLAUSE:ORDER_BY",
    "CLAUSE:LIMIT",
    "CLAUSE:SUBQUERY",
    "CLAUSE:CTE",
    "CLAUSE:SET_OP",
    "OP:EQ",
    "OP:NEQ",
    "OP:GT",
    "OP:LT",
    "OP:GTE",
    "OP:LTE",
    "OP:LIKE",
    "OP:IN",
    "OP:AND",
    "OP:OR",
    "OP:NOT",
    "OP:ARITH",
    "AGG:COUNT",
    "AGG:SUM",
    "AGG:AVG",
    "AGG:MIN",
    "AGG:MAX",
    "REF:TABLE",
    "REF:COLUMN",
    "REF:LITERAL",
    "OTHER",
]
NODE_TYPE_TO_IDX = {name: i for i, name in enumerate(NODE_TYPES)}

EDGE_TYPES = [
    "CLAUSE_CONTAINS",
    "JOIN_EDGE",
    "FILTER_ON",
    "AGGREGATES",
    "SUBQUERY_OF",
    "COL_OF_TABLE",
    "PREDICATE_OP",
]
EDGE_TYPE_TO_IDX = {name: i for i, name in enumerate(EDGE_TYPES)}


@dataclass
class SQLQueryGraph:
    """Typed graph representation of a SQL query."""

    nodes: List[Dict[str, Any]]
    edges: List[Tuple[int, int, str]]
    parse_ok: bool
    error: Optional[str] = None

    def summary(self) -> Dict[str, Any]:
        return {
            "num_nodes": len(self.nodes),
            "num_edges": len(self.edges),
            "parse_ok": self.parse_ok,
        }


def _op_node_type(node: exp.Expression) -> str:
    if isinstance(node, exp.EQ):
        return "OP:EQ"
    if isinstance(node, exp.NEQ):
        return "OP:NEQ"
    if isinstance(node, exp.GT):
        return "OP:GT"
    if isinstance(node, exp.LT):
        return "OP:LT"
    if isinstance(node, exp.GTE):
        return "OP:GTE"
    if isinstance(node, exp.LTE):
        return "OP:LTE"
    if isinstance(node, (exp.Like, exp.ILike)):
        return "OP:LIKE"
    if isinstance(node, exp.In):
        return "OP:IN"
    if isinstance(node, exp.And):
        return "OP:AND"
    if isinstance(node, exp.Or):
        return "OP:OR"
    if isinstance(node, exp.Not):
        return "OP:NOT"
    if isinstance(node, (exp.Add, exp.Sub, exp.Mul, exp.Div)):
        return "OP:ARITH"
    if isinstance(node, exp.Count):
        return "AGG:COUNT"
    if isinstance(node, exp.Sum):
        return "AGG:SUM"
    if isinstance(node, exp.Avg):
        return "AGG:AVG"
    if isinstance(node, exp.Min):
        return "AGG:MIN"
    if isinstance(node, exp.Max):
        return "AGG:MAX"
    return "OTHER"


def build_sql_query_graph(
    sql: str,
    schema: Optional[Dict[str, Any]] = None,
    dialect: str = "sqlite",
) -> SQLQueryGraph:
    """
    Convert a SQL statement into a typed query graph with nodes for clauses,
    operators/aggregations, tables, and column references, plus typed edges.
    """
    cleaned = (sql or "").strip().rstrip(";").strip()
    if not cleaned:
        return SQLQueryGraph(nodes=[], edges=[], parse_ok=False, error="Empty SQL")

    try:
        tree = sqlglot.parse_one(cleaned, read=dialect)
    except ParseError as exc:
        return SQLQueryGraph(nodes=[], edges=[], parse_ok=False, error=str(exc))

    nodes: List[Dict[str, Any]] = []
    edges: List[Tuple[int, int, str]] = []
    ref_lookup: Dict[Tuple[str, str], int] = {}

    schema_tables = (schema or {}).get("tables", {})
    fk_cols = {
        (rel.get("source_table", "").lower(), rel.get("source_column", "").lower())
        for rel in (schema or {}).get("relationships", [])
    }

    def add_node(node_type: str, label: str, depth: int = 0, extra: Optional[List[float]] = None) -> int:
        idx = len(nodes)
        feats = extra or [0.0, 0.0, 0.0, 0.0]
        nodes.append(
            {
                "id": idx,
                "type": node_type if node_type in NODE_TYPE_TO_IDX else "OTHER",
                "type_idx": NODE_TYPE_TO_IDX.get(node_type, NODE_TYPE_TO_IDX["OTHER"]),
                "label": label,
                "depth": float(min(depth, 8)) / 8.0,
                "extra_feats": feats,
            }
        )
        return idx

    def get_or_add_ref(kind: str, name: str, depth: int) -> int:
        key = (kind, name.lower())
        if key in ref_lookup:
            return ref_lookup[key]
        is_pk = 1.0 if name.lower() == "id" else 0.0
        is_fk = 1.0 if (name.lower().endswith("_id") or any(col == name.lower() for _, col in fk_cols)) else 0.0
        is_known = 1.0 if (kind == "REF:TABLE" and name in schema_tables) else 0.0
        idx = add_node(kind, name, depth=depth, extra=[is_pk, is_fk, is_known, 0.0])
        ref_lookup[key] = idx
        return idx

    def attach_col_refs(subtree: exp.Expression, parent_idx: int, edge_type: str, depth: int) -> None:
        for col in subtree.find_all(exp.Column):
            col_name = col.name or "col"
            table_part = col.table or ""
            col_idx = get_or_add_ref("REF:COLUMN", f"{table_part}.{col_name}" if table_part else col_name, depth)
            edges.append((parent_idx, col_idx, edge_type))
            if table_part:
                tbl_idx = get_or_add_ref("REF:TABLE", table_part, depth)
                edges.append((col_idx, tbl_idx, "COL_OF_TABLE"))

    def walk_select(select_node: exp.Select, parent_clause_idx: Optional[int], depth: int) -> None:
        sel_idx = add_node("CLAUSE:SELECT", "SELECT", depth=depth)
        if parent_clause_idx is not None:
            sub_idx = add_node("CLAUSE:SUBQUERY", "SUBQUERY", depth=depth)
            edges.append((sub_idx, parent_clause_idx, "SUBQUERY_OF"))
            edges.append((sub_idx, sel_idx, "CLAUSE_CONTAINS"))

        # SELECT projections & aggregations
        for proj in select_node.expressions:
            for agg in proj.find_all(exp.AggFunc):
                agg_idx = add_node(_op_node_type(agg), type(agg).__name__.upper(), depth=depth + 1)
                edges.append((sel_idx, agg_idx, "CLAUSE_CONTAINS"))
                attach_col_refs(agg, agg_idx, "AGGREGATES", depth + 2)
            attach_col_refs(proj, sel_idx, "CLAUSE_CONTAINS", depth + 1)

        # FROM tables
        from_clause = select_node.args.get("from_")
        if from_clause is not None:
            from_idx = add_node("CLAUSE:FROM", "FROM", depth=depth + 1)
            edges.append((sel_idx, from_idx, "CLAUSE_CONTAINS"))
            for tbl in from_clause.find_all(exp.Table):
                tbl_idx = get_or_add_ref("REF:TABLE", tbl.name or "table", depth + 2)
                edges.append((from_idx, tbl_idx, "CLAUSE_CONTAINS"))

        # JOINs
        for join in select_node.args.get("joins") or []:
            join_idx = add_node("CLAUSE:JOIN", "JOIN", depth=depth + 1)
            edges.append((sel_idx, join_idx, "CLAUSE_CONTAINS"))
            if join.this:
                for tbl in join.this.find_all(exp.Table):
                    tbl_idx = get_or_add_ref("REF:TABLE", tbl.name or "table", depth + 2)
                    edges.append((join_idx, tbl_idx, "JOIN_EDGE"))
            on_expr = join.args.get("on")
            if on_expr is not None:
                attach_col_refs(on_expr, join_idx, "JOIN_EDGE", depth + 2)

        # WHERE
        where_clause = select_node.args.get("where")
        if where_clause is not None:
            where_idx = add_node("CLAUSE:WHERE", "WHERE", depth=depth + 1)
            edges.append((sel_idx, where_idx, "CLAUSE_CONTAINS"))
            for op in where_clause.find_all(
                exp.EQ, exp.NEQ, exp.GT, exp.LT, exp.GTE, exp.LTE, exp.Like, exp.In, exp.And, exp.Or, exp.Not
            ):
                op_idx = add_node(_op_node_type(op), type(op).__name__.upper(), depth=depth + 2)
                edges.append((where_idx, op_idx, "PREDICATE_OP"))
                attach_col_refs(op, op_idx, "FILTER_ON", depth + 3)

        # GROUP BY
        group_clause = select_node.args.get("group")
        if group_clause is not None:
            grp_idx = add_node("CLAUSE:GROUP_BY", "GROUP_BY", depth=depth + 1)
            edges.append((sel_idx, grp_idx, "CLAUSE_CONTAINS"))
            attach_col_refs(group_clause, grp_idx, "CLAUSE_CONTAINS", depth + 2)

        # HAVING
        having_clause = select_node.args.get("having")
        if having_clause is not None:
            hav_idx = add_node("CLAUSE:HAVING", "HAVING", depth=depth + 1)
            edges.append((sel_idx, hav_idx, "CLAUSE_CONTAINS"))
            for agg in having_clause.find_all(exp.AggFunc):
                agg_idx = add_node(_op_node_type(agg), type(agg).__name__.upper(), depth=depth + 2)
                edges.append((hav_idx, agg_idx, "PREDICATE_OP"))
                attach_col_refs(agg, agg_idx, "AGGREGATES", depth + 3)

        # ORDER BY
        order_clause = select_node.args.get("order")
        if order_clause is not None:
            ord_idx = add_node("CLAUSE:ORDER_BY", "ORDER_BY", depth=depth + 1)
            edges.append((sel_idx, ord_idx, "CLAUSE_CONTAINS"))
            attach_col_refs(order_clause, ord_idx, "CLAUSE_CONTAINS", depth + 2)

        # LIMIT
        limit_clause = select_node.args.get("limit")
        if limit_clause is not None:
            lim_idx = add_node("CLAUSE:LIMIT", "LIMIT", depth=depth + 1)
            edges.append((sel_idx, lim_idx, "CLAUSE_CONTAINS"))

        # Nested subqueries inside this SELECT
        for sub_sel in select_node.find_all(exp.Select):
            if sub_sel is not select_node:
                # Only process direct nested selects whose nearest ancestor Select is select_node
                parent = sub_sel.find_ancestor(exp.Select)
                if parent is select_node:
                    walk_select(sub_sel, parent_clause_idx=sel_idx, depth=depth + 1)

    if isinstance(tree, exp.Select):
        walk_select(tree, parent_clause_idx=None, depth=0)
    else:
        root_type = "CLAUSE:SET_OP" if isinstance(tree, (exp.Union, exp.Intersect, exp.Except)) else "OTHER"
        root_idx = add_node(root_type, type(tree).__name__.upper(), depth=0)
        for sel in tree.find_all(exp.Select):
            if sel.find_ancestor(exp.Select) is None:
                walk_select(sel, parent_clause_idx=root_idx, depth=1)

    if NETWORKX_AVAILABLE and nodes:
        g = nx.DiGraph()
        for n in nodes:
            g.add_node(n["id"], type=n["type"])
        for u, v, etype in edges:
            g.add_edge(u, v, type=etype)
        # Compute normalized degree centrality as 4th structural feature
        max_deg = max((d for _, d in g.degree()), default=1) or 1
        for n in nodes:
            n["extra_feats"][3] = float(g.degree(n["id"])) / float(max_deg)

    return SQLQueryGraph(nodes=nodes, edges=edges, parse_ok=True)


def heuristic_graph_histogram_vector(graph: SQLQueryGraph) -> np.ndarray:
    """
    Named intermediate baseline: HeuristicGraphHistogramSimilarity.
    Produces an L2-normalized histogram over node types and edge types.
    """
    vec = np.zeros(len(NODE_TYPES) + len(EDGE_TYPES), dtype=np.float32)
    for n in graph.nodes:
        vec[n["type_idx"]] += 1.0
    offset = len(NODE_TYPES)
    for _, _, etype in graph.edges:
        e_idx = EDGE_TYPE_TO_IDX.get(etype, 0)
        vec[offset + e_idx] += 1.0
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec


def cosine_similarity_unit(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """Cosine similarity mapped monotonically from [-1, 1] -> [0, 1]."""
    na = float(np.linalg.norm(vec_a))
    nb = float(np.linalg.norm(vec_b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    cos = float(np.dot(vec_a, vec_b) / (na * nb))
    cos = max(-1.0, min(1.0, cos))
    return round((cos + 1.0) / 2.0, 6)


if TORCH_AVAILABLE:

    class RelationalMessagePassingLayer(nn.Module):
        """Edge-type-conditioned residual message-passing GNN layer."""

        def __init__(self, hidden_dim: int, num_edge_types: int):
            super().__init__()
            self.self_proj = nn.Linear(hidden_dim, hidden_dim)
            self.edge_emb = nn.Embedding(num_edge_types, hidden_dim)
            self.msg_proj = nn.Linear(hidden_dim * 2, hidden_dim)
            self.norm = nn.LayerNorm(hidden_dim)

        def forward(
            self,
            h: torch.Tensor,
            edge_index: torch.Tensor,
            edge_types: torch.Tensor,
        ) -> torch.Tensor:
            num_nodes = h.size(0)
            agg = torch.zeros_like(h)
            if edge_index.numel() > 0:
                src = edge_index[0]
                dst = edge_index[1]
                e_feat = self.edge_emb(edge_types)
                msgs = F.relu(self.msg_proj(torch.cat([h[src], e_feat], dim=-1)))
                agg.index_add_(0, dst, msgs)
                deg = torch.zeros(num_nodes, device=h.device, dtype=h.dtype)
                deg.index_add_(0, dst, torch.ones(dst.size(0), device=h.device, dtype=h.dtype))
                agg = agg / deg.clamp(min=1.0).unsqueeze(-1)
            out = self.self_proj(h) + agg
            return self.norm(F.relu(out) + h)


    class SQLGraphGNN(nn.Module):
        """
        2-layer Message-Passing GNN encoder producing L2-normalized 64-dim
        embeddings for typed SQL query graphs.
        """

        def __init__(
            self,
            num_node_types: int = len(NODE_TYPES),
            num_edge_types: int = len(EDGE_TYPES),
            hidden_dim: int = 64,
            out_dim: int = 64,
        ):
            super().__init__()
            self.node_emb = nn.Embedding(num_node_types, 32)
            self.feat_proj = nn.Linear(32 + 5, hidden_dim)
            self.layer1 = RelationalMessagePassingLayer(hidden_dim, num_edge_types)
            self.layer2 = RelationalMessagePassingLayer(hidden_dim, num_edge_types)
            self.readout_head = nn.Sequential(
                nn.Linear(hidden_dim * 2, hidden_dim),
                nn.ReLU(),
                nn.Linear(hidden_dim, out_dim),
            )

        def forward(
            self,
            node_types: torch.Tensor,
            node_cont: torch.Tensor,
            edge_index: torch.Tensor,
            edge_types: torch.Tensor,
        ) -> torch.Tensor:
            if node_types.numel() == 0:
                return torch.zeros(self.readout_head[-1].out_features, device=node_types.device)
            x = torch.cat([self.node_emb(node_types), node_cont], dim=-1)
            h = F.relu(self.feat_proj(x))
            h = self.layer1(h, edge_index, edge_types)
            h = self.layer2(h, edge_index, edge_types)
            mean_pool = h.mean(dim=0)
            max_pool = h.max(dim=0).values
            emb = self.readout_head(torch.cat([mean_pool, max_pool], dim=-1))
            return F.normalize(emb, p=2, dim=-1)


def _graph_to_tensors(
    graph: SQLQueryGraph,
    edge_dropout: float = 0.0,
    rng: Optional[np.random.Generator] = None,
):
    if not graph.nodes:
        return (
            torch.zeros(0, dtype=torch.long),
            torch.zeros((0, 5), dtype=torch.float32),
            torch.zeros((2, 0), dtype=torch.long),
            torch.zeros(0, dtype=torch.long),
        )

    n_types = torch.tensor([n["type_idx"] for n in graph.nodes], dtype=torch.long)
    cont_rows = [[n["depth"], *n["extra_feats"]] for n in graph.nodes]
    n_cont = torch.tensor(cont_rows, dtype=torch.float32)

    # Bidirectional message passing over typed edges
    directed_edges: List[Tuple[int, int, int]] = []
    for u, v, etype in graph.edges:
        if edge_dropout > 0.0 and rng is not None and rng.random() < edge_dropout:
            continue
        e_idx = EDGE_TYPE_TO_IDX.get(etype, 0)
        directed_edges.append((u, v, e_idx))
        directed_edges.append((v, u, e_idx))

    if not directed_edges:
        edge_index = torch.zeros((2, 0), dtype=torch.long)
        edge_types = torch.zeros(0, dtype=torch.long)
    else:
        edge_index = torch.tensor(
            [[e[0] for e in directed_edges], [e[1] for e in directed_edges]],
            dtype=torch.long,
        )
        edge_types = torch.tensor([e[2] for e in directed_edges], dtype=torch.long)

    return n_types, n_cont, edge_index, edge_types


def _structural_pattern_signature(sql: str) -> str:
    """Coarse structural signature used to form weak positive pairs in InfoNCE."""
    try:
        t = sqlglot.parse_one(sql.strip().rstrip(";"), read="sqlite")
    except ParseError:
        return "invalid"
    flags = [
        "J" if t.find(exp.Join) else "-",
        "A" if t.find(exp.AggFunc) else "-",
        "G" if t.find(exp.Group) else "-",
        "H" if t.find(exp.Having) else "-",
        "S" if len(list(t.find_all(exp.Select))) > 1 else "-",
        "W" if t.find(exp.Where) else "-",
        "O" if t.find(exp.Order) else "-",
        "L" if t.find(exp.Limit) else "-",
    ]
    return "".join(flags)


def train_sql_gnn_encoder(
    train_examples: List[Dict[str, Any]],
    checkpoint_path: Path = DEFAULT_CHECKPOINT_PATH,
    epochs: int = 80,
    lr: float = 2e-3,
    temperature: float = 0.15,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Reproducibly train SQLGraphGNN via InfoNCE graph-contrastive learning on
    `train`-split demonstrations ONLY, saving weights and training metadata.
    """
    if not TORCH_AVAILABLE:
        raise RuntimeError("PyTorch is required to train SQLGraphGNN.")

    for ex in train_examples:
        if ex.get("source_split", "train") != "train":
            raise ValueError(f"Leakage guard: non-train example {ex.get('example_id')} passed to GNN trainer.")

    torch.manual_seed(seed)
    np.random.seed(seed)
    rng = np.random.default_rng(seed)

    graphs = [build_sql_query_graph(ex["sql"]) for ex in train_examples]
    valid_pairs = [(ex, g) for ex, g in zip(train_examples, graphs) if g.parse_ok and g.nodes]
    if len(valid_pairs) < 2:
        raise ValueError("Need at least 2 valid SQL graphs to train contrastive GNN.")

    sigs = [_structural_pattern_signature(ex["sql"]) for ex, _ in valid_pairs]

    model = SQLGraphGNN()
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    loss_history: List[float] = []

    model.train()
    n = len(valid_pairs)
    for _epoch in range(epochs):
        optimizer.zero_grad()
        z1_list = []
        z2_list = []
        for idx, (_ex, g) in enumerate(valid_pairs):
            # View 1: slight edge dropout on anchor graph
            t1 = _graph_to_tensors(g, edge_dropout=0.12, rng=rng)
            z1_list.append(model(*t1))

            # View 2: same-signature positive partner (70%) or augmented anchor (30%)
            same_sig_indices = [j for j, s in enumerate(sigs) if s == sigs[idx] and j != idx]
            if same_sig_indices and rng.random() < 0.7:
                partner_idx = int(rng.choice(same_sig_indices))
                t2 = _graph_to_tensors(valid_pairs[partner_idx][1], edge_dropout=0.10, rng=rng)
            else:
                t2 = _graph_to_tensors(g, edge_dropout=0.20, rng=rng)
            z2_list.append(model(*t2))

        z1 = torch.stack(z1_list, dim=0)
        z2 = torch.stack(z2_list, dim=0)
        logits = (z1 @ z2.T) / temperature
        labels = torch.arange(n, dtype=torch.long)
        loss = 0.5 * (F.cross_entropy(logits, labels) + F.cross_entropy(logits.T, labels))
        loss.backward()
        optimizer.step()
        loss_history.append(round(float(loss.item()), 5))

    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    pool_hash = hashlib.sha256(
        json.dumps([ex.get("example_id", ex["sql"]) for ex, _ in valid_pairs], sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]

    metadata = {
        "architecture": "SQLGraphGNN(2-layer relational message passing, hidden=64, out=64)",
        "objective": "Symmetric InfoNCE (NT-Xent) graph-contrastive loss",
        "seed": seed,
        "epochs": epochs,
        "lr": lr,
        "temperature": temperature,
        "train_examples_count": n,
        "train_pool_hash": pool_hash,
        "source_split_enforced": "train",
        "initial_loss": loss_history[0],
        "final_loss": loss_history[-1],
    }

    torch.save({"state_dict": model.state_dict(), "metadata": metadata}, checkpoint_path)
    return {"checkpoint_path": str(checkpoint_path), "metadata": metadata, "loss_history": loss_history}


class SQLGraphEncoderService:
    """
    Loads the trained SQLGraphGNN checkpoint when available and falls back
    transparently to HeuristicGraphHistogramSimilarity if weights are absent.
    """

    def __init__(self, checkpoint_path: Path = DEFAULT_CHECKPOINT_PATH):
        self.checkpoint_path = Path(checkpoint_path)
        self.model: Optional[Any] = None
        self.status: str = "heuristic_graph_histogram_baseline"
        self.metadata: Dict[str, Any] = {}
        self._load_checkpoint()

    def _load_checkpoint(self) -> None:
        if not TORCH_AVAILABLE:
            self.status = "heuristic_graph_histogram_baseline (torch_unavailable)"
            return
        if not self.checkpoint_path.exists():
            self.status = "heuristic_graph_histogram_baseline (checkpoint_missing)"
            return

        payload = torch.load(self.checkpoint_path, map_location="cpu", weights_only=True)
        model = SQLGraphGNN()
        model.load_state_dict(payload["state_dict"])
        model.eval()
        self.model = model
        self.metadata = payload.get("metadata", {})
        self.status = "trained_gnn_checkpoint"

    def encode_sql(self, sql: str, schema: Optional[Dict[str, Any]] = None, dialect: str = "sqlite") -> np.ndarray:
        graph = build_sql_query_graph(sql, schema=schema, dialect=dialect)
        return self.encode_graph(graph)

    def encode_graph(self, graph: SQLQueryGraph) -> np.ndarray:
        if self.model is not None and TORCH_AVAILABLE and graph.nodes:
            with torch.no_grad():
                tensors = _graph_to_tensors(graph, edge_dropout=0.0)
                emb = self.model(*tensors)
                return emb.cpu().numpy().astype(np.float32)
        return heuristic_graph_histogram_vector(graph)

    def similarity(self, vec_a: np.ndarray, vec_b: np.ndarray) -> float:
        return cosine_similarity_unit(vec_a, vec_b)
