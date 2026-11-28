"""
Schema Designer Service ("Design a schema" workflow).

Generates editable relational schema drafts from natural-language briefs,
validates SQL types and foreign-key referential integrity, and exports
PostgreSQL DDL + Mermaid ER diagrams WITHOUT applying DDL to a live database.

Stack disclosure (for SQLVaani parity reporting):
  - Demonstrated stack here uses Django REST Framework + Ollama (local LLM) +
    sqlglot + React/Mermaid, exporting PostgreSQL DDL.
  - FastAPI, FLAN-T5/LangChain, FAISS/Chroma, and live PostgreSQL execution
    from the SQLVaani report are NOT required/invoked in this path unless
    explicitly requested.
"""

import json
import re
from typing import Any, Dict, List, Optional, Tuple
import sqlglot

from .llm_engine import DEFAULT_OLLAMA_MODEL, OllamaClient
from .mermaid_generator import MermaidGenerator


SUPPORTED_PG_BASE_TYPES = {
    "SERIAL",
    "BIGSERIAL",
    "INTEGER",
    "INT",
    "BIGINT",
    "SMALLINT",
    "VARCHAR",
    "CHAR",
    "TEXT",
    "DECIMAL",
    "NUMERIC",
    "REAL",
    "DOUBLE PRECISION",
    "BOOLEAN",
    "DATE",
    "TIMESTAMP",
    "TIMESTAMPTZ",
    "TIME",
    "UUID",
    "JSONB",
}

_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_PG_TYPE_RE = re.compile(
    r"^(SERIAL|BIGSERIAL|INTEGER|INT|BIGINT|SMALLINT|TEXT|REAL|DOUBLE PRECISION|BOOLEAN|DATE|TIMESTAMP|TIMESTAMPTZ|TIME|UUID|JSONB|VARCHAR\(\d+\)|CHAR\(\d+\)|DECIMAL\(\d+\s*,\s*\d+\)|NUMERIC\(\d+\s*,\s*\d+\))$",
    re.IGNORECASE,
)


def is_valid_pg_type(sql_type: str) -> bool:
    """Validate whether a column type matches supported PostgreSQL DDL types."""
    cleaned = " ".join((sql_type or "").strip().split())
    return bool(_PG_TYPE_RE.match(cleaned))


def normalize_pg_type(sql_type: str) -> str:
    """Normalize common SQLite/MySQL type aliases into clean PostgreSQL types."""
    t = " ".join((sql_type or "TEXT").strip().split()).upper()
    if t in ("INT", "INT4"):
        return "INTEGER"
    if t == "DATETIME":
        return "TIMESTAMP"
    if t == "BOOL":
        return "BOOLEAN"
    if t.startswith("VARCHAR") and "(" not in t:
        return "VARCHAR(255)"
    return t


def validate_schema_draft(draft: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate entities, columns, primary keys, SQL types, and foreign-key links.
    Returns {is_valid, errors, warnings, normalized_draft}.
    """
    errors: List[str] = []
    warnings: List[str] = []

    raw_tables = draft.get("tables") or []
    raw_rels = draft.get("relationships") or []

    tables_by_name: Dict[str, Dict[str, Any]] = {}
    normalized_tables: List[Dict[str, Any]] = []

    for idx, tbl in enumerate(raw_tables):
        t_name = (tbl.get("name") or "").strip().lower()
        if not t_name or not _IDENT_RE.match(t_name):
            errors.append(f"Table #{idx + 1} has invalid SQL identifier name: '{tbl.get('name', '')}'.")
            continue
        if t_name in tables_by_name:
            errors.append(f"Duplicate table name: '{t_name}'.")
            continue

        seen_cols = set()
        norm_cols: List[Dict[str, Any]] = []
        pk_cols: List[str] = []

        for c_idx, col in enumerate(tbl.get("columns") or []):
            c_name = (col.get("name") or "").strip().lower()
            if not c_name or not _IDENT_RE.match(c_name):
                errors.append(f"Table '{t_name}' column #{c_idx + 1} has invalid name '{col.get('name', '')}'.")
                continue
            if c_name in seen_cols:
                errors.append(f"Table '{t_name}' has duplicate column '{c_name}'.")
                continue
            seen_cols.add(c_name)

            c_type = normalize_pg_type(col.get("type") or "TEXT")
            if not is_valid_pg_type(c_type):
                errors.append(f"Table '{t_name}'.'{c_name}' has unsupported PostgreSQL type '{col.get('type')}'.")

            is_pk = bool(col.get("primary_key", False))
            if is_pk:
                pk_cols.append(c_name)

            norm_cols.append(
                {
                    "name": c_name,
                    "type": c_type,
                    "primary_key": is_pk,
                    "nullable": False if is_pk else bool(col.get("nullable", True)),
                    "unique": bool(col.get("unique", False)),
                }
            )

        if not norm_cols:
            errors.append(f"Table '{t_name}' must contain at least one column.")
        elif not pk_cols:
            warnings.append(f"Table '{t_name}' has no primary key defined.")

        norm_tbl = {"name": t_name, "columns": norm_cols}
        tables_by_name[t_name] = {c["name"]: c for c in norm_cols}
        normalized_tables.append(norm_tbl)

    normalized_rels: List[Dict[str, str]] = []
    seen_rel_keys = set()
    for r_idx, rel in enumerate(raw_rels):
        src_t = (rel.get("source_table") or "").strip().lower()
        src_c = (rel.get("source_column") or "").strip().lower()
        tgt_t = (rel.get("target_table") or "").strip().lower()
        tgt_c = (rel.get("target_column") or "").strip().lower()
        on_delete = (rel.get("on_delete") or "CASCADE").strip().upper()
        if on_delete not in ("CASCADE", "RESTRICT", "SET NULL", "NO ACTION"):
            on_delete = "CASCADE"

        if src_t not in tables_by_name:
            errors.append(f"Relationship #{r_idx + 1}: unknown source table '{src_t}'.")
            continue
        if tgt_t not in tables_by_name:
            errors.append(f"Relationship #{r_idx + 1}: unknown target table '{tgt_t}'.")
            continue
        if src_c not in tables_by_name[src_t]:
            errors.append(f"Relationship #{r_idx + 1}: unknown source column '{src_t}.{src_c}'.")
            continue
        if tgt_c not in tables_by_name[tgt_t]:
            errors.append(f"Relationship #{r_idx + 1}: unknown target column '{tgt_t}.{tgt_c}'.")
            continue

        key = (src_t, src_c, tgt_t, tgt_c)
        if key in seen_rel_keys:
            warnings.append(f"Duplicate relationship {src_t}.{src_c} -> {tgt_t}.{tgt_c} ignored.")
            continue
        seen_rel_keys.add(key)

        normalized_rels.append(
            {
                "source_table": src_t,
                "source_column": src_c,
                "target_table": tgt_t,
                "target_column": tgt_c,
                "on_delete": on_delete,
            }
        )

    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "normalized_draft": {
            "title": draft.get("title") or "Designed Schema",
            "tables": normalized_tables,
            "relationships": normalized_rels,
        },
    }


def export_postgresql_ddl(draft: Dict[str, Any]) -> str:
    """
    Export validated schema draft as PostgreSQL DDL statements.
    Does not touch or execute against any live database connection.
    """
    tables = draft.get("tables") or []
    rels = draft.get("relationships") or []

    rels_by_source: Dict[str, List[Dict[str, str]]] = {}
    for rel in rels:
        rels_by_source.setdefault(rel["source_table"], []).append(rel)

    statements: List[str] = []
    for tbl in tables:
        t_name = tbl["name"]
        col_defs: List[str] = []
        pk_cols: List[str] = []

        for col in tbl.get("columns", []):
            parts = [f"    {col['name']}", col["type"]]
            if col.get("primary_key"):
                pk_cols.append(col["name"])
            if not col.get("nullable", True) or col.get("primary_key"):
                parts.append("NOT NULL")
            if col.get("unique") and not col.get("primary_key"):
                parts.append("UNIQUE")
            col_defs.append(" ".join(parts))

        if pk_cols:
            col_defs.append(f"    PRIMARY KEY ({', '.join(pk_cols)})")

        for rel in rels_by_source.get(t_name, []):
            on_del = rel.get("on_delete", "CASCADE")
            col_defs.append(
                f"    FOREIGN KEY ({rel['source_column']}) REFERENCES {rel['target_table']}({rel['target_column']}) ON DELETE {on_del}"
            )

        stmt = f"CREATE TABLE {t_name} (\n" + ",\n".join(col_defs) + "\n);"
        statements.append(stmt)

    return "\n\n".join(statements)


def export_schema_mermaid(draft: Dict[str, Any]) -> str:
    """Convert schema draft into the existing MermaidGenerator format and render ERD."""
    schema_dict: Dict[str, Any] = {"tables": {}, "relationships": draft.get("relationships", [])}
    for tbl in draft.get("tables", []):
        pks = [c["name"] for c in tbl.get("columns", []) if c.get("primary_key")]
        cols = [
            {
                "Field": c["name"],
                "Type": c["type"],
                "Null": "YES" if c.get("nullable", True) else "NO",
            }
            for c in tbl.get("columns", [])
        ]
        schema_dict["tables"][tbl["name"]] = {"columns": cols, "primary_keys": pks}
    return MermaidGenerator(schema_dict).generate_diagram()


def _heuristic_schema_from_brief(brief: str) -> Dict[str, Any]:
    """Deterministic offline schema draft synthesizer from a natural-language brief."""
    lower = (brief or "").lower()

    if "book" in lower and "member" in lower and "loan" in lower:
        return {
            "title": "Library Management Schema",
            "tables": [
                {
                    "name": "books",
                    "columns": [
                        {"name": "id", "type": "SERIAL", "primary_key": True, "nullable": False},
                        {"name": "title", "type": "VARCHAR(200)", "primary_key": False, "nullable": False},
                        {"name": "author", "type": "VARCHAR(150)", "primary_key": False, "nullable": False},
                        {"name": "isbn", "type": "VARCHAR(20)", "primary_key": False, "nullable": False, "unique": True},
                        {"name": "published_year", "type": "INTEGER", "primary_key": False, "nullable": True},
                        {"name": "available_copies", "type": "INTEGER", "primary_key": False, "nullable": False},
                    ],
                },
                {
                    "name": "members",
                    "columns": [
                        {"name": "id", "type": "SERIAL", "primary_key": True, "nullable": False},
                        {"name": "full_name", "type": "VARCHAR(120)", "primary_key": False, "nullable": False},
                        {"name": "email", "type": "VARCHAR(150)", "primary_key": False, "nullable": False, "unique": True},
                        {"name": "joined_at", "type": "DATE", "primary_key": False, "nullable": False},
                    ],
                },
                {
                    "name": "loans",
                    "columns": [
                        {"name": "id", "type": "SERIAL", "primary_key": True, "nullable": False},
                        {"name": "book_id", "type": "INTEGER", "primary_key": False, "nullable": False},
                        {"name": "member_id", "type": "INTEGER", "primary_key": False, "nullable": False},
                        {"name": "loan_date", "type": "DATE", "primary_key": False, "nullable": False},
                        {"name": "due_date", "type": "DATE", "primary_key": False, "nullable": False},
                        {"name": "returned_at", "type": "DATE", "primary_key": False, "nullable": True},
                    ],
                },
            ],
            "relationships": [
                {
                    "source_table": "loans",
                    "source_column": "book_id",
                    "target_table": "books",
                    "target_column": "id",
                    "on_delete": "CASCADE",
                },
                {
                    "source_table": "loans",
                    "source_column": "member_id",
                    "target_table": "members",
                    "target_column": "id",
                    "on_delete": "CASCADE",
                },
            ],
        }

    # Generic token-driven entity builder for arbitrary briefs
    stopwords = {
        "a", "an", "the", "with", "and", "or", "for", "of", "to", "in", "on", "that",
        "system", "database", "schema", "design", "app", "application", "platform",
        "manage", "managing", "tracks", "tracking", "store", "storing", "table", "tables",
    }
    raw_words = re.findall(r"[a-zA-Z][a-zA-Z0-9_]*", lower)
    entities: List[str] = []
    for w in raw_words:
        if w not in stopwords and len(w) > 2 and w not in entities:
            entities.append(w)
        if len(entities) >= 5:
            break

    if not entities:
        entities = ["items"]

    tables = []
    for ent in entities:
        tables.append(
            {
                "name": ent,
                "columns": [
                    {"name": "id", "type": "SERIAL", "primary_key": True, "nullable": False},
                    {"name": "name", "type": "VARCHAR(150)", "primary_key": False, "nullable": False},
                    {"name": "created_at", "type": "TIMESTAMP", "primary_key": False, "nullable": False},
                ],
            }
        )

    relationships = []
    # Link trailing junction/event table to earlier entities if >= 2 entities
    if len(tables) >= 2:
        child = tables[-1]
        for parent in tables[:-1][:2]:
            fk_col = f"{parent['name'].rstrip('s')}_id"
            child["columns"].insert(
                1,
                {"name": fk_col, "type": "INTEGER", "primary_key": False, "nullable": False},
            )
            relationships.append(
                {
                    "source_table": child["name"],
                    "source_column": fk_col,
                    "target_table": parent["name"],
                    "target_column": "id",
                    "on_delete": "CASCADE",
                }
            )

    return {"title": "Generated Schema Draft", "tables": tables, "relationships": relationships}


def generate_schema_draft(
    brief: str,
    mode: str = "llm",
    model: Optional[str] = None,
    llm_client: Optional[OllamaClient] = None,
) -> Dict[str, Any]:
    """
    Generate, validate, and export PostgreSQL DDL + Mermaid ERD from a brief.
    """
    draft: Optional[Dict[str, Any]] = None
    used_engine = "rule_based"

    if mode == "llm":
        client = llm_client or OllamaClient()
        chosen_model = model or DEFAULT_OLLAMA_MODEL
        system_prompt = (
            "You are a PostgreSQL database architect.\n"
            "Given a short application brief, design a clean 3NF relational schema.\n"
            "Respond strictly as JSON with keys:\n"
            '  "title": string,\n'
            '  "tables": [{"name": snake_case, "columns": [{"name": snake_case, "type": "SERIAL|INTEGER|VARCHAR(150)|TEXT|DECIMAL(10,2)|BOOLEAN|DATE|TIMESTAMP", "primary_key": bool, "nullable": bool, "unique": bool}]}],\n'
            '  "relationships": [{"source_table": str, "source_column": str, "target_table": str, "target_column": str, "on_delete": "CASCADE|RESTRICT"}]\n'
            "Every foreign key column must exist in source_table and reference a primary key in target_table."
        )
        try:
            res = client.chat(
                model=chosen_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Brief: {brief}\n\nRespond with JSON only."},
                ],
                temperature=0.0,
            )
            raw = res["content"]
            match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                if isinstance(parsed.get("tables"), list) and parsed["tables"]:
                    draft = parsed
                    used_engine = chosen_model
        except Exception:
            draft = None

    if draft is None:
        draft = _heuristic_schema_from_brief(brief)
        used_engine = "deterministic_fallback" if mode == "llm" else "rule_based"

    validation = validate_schema_draft(draft)
    norm_draft = validation["normalized_draft"]
    pg_ddl = export_postgresql_ddl(norm_draft)
    mermaid = export_schema_mermaid(norm_draft)

    # Verify PostgreSQL DDL parses cleanly with sqlglot
    ddl_parse_ok = True
    try:
        sqlglot.parse(pg_ddl, read="postgres")
    except Exception:
        ddl_parse_ok = False

    return {
        "engine": used_engine,
        "draft": norm_draft,
        "validation": validation,
        "postgresql_ddl": pg_ddl,
        "ddl_parse_ok": ddl_parse_ok,
        "mermaid_diagram": mermaid,
        "stack_disclosure": {
            "active_stack": ["Django REST Framework", "Ollama (local LLM)", "sqlglot (postgres)", "React + Mermaid"],
            "sqlvaani_report_stack_not_invoked": ["FastAPI", "FLAN-T5/LangChain", "FAISS/Chroma", "Live PostgreSQL"],
        },
    }
