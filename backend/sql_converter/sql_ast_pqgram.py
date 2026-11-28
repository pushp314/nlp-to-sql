"""
Normalised SQL AST extraction and (p, q)-gram tree similarity using SQLGlot.

Implements the structural demonstration-selection signal described in:
Thakur et al. (April 2025), "Adaptive Demonstration Selection with Reinforcement
Feedback for Enhanced Text-to-SQL Generation", Section B (pp. 13199-13200),
referencing Augsten et al. pq-gram approximations for tree-edit distance.
"""

from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError


# Default documented pq-gram window parameters
DEFAULT_P = 2  # ancestor stem length
DEFAULT_Q = 3  # sibling window width


@dataclass
class ASTNode:
    label: str
    children: List["ASTNode"]


@dataclass
class ASTAnalysis:
    normalized_tree: Optional[ASTNode]
    pq_grams: Counter
    structural_tags: Dict[str, bool]
    parse_ok: bool
    error: Optional[str] = None


def _normalize_expression_label(node: exp.Expression) -> str:
    """
    Map a SQLGlot AST node into a schema-agnostic structural label while
    preserving SQL semantic distinctions (joins, aggregations, nesting, set ops).
    """
    if isinstance(node, exp.Table):
        return "TABLE"
    if isinstance(node, exp.Column):
        return "COLUMN"
    if isinstance(node, exp.TableAlias):
        return "TABLE_ALIAS"
    if isinstance(node, exp.Alias):
        return "ALIAS"
    if isinstance(node, exp.Identifier):
        return "IDENT"
    if isinstance(node, exp.Literal):
        return "LITERAL_NUM" if node.is_number else "LITERAL_STR"
    if isinstance(node, exp.Join):
        kind = (node.args.get("kind") or "INNER").upper()
        side = (node.args.get("side") or "").upper()
        prefix = f"{side}_" if side else ""
        return f"JOIN:{prefix}{kind}"
    if isinstance(node, exp.Subquery):
        return "SUBQUERY"
    if isinstance(node, exp.With):
        return "CTE_WITH"
    if isinstance(node, exp.CTE):
        return "CTE"
    if isinstance(node, exp.Distinct):
        return "DISTINCT"
    if isinstance(node, exp.AggFunc):
        return f"AGG:{type(node).__name__.upper()}"
    if isinstance(node, (exp.Union, exp.Intersect, exp.Except)):
        return f"SETOP:{type(node).__name__.upper()}"
    return type(node).__name__.upper()


def _to_ast_node(node: exp.Expression, depth: int = 0, max_depth: int = 24) -> ASTNode:
    """Recursively convert a SQLGlot expression into a normalized ordered AST."""
    label = _normalize_expression_label(node)
    if depth >= max_depth:
        return ASTNode(label=label, children=[])

    children: List[ASTNode] = []
    # Skip raw identifier child strings inside leaf Column/Table/Literal nodes
    # so schema-specific names do not dominate structural matching.
    if isinstance(node, (exp.Table, exp.Column, exp.Literal, exp.Identifier)):
        return ASTNode(label=label, children=[])

    for child in node.iter_expressions():
        if isinstance(child, exp.Expression):
            children.append(_to_ast_node(child, depth=depth + 1, max_depth=max_depth))
    return ASTNode(label=label, children=children)


def extract_pq_grams(root: Optional[ASTNode], p: int = DEFAULT_P, q: int = DEFAULT_Q) -> Counter:
    """
    Extract ordered (p, q)-grams from a normalized AST.

    A (p, q)-gram consists of a vertical stem of `p` ancestor labels followed by
    a horizontal sibling window of `q` child labels, padded with '*' at tree
    boundaries (Augsten et al., 2005).
    """
    if root is None:
        return Counter()

    grams: Counter = Counter()

    def _walk(node: ASTNode, stem: Tuple[str, ...]) -> None:
        new_stem = (stem + (node.label,))[-p:]
        if not node.children:
            leaf_gram = new_stem + ("*",) * q
            grams[leaf_gram] += 1
            return

        padded_children = ["*"] * (q - 1) + [c.label for c in node.children] + ["*"] * (q - 1)
        for i in range(len(padded_children) - q + 1):
            window = tuple(padded_children[i : i + q])
            grams[new_stem + window] += 1

        for child in node.children:
            _walk(child, new_stem)

    initial_stem = ("*",) * (p - 1)
    _walk(root, initial_stem)
    return grams


def analyze_sql_ast(
    sql: str,
    dialect: str = "sqlite",
    p: int = DEFAULT_P,
    q: int = DEFAULT_Q,
) -> ASTAnalysis:
    """Parse SQL with SQLGlot and return normalized AST, pq-grams, and structural tags."""
    cleaned = (sql or "").strip().rstrip(";").strip()
    if not cleaned:
        return ASTAnalysis(
            normalized_tree=None,
            pq_grams=Counter(),
            structural_tags={},
            parse_ok=False,
            error="Empty SQL string",
        )

    try:
        tree = sqlglot.parse_one(cleaned, read=dialect)
    except ParseError as exc:
        return ASTAnalysis(
            normalized_tree=None,
            pq_grams=Counter(),
            structural_tags={},
            parse_ok=False,
            error=str(exc),
        )

    tags = {
        "has_join": tree.find(exp.Join) is not None,
        "has_aggregation": tree.find(exp.AggFunc) is not None,
        "has_group_by": tree.find(exp.Group) is not None,
        "has_having": tree.find(exp.Having) is not None,
        "has_where": tree.find(exp.Where) is not None,
        "has_order_by": tree.find(exp.Order) is not None,
        "has_limit": tree.find(exp.Limit) is not None,
        "has_distinct": tree.find(exp.Distinct) is not None,
        "has_nested_query": (
            tree.find(exp.Subquery) is not None
            or len(list(tree.find_all(exp.Select))) > 1
        ),
        "has_cte": tree.find(exp.With) is not None,
        "has_set_op": tree.find(exp.Union, exp.Intersect, exp.Except) is not None,
    }

    norm_tree = _to_ast_node(tree)
    grams = extract_pq_grams(norm_tree, p=p, q=q)
    return ASTAnalysis(
        normalized_tree=norm_tree,
        pq_grams=grams,
        structural_tags=tags,
        parse_ok=True,
    )


def pq_gram_similarity(grams_a: Counter, grams_b: Counter) -> float:
    """
    Symmetric multiset pq-gram similarity in [0.0, 1.0]:
        sim = 1 - (|A Δ B| / (|A| + |B|)) = 2 * |A ∩ B| / (|A| + |B|)
    Matches the normalized pq-gram tree-edit distance approximation (1 - dist).
    """
    total = sum(grams_a.values()) + sum(grams_b.values())
    if total == 0:
        return 0.0
    intersection = sum((grams_a & grams_b).values())
    return round((2.0 * intersection) / total, 6)
