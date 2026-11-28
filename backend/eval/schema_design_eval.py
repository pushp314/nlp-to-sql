"""
Separate Schema-Design Quality Evaluator (independent of Text-to-SQL EX).

Evaluates generated schema drafts on:
  - Entity Recall against expected domain entities
  - Referential Integrity Rate (100% valid FK references)
  - PostgreSQL DDL Parseability via sqlglot(read="postgres")
  - Draft-to-DDL Round-Trip Relation Parity (every FK in draft matches exported DDL)

Usage:
  cd backend && ./venv/bin/python eval/schema_design_eval.py
"""

import json
import os
import sys
from pathlib import Path

import sqlglot
from sqlglot import exp

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nlp_to_sql.settings")

import django
django.setup()

from sql_converter.schema_designer import generate_schema_draft


BRIEFS = [
    {
        "id": "SD01",
        "brief": "Design a library system with books, members, and loans.",
        "expected_entities": {"books", "members", "loans"},
    },
    {
        "id": "SD02",
        "brief": "Design a hospital system with doctors, patients, and appointments.",
        "expected_entities": {"doctors", "patients", "appointments"},
    },
    {
        "id": "SD03",
        "brief": "Design a university portal with departments, students, courses, and enrollments.",
        "expected_entities": {"departments", "students", "courses", "enrollments"},
    },
]


def extract_ddl_relations(pg_ddl: str) -> set:
    """Parse PostgreSQL DDL with sqlglot and extract (src_table, src_col, tgt_table, tgt_col)."""
    relations = set()
    for stmt in sqlglot.parse(pg_ddl, read="postgres"):
        if not isinstance(stmt, exp.Create):
            continue
        schema_expr = stmt.this
        src_table = schema_expr.this.name.lower()
        for fk in stmt.find_all(exp.ForeignKey):
            src_cols = [c.name.lower() for c in fk.expressions]
            ref = fk.args.get("reference")
            if ref and ref.this:
                tgt_table = ref.this.this.name.lower()
                tgt_cols = [c.name.lower() for c in ref.this.expressions]
                for sc, tc in zip(src_cols, tgt_cols):
                    relations.add((src_table, sc, tgt_table, tc))
    return relations


def main() -> None:
    results = []
    for item in BRIEFS:
        out = generate_schema_draft(item["brief"], mode="rule_based")
        draft = out["draft"]
        table_names = {t["name"] for t in draft["tables"]}
        recall = len(item["expected_entities"] & table_names) / len(item["expected_entities"])
        draft_rels = {
            (r["source_table"], r["source_column"], r["target_table"], r["target_column"])
            for r in draft["relationships"]
        }
        ddl_rels = extract_ddl_relations(out["postgresql_ddl"])
        parity = draft_rels == ddl_rels
        results.append(
            {
                "id": item["id"],
                "tables": sorted(table_names),
                "entity_recall": round(recall, 3),
                "validation_ok": out["validation"]["is_valid"],
                "ddl_parse_ok": out["ddl_parse_ok"],
                "ddl_relation_parity": parity,
            }
        )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
