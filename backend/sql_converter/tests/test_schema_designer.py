import pytest
import sqlglot
from rest_framework.test import APIClient
from sqlglot import exp

from sql_converter.schema_designer import (
    export_postgresql_ddl,
    generate_schema_draft,
    validate_schema_draft,
)


def _extract_pg_ddl_tables_and_fks(pg_ddl: str):
    tables = set()
    fks = set()
    for stmt in sqlglot.parse(pg_ddl, read="postgres"):
        if not isinstance(stmt, exp.Create):
            continue
        t_name = stmt.this.this.name.lower()
        tables.add(t_name)
        for fk in stmt.find_all(exp.ForeignKey):
            src_cols = [c.name.lower() for c in fk.expressions]
            ref = fk.args.get("reference")
            if ref and ref.this:
                tgt_t = ref.this.this.name.lower()
                tgt_cols = [c.name.lower() for c in ref.this.expressions]
                for sc, tc in zip(src_cols, tgt_cols):
                    fks.add((t_name, sc, tgt_t, tc))
    return tables, fks


def test_schema_designer_library_brief_and_ddl_relation_parity():
    out = generate_schema_draft("A library with books, members and loans", mode="rule_based")
    assert out["validation"]["is_valid"] is True
    assert out["ddl_parse_ok"] is True

    draft = out["draft"]
    table_names = {t["name"] for t in draft["tables"]}
    assert {"books", "members", "loans"}.issubset(table_names)

    # Edit draft: add an `authors` entity and link `books.author_id -> authors.id`
    draft["tables"].append(
        {
            "name": "authors",
            "columns": [
                {"name": "id", "type": "SERIAL", "primary_key": True, "nullable": False},
                {"name": "name", "type": "VARCHAR(120)", "primary_key": False, "nullable": False},
            ],
        }
    )
    draft["tables"][0]["columns"].append(
        {"name": "author_id", "type": "INTEGER", "primary_key": False, "nullable": False}
    )
    draft["relationships"].append(
        {
            "source_table": "books",
            "source_column": "author_id",
            "target_table": "authors",
            "target_column": "id",
            "on_delete": "RESTRICT",
        }
    )

    reval = validate_schema_draft(draft)
    assert reval["is_valid"] is True
    pg_ddl = export_postgresql_ddl(reval["normalized_draft"])

    ddl_tables, ddl_fks = _extract_pg_ddl_tables_and_fks(pg_ddl)
    expected_fks = {
        (r["source_table"], r["source_column"], r["target_table"], r["target_column"])
        for r in reval["normalized_draft"]["relationships"]
    }
    assert ddl_tables == {t["name"] for t in reval["normalized_draft"]["tables"]}
    assert ddl_fks == expected_fks


def test_schema_designer_rejects_dangling_fk_and_bad_sql_type():
    bad_draft = {
        "tables": [
            {
                "name": "books",
                "columns": [
                    {"name": "id", "type": "SERIAL", "primary_key": True, "nullable": False},
                    {"name": "bad_col", "type": "FOOBAR_TYPE", "primary_key": False, "nullable": True},
                ],
            }
        ],
        "relationships": [
            {
                "source_table": "books",
                "source_column": "missing_fk",
                "target_table": "nonexistent",
                "target_column": "id",
            }
        ],
    }
    val = validate_schema_draft(bad_draft)
    assert val["is_valid"] is False
    assert any("unsupported PostgreSQL type" in e for e in val["errors"])
    assert any("unknown target table" in e for e in val["errors"])


@pytest.mark.django_db
def test_schema_designer_api_endpoints_stateless():
    client = APIClient()
    resp = client.post(
        "/api/schema-design/draft/",
        {"brief": "A library with books, members and loans", "mode": "rule_based"},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["validation"]["is_valid"] is True
    assert "CREATE TABLE loans" in resp.data["postgresql_ddl"]
    assert "erDiagram" in resp.data["mermaid_diagram"]

    val_resp = client.post(
        "/api/schema-design/validate/",
        {"draft": resp.data["draft"]},
        format="json",
    )
    assert val_resp.status_code == 200
    assert val_resp.data["validation"]["is_valid"] is True
