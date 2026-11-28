import pytest
from rest_framework.test import APIClient

from sql_converter.db_introspector import DatabaseIntrospector
from sql_converter.nlp_processor import NLToSQLPipeline
from sql_converter.sample_db import ensure_sample_database


class FakeLLMClient:
    """Mock OllamaClient that intentionally emits one broken column first to test self-repair."""

    def __init__(self, fail_first=True):
        self.fail_first = fail_first
        self.repair_called = 0

    def generate_sql(self, nl_query, ddl_context, dialect="sqlite", model=None):
        if self.fail_first:
            return {
                "sql": "SELECT wrong_column FROM products LIMIT 3",
                "explanation": "Initial flawed query.",
                "reasoning": "Testing self-repair.",
            }
        return {
            "sql": "SELECT name, price FROM products ORDER BY price DESC LIMIT 3",
            "explanation": "Returns top 3 products by price.",
            "reasoning": "",
        }

    def repair_sql(self, nl_query, failed_sql, error_message, ddl_context, dialect="sqlite", model=None):
        self.repair_called += 1
        return {
            "sql": "SELECT name, price FROM products ORDER BY price DESC LIMIT 3",
            "explanation": "Corrected column name to 'name'.",
            "reasoning": f"Fixed error: {error_message}",
        }


def test_pipeline_execution_guided_self_repair():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path)})
    fake_llm = FakeLLMClient(fail_first=True)
    pipeline = NLToSQLPipeline(introspector=introspector, llm_client=fake_llm)

    res = pipeline.run(
        nl_query="Top 3 expensive products",
        mode="llm",
        model="qwen2.5-coder:7b",
        retrieval_mode="zero_shot",
        auto_repair=True,
        max_retries=2,
    )
    assert fake_llm.repair_called == 1
    assert res.repair_attempts == 1
    assert res.validation.is_valid is True
    assert "SELECT name, price FROM products" in res.sql_query


@pytest.mark.django_db
def test_api_end_to_end_with_sample_db():
    client = APIClient()

    # Setup sample DB connection
    setup_resp = client.post("/api/connections/setup_sample/")
    assert setup_resp.status_code in (200, 201)
    conn_id = setup_resp.data["id"]
    assert setup_resp.data["db_type"] == "sqlite"

    # Schema, ORM, ER diagram endpoints
    assert client.get(f"/api/connections/{conn_id}/schema/").status_code == 200
    orm_resp = client.get(f"/api/connections/{conn_id}/orm_models/")
    assert orm_resp.status_code == 200
    assert "ForeignKey" in orm_resp.data["models"]

    er_resp = client.get(f"/api/connections/{conn_id}/er_diagram/")
    assert er_resp.status_code == 200
    assert "erDiagram" in er_resp.data["diagram"]

    # Translate via deterministic rule_based mode
    query_resp = client.post(
        "/api/queries/",
        {
            "natural_language_query": "Show all products",
            "connection_id": conn_id,
            "mode": "rule_based",
        },
        format="json",
    )
    assert query_resp.status_code == 201
    assert "products" in query_resp.data["sql_query"].lower()

    # Safe execution
    exec_resp = client.post(
        "/api/queries/execute/",
        {"sql_query": "SELECT name, price FROM products LIMIT 2", "connection_id": conn_id},
        format="json",
    )
    assert exec_resp.status_code == 200
    assert exec_resp.data["row_count"] == 2

    # Mutation blocked without explicit allow_mutations
    blocked_resp = client.post(
        "/api/queries/execute/",
        {"sql_query": "DELETE FROM products WHERE id = 1", "connection_id": conn_id},
        format="json",
    )
    assert blocked_resp.status_code == 403
    assert blocked_resp.data["validation"]["requires_confirmation"] is True
