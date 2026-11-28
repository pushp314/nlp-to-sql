from dataclasses import dataclass, field
from typing import List, Optional
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError


READ_ONLY_ROOT_TYPES = (
    exp.Select,
    exp.Union,
    exp.Intersect,
    exp.Except,
    exp.Subquery,
)

FORBIDDEN_NODE_TYPES = (
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Command,
    exp.Grant,
    exp.Pragma,
)

MUTATION_NODE_TYPES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
)


@dataclass
class SQLValidationResult:
    """Structured outcome of AST-based SQL validation."""
    is_valid: bool
    is_read_only: bool
    requires_confirmation: bool
    statement_type: str
    sanitized_sql: str
    warnings: List[str] = field(default_factory=list)
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "is_valid": self.is_valid,
            "is_read_only": self.is_read_only,
            "requires_confirmation": self.requires_confirmation,
            "statement_type": self.statement_type,
            "sanitized_sql": self.sanitized_sql,
            "warnings": self.warnings,
            "error": self.error,
        }


def _map_dialect(db_type: str) -> str:
    mapping = {
        "sqlite": "sqlite",
        "mysql": "mysql",
        "postgres": "postgres",
        "postgresql": "postgres",
    }
    return mapping.get((db_type or "mysql").lower(), "mysql")


def validate_sql(
    sql_query: str,
    db_type: str = "mysql",
    allow_mutations: bool = False,
    default_limit: int = 100,
) -> SQLValidationResult:
    """
    Parse and validate SQL using sqlglot AST inspection.

    - Rejects empty queries and multi-statement stacked queries.
    - Rejects DDL / system commands (DROP, ALTER, CREATE, PRAGMA, GRANT).
    - Blocks DML mutations (INSERT, UPDATE, DELETE) unless allow_mutations=True.
    - Injects a safe LIMIT on unbounded top-level SELECT queries.
    """
    cleaned = (sql_query or "").strip().rstrip(";").strip()
    if not cleaned:
        return SQLValidationResult(
            is_valid=False,
            is_read_only=False,
            requires_confirmation=False,
            statement_type="EMPTY",
            sanitized_sql="",
            error="SQL query cannot be empty.",
        )

    dialect = _map_dialect(db_type)
    try:
        statements = sqlglot.parse(cleaned, read=dialect)
    except ParseError as exc:
        return SQLValidationResult(
            is_valid=False,
            is_read_only=False,
            requires_confirmation=False,
            statement_type="INVALID",
            sanitized_sql=cleaned,
            error=f"SQL syntax error ({dialect}): {exc}",
        )

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        return SQLValidationResult(
            is_valid=False,
            is_read_only=False,
            requires_confirmation=False,
            statement_type="MULTI_STATEMENT",
            sanitized_sql=cleaned,
            error="Multiple stacked SQL statements are blocked for security.",
        )

    tree = statements[0]
    stmt_type = type(tree).__name__.upper()
    warnings: List[str] = []

    # Reject dangerous DDL / administrative commands anywhere in AST
    for node_type in FORBIDDEN_NODE_TYPES:
        if tree.find(node_type) is not None:
            return SQLValidationResult(
                is_valid=False,
                is_read_only=False,
                requires_confirmation=False,
                statement_type=stmt_type,
                sanitized_sql=cleaned,
                error=f"Forbidden SQL operation detected: {node_type.__name__.upper()} statements are not permitted.",
            )

    # Check for DML mutations
    has_mutation = any(tree.find(node_type) is not None for node_type in MUTATION_NODE_TYPES)
    if has_mutation or not isinstance(tree, READ_ONLY_ROOT_TYPES):
        if not allow_mutations:
            return SQLValidationResult(
                is_valid=False,
                is_read_only=False,
                requires_confirmation=True,
                statement_type=stmt_type,
                sanitized_sql=tree.sql(dialect=dialect),
                error=f"{stmt_type} queries modify data and are blocked in read-only mode. Explicit confirmation is required.",
            )
        warnings.append(f"Executing mutating {stmt_type} statement with explicit confirmation.")
        return SQLValidationResult(
            is_valid=True,
            is_read_only=False,
            requires_confirmation=False,
            statement_type=stmt_type,
            sanitized_sql=tree.sql(dialect=dialect),
            warnings=warnings,
        )

    # Inject a default LIMIT on top-level SELECT if absent (skip scalar aggregates without GROUP BY)
    if isinstance(tree, exp.Select) and tree.args.get("limit") is None and default_limit > 0:
        has_agg = tree.find(exp.AggFunc) is not None
        has_group = tree.args.get("group") is not None
        if not (has_agg and not has_group):
            tree = tree.limit(default_limit)
            warnings.append(f"Applied safety LIMIT {default_limit}.")

    return SQLValidationResult(
        is_valid=True,
        is_read_only=True,
        requires_confirmation=False,
        statement_type=stmt_type,
        sanitized_sql=tree.sql(dialect=dialect),
        warnings=warnings,
    )
