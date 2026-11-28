"""
Leak-Free Worked Demonstration Index and Adaptive Retrieval Engine.

Implements Section B of Thakur et al. (April 2025):
  - Indexes complete worked Question-SQL pairs ONLY from `source_split == "train"`.
  - Computes AST pq-gram structural similarity and GNN graph cosine similarity.
  - Supports deterministic hybrid weighting:
        score = w_struct * sim_ast + w_graph * sim_graph
  - Deduplicates demonstrations and packs them within a strict context budget.
"""

import json
import random
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from .sql_ast_pqgram import analyze_sql_ast, pq_gram_similarity
from .sql_graph_gnn import SQLGraphEncoderService, build_sql_query_graph


FIXTURE_PATH = Path(__file__).resolve().parent.parent / "eval" / "fixtures" / "ads_demo_fixture.json"

DEFAULT_W_STRUCT = 0.45
DEFAULT_W_GRAPH = 0.55
DEFAULT_TOP_K = 3


def estimate_tokens(text: str) -> int:
    """Fast deterministic token estimator (~4 chars per token for SQL/English)."""
    return max(1, (len(text) + 3) // 4)


@dataclass
class DemoRecord:
    example_id: str
    source_split: str
    db_id: str
    question: str
    sql: str
    schema: Dict[str, Any]
    pq_grams: Counter
    graph_embedding: np.ndarray
    structural_tags: Dict[str, bool]


@dataclass
class RetrievedDemo:
    example_id: str
    source_split: str
    db_id: str
    question: str
    sql: str
    struct_score: float
    graph_score: float
    hybrid_score: float
    selection_reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "example_id": self.example_id,
            "source_split": self.source_split,
            "db_id": self.db_id,
            "question": self.question,
            "sql": self.sql,
            "struct_score": round(self.struct_score, 4),
            "graph_score": round(self.graph_score, 4),
            "hybrid_score": round(self.hybrid_score, 4),
            "selection_reason": self.selection_reason,
        }


class DemonstrationIndex:
    """
    In-memory worked-example index enforcing train-only indexing, deduplication,
    and leak-free database/question exclusion for evaluation.
    """

    def __init__(
        self,
        records: Optional[List[DemoRecord]] = None,
        encoder: Optional[SQLGraphEncoderService] = None,
    ):
        self.encoder = encoder or SQLGraphEncoderService()
        self.records: List[DemoRecord] = records or []

    @classmethod
    def from_examples(
        cls,
        examples: List[Dict[str, Any]],
        schemas_by_db: Optional[Dict[str, Dict[str, Any]]] = None,
        encoder: Optional[SQLGraphEncoderService] = None,
        dialect: str = "sqlite",
        enforce_train_only: bool = True,
    ) -> "DemonstrationIndex":
        enc = encoder or SQLGraphEncoderService()
        schemas_by_db = schemas_by_db or {}
        records: List[DemoRecord] = []
        seen_keys: Set[Tuple[str, str]] = set()

        for ex in examples:
            split = ex.get("source_split", "train")
            if enforce_train_only and split != "train":
                raise ValueError(
                    f"Leakage guard violated: attempted to index non-train example "
                    f"'{ex.get('example_id')}' with source_split='{split}'."
                )

            norm_q = " ".join(ex["question"].lower().split())
            norm_sql = " ".join(ex["sql"].lower().split()).rstrip(";")
            if (norm_q, norm_sql) in seen_keys:
                continue
            seen_keys.add((norm_q, norm_sql))

            db_id = ex.get("db_id", "unknown")
            schema = ex.get("schema") or schemas_by_db.get(db_id, {})
            ast_info = analyze_sql_ast(ex["sql"], dialect=dialect)
            graph = build_sql_query_graph(ex["sql"], schema=schema, dialect=dialect)
            emb = enc.encode_graph(graph)

            records.append(
                DemoRecord(
                    example_id=str(ex["example_id"]),
                    source_split=split,
                    db_id=db_id,
                    question=ex["question"],
                    sql=ex["sql"].strip().rstrip(";"),
                    schema=schema,
                    pq_grams=ast_info.pq_grams,
                    graph_embedding=emb,
                    structural_tags=ast_info.structural_tags,
                )
            )

        return cls(records=records, encoder=enc)

    @classmethod
    def from_fixture(
        cls,
        fixture_path: Path = FIXTURE_PATH,
        encoder: Optional[SQLGraphEncoderService] = None,
    ) -> "DemonstrationIndex":
        payload = json.loads(Path(fixture_path).read_text())
        train_examples = [ex for ex in payload["examples"] if ex.get("source_split") == "train"]
        return cls.from_examples(
            examples=train_examples,
            schemas_by_db=payload.get("schemas", {}),
            encoder=encoder,
            enforce_train_only=True,
        )

    def retrieve(
        self,
        sketch_sql: str,
        retrieval_mode: str = "hybrid",
        top_k: int = DEFAULT_TOP_K,
        w_struct: float = DEFAULT_W_STRUCT,
        w_graph: float = DEFAULT_W_GRAPH,
        seed: int = 42,
        exclude_db_ids: Optional[Set[str]] = None,
        exclude_questions: Optional[Set[str]] = None,
        target_schema: Optional[Dict[str, Any]] = None,
        dialect: str = "sqlite",
        max_demo_tokens: int = 900,
    ) -> List[RetrievedDemo]:
        """
        Retrieve up to `top_k` deduplicated training demonstrations fitting within
        `max_demo_tokens`.
        """
        if retrieval_mode in ("zero_shot", "none") or top_k <= 0 or not self.records:
            return []

        exclude_dbs = {d.lower() for d in (exclude_db_ids or set())}
        exclude_qs = {" ".join(q.lower().split()) for q in (exclude_questions or set())}

        pool = [
            r
            for r in self.records
            if r.source_split == "train"
            and r.db_id.lower() not in exclude_dbs
            and " ".join(r.question.lower().split()) not in exclude_qs
        ]
        if not pool:
            return []

        if retrieval_mode == "random":
            rng = random.Random(seed)
            shuffled = list(pool)
            rng.shuffle(shuffled)
            candidates = [
                RetrievedDemo(
                    example_id=r.example_id,
                    source_split=r.source_split,
                    db_id=r.db_id,
                    question=r.question,
                    sql=r.sql,
                    struct_score=0.0,
                    graph_score=0.0,
                    hybrid_score=0.0,
                    selection_reason=f"random(seed={seed})",
                )
                for r in shuffled
            ]
            return self._pack_budget(candidates, top_k=top_k, max_demo_tokens=max_demo_tokens)

        sketch_ast = analyze_sql_ast(sketch_sql, dialect=dialect)
        sketch_graph = build_sql_query_graph(sketch_sql, schema=target_schema, dialect=dialect)
        sketch_emb = self.encoder.encode_graph(sketch_graph)

        scored: List[RetrievedDemo] = []
        for rec in pool:
            s_ast = pq_gram_similarity(sketch_ast.pq_grams, rec.pq_grams) if sketch_ast.parse_ok else 0.0
            s_graph = self.encoder.similarity(sketch_emb, rec.graph_embedding) if sketch_graph.parse_ok else 0.0

            if retrieval_mode == "structure_only":
                final = s_ast
            elif retrieval_mode == "graph_only":
                final = s_graph
            else:
                denom = (w_struct + w_graph) or 1.0
                final = (w_struct * s_ast + w_graph * s_graph) / denom

            scored.append(
                RetrievedDemo(
                    example_id=rec.example_id,
                    source_split=rec.source_split,
                    db_id=rec.db_id,
                    question=rec.question,
                    sql=rec.sql,
                    struct_score=s_ast,
                    graph_score=s_graph,
                    hybrid_score=round(final, 6),
                    selection_reason=f"{retrieval_mode}({self.encoder.status})",
                )
            )

        scored.sort(key=lambda d: (-d.hybrid_score, -d.graph_score, -d.struct_score, d.example_id))
        return self._pack_budget(scored, top_k=top_k, max_demo_tokens=max_demo_tokens)

    @staticmethod
    def _pack_budget(
        ranked: List[RetrievedDemo],
        top_k: int,
        max_demo_tokens: int,
    ) -> List[RetrievedDemo]:
        selected: List[RetrievedDemo] = []
        seen_sql: Set[str] = set()
        used_tokens = 0

        for item in ranked:
            norm_sql = " ".join(item.sql.lower().split())
            if norm_sql in seen_sql:
                continue
            item_tokens = estimate_tokens(f"Question: {item.question}\nSQL: {item.sql}\n")
            if selected and (used_tokens + item_tokens > max_demo_tokens):
                continue
            seen_sql.add(norm_sql)
            selected.append(item)
            used_tokens += item_tokens
            if len(selected) >= top_k:
                break

        return selected
