import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from rest_framework.test import APIClient

from eval.adapters import load_bird_benchmark, load_fixture_benchmark, load_spider_benchmark
from eval.ads_benchmark import OfflineMockLLMClient, run_condition
from sql_converter.db_introspector import DatabaseIntrospector
from sql_converter.demo_index import DemonstrationIndex
from sql_converter.nlp_processor import NLToSQLPipeline
from sql_converter.reward import classify_sql_error, compute_reward
from sql_converter.sample_db import ensure_sample_database
from sql_converter.sql_ast_pqgram import analyze_sql_ast, pq_gram_similarity
from sql_converter.sql_graph_gnn import (
    DEFAULT_CHECKPOINT_PATH,
    SQLGraphEncoderService,
    build_sql_query_graph,
    heuristic_graph_histogram_vector,
)


def test_ast_pqgram_preserves_joins_agg_and_nesting():
    q_join_agg = analyze_sql_ast(
        "SELECT d.name, AVG(s.gpa), COUNT(s.id) FROM departments d JOIN students s ON d.id = s.department_id GROUP BY d.id, d.name"
    )
    q_similar_join_agg = analyze_sql_ast(
        "SELECT c.name, AVG(p.price), COUNT(p.id) FROM categories c JOIN products p ON c.id = p.category_id GROUP BY c.id, c.name"
    )
    q_nested = analyze_sql_ast(
        "SELECT name FROM students WHERE id NOT IN (SELECT DISTINCT student_id FROM enrollments)"
    )

    assert q_join_agg.parse_ok and q_similar_join_agg.parse_ok and q_nested.parse_ok
    assert q_join_agg.structural_tags["has_join"] is True
    assert q_join_agg.structural_tags["has_aggregation"] is True
    assert q_nested.structural_tags["has_nested_query"] is True

    sim_same_pattern = pq_gram_similarity(q_join_agg.pq_grams, q_similar_join_agg.pq_grams)
    sim_diff_pattern = pq_gram_similarity(q_join_agg.pq_grams, q_nested.pq_grams)
    assert sim_same_pattern > sim_diff_pattern
    assert sim_same_pattern >= 0.8


def test_sql_graph_gnn_checkpoint_and_baseline():
    assert DEFAULT_CHECKPOINT_PATH.exists(), "Trained GNN checkpoint should exist"
    encoder = SQLGraphEncoderService()
    assert encoder.status == "trained_gnn_checkpoint"

    graph = build_sql_query_graph(
        "SELECT c.name, COUNT(p.id) FROM categories c JOIN products p ON c.id = p.category_id GROUP BY c.id"
    )
    assert graph.parse_ok is True
    node_types = {n["type"] for n in graph.nodes}
    assert "CLAUSE:SELECT" in node_types
    assert "CLAUSE:JOIN" in node_types
    assert "CLAUSE:GROUP_BY" in node_types
    assert "AGG:COUNT" in node_types
    assert "REF:TABLE" in node_types
    assert "REF:COLUMN" in node_types

    emb = encoder.encode_graph(graph)
    assert emb.shape == (64,)
    assert abs(encoder.similarity(emb, emb) - 1.0) < 1e-4

    # Named intermediate baseline remains available
    hist = heuristic_graph_histogram_vector(graph)
    assert hist.ndim == 1 and hist.sum() > 0


def test_demo_index_leak_free_dedup_and_budget():
    # Reject non-train examples
    with pytest.raises(ValueError, match="Leakage guard"):
        DemonstrationIndex.from_examples(
            [
                {
                    "example_id": "bad_val_1",
                    "source_split": "val",
                    "db_id": "ecommerce",
                    "question": "Count orders",
                    "sql": "SELECT COUNT(*) FROM orders",
                }
            ],
            enforce_train_only=True,
        )

    idx = DemonstrationIndex.from_fixture()
    assert all(r.source_split == "train" for r in idx.records)

    # Deduplication & DB exclusion + tight context budget
    demos = idx.retrieve(
        sketch_sql="SELECT d.name, COUNT(s.id) FROM departments d JOIN students s ON d.id = s.department_id GROUP BY d.id",
        retrieval_mode="hybrid",
        top_k=3,
        exclude_db_ids={"university"},
        max_demo_tokens=160,
    )
    assert all(d.db_id != "university" for d in demos)
    assert len({d.sql.lower() for d in demos}) == len(demos)
    assert len(demos) <= 3


class SketchFallbackMockLLM:
    """Emits invalid SQL on sketch call 1, then valid SQL on generation call 2."""

    def __init__(self):
        self.calls = 0
        self.received_demonstrations = []

    def generate_sql(self, nl_query, ddl_context, dialect="sqlite", model=None, demonstrations=None):
        self.calls += 1
        if self.calls == 1:
            return {
                "sql": "NOT VALID SQL SYNTAX ??? (((",
                "explanation": "Bad sketch",
                "reasoning": "",
                "prompt_tokens": 100,
                "completion_tokens": 10,
            }
        self.received_demonstrations = demonstrations or []
        return {
            "sql": "SELECT COUNT(DISTINCT customer_id) FROM orders",
            "explanation": "Counts distinct ordering customers.",
            "reasoning": "",
            "prompt_tokens": 220,
            "completion_tokens": 20,
        }

    def repair_sql(self, *args, **kwargs):
        self.calls += 1
        return {
            "sql": "SELECT COUNT(DISTINCT customer_id) FROM orders",
            "explanation": "Repaired",
            "reasoning": "",
            "prompt_tokens": 180,
            "completion_tokens": 20,
        }


def test_sketch_fallback_prompt_injection_and_call_budget():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path), "read_only": True})
    mock_llm = SketchFallbackMockLLM()
    pipeline = NLToSQLPipeline(introspector=introspector, llm_client=mock_llm)

    res = pipeline.run(
        nl_query="Count distinct customers who placed orders",
        mode="llm",
        model="mock-model",
        retrieval_mode="hybrid",
        top_k=2,
        verify_execution=True,
    )

    assert res.sketch_fallback_used is True
    assert res.sketch_parse_error is not None
    assert len(mock_llm.received_demonstrations) == 2
    assert res.model_calls == 2
    assert res.model_calls_breakdown == {"sketch": 1, "generation": 1, "repair": 0}
    assert res.prompt_tokens == 320
    # Live use reports semantic_correctness unknown and reward None
    assert res.reward_info.semantic_correctness == "unknown"
    assert res.reward_info.reward is None


def test_count_distinct_customers_vs_count_orders_and_error_categories():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector(
        {"db_type": "sqlite", "database": str(db_path), "read_only": True, "query_timeout": 2.0}
    )

    res_distinct = introspector.execute_query("SELECT COUNT(DISTINCT customer_id) AS cnt FROM orders")
    res_orders = introspector.execute_query("SELECT COUNT(*) AS cnt FROM orders")

    assert "error" not in res_distinct and "error" not in res_orders
    val_distinct = res_distinct["results"][0]["cnt"]
    val_orders = res_orders["results"][0]["cnt"]
    assert val_distinct == 8
    assert val_orders == 10
    assert val_distinct != val_orders

    # Verify reward distinguishes a semantically wrong valid query (EX=0) from EX=1
    r_wrong = compute_reward(execution_accuracy=0.0, model_calls=2, prompt_tokens=300)
    r_right = compute_reward(execution_accuracy=1.0, model_calls=2, prompt_tokens=300)
    assert r_wrong.semantic_correctness == "wrong_answer"
    assert r_right.semantic_correctness == "correct"
    assert r_right.reward > r_wrong.reward

    # Verify error taxonomy
    assert classify_sql_error("SQL syntax error (sqlite): unexpected token") == "parse_error"
    assert classify_sql_error("no such column: bogus_col") == "unresolved_identifier"
    assert classify_sql_error("interrupted") == "execution_error"
    assert classify_sql_error(None) == "none"


class AlwaysBrokenLLM:
    def generate_sql(self, *args, **kwargs):
        return {"sql": "SELECT missing_col FROM orders", "explanation": "", "reasoning": "", "prompt_tokens": 50}

    def repair_sql(self, *args, **kwargs):
        return {"sql": "SELECT still_missing FROM orders", "explanation": "", "reasoning": "", "prompt_tokens": 50}


def test_bounded_retry_and_call_budget_limits():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path), "read_only": True})
    pipeline = NLToSQLPipeline(introspector=introspector, llm_client=AlwaysBrokenLLM())

    res = pipeline.run(
        nl_query="Count orders",
        mode="llm",
        retrieval_mode="zero_shot",
        auto_repair=True,
        max_retries=2,
        max_model_calls=4,
    )
    assert res.repair_attempts == 2
    assert res.model_calls == 3  # 1 gen + 2 repairs
    assert res.error_category == "unresolved_identifier"
    assert res.stopping_reason == "max_retries_reached"


@pytest.mark.django_db
def test_api_compatibility_and_opt_in_retrieval_details():
    client = APIClient()
    setup = client.post("/api/connections/setup_sample/")
    conn_id = setup.data["id"]

    # 1. Opt-out / legacy call: no retrieval_details key
    with patch("sql_converter.llm_engine.OllamaClient.generate_sql") as mock_gen:
        mock_gen.return_value = {
            "sql": "SELECT COUNT(DISTINCT customer_id) FROM orders",
            "explanation": "Distinct customers.",
            "reasoning": "",
            "prompt_tokens": 120,
            "completion_tokens": 15,
        }
        r1 = client.post(
            "/api/queries/",
            {
                "natural_language_query": "Count distinct customers who placed an order",
                "connection_id": conn_id,
                "mode": "llm",
                "retrieval_mode": "hybrid",
            },
            format="json",
        )
        assert r1.status_code == 201
        assert "retrieval_details" not in r1.data
        assert r1.data["semantic_correctness"] == "unknown"

        # 2. Opt-in retrieval details
        r2 = client.post(
            "/api/queries/",
            {
                "natural_language_query": "Count distinct customers who placed an order",
                "connection_id": conn_id,
                "mode": "llm",
                "retrieval_mode": "hybrid",
                "include_retrieval_details": True,
            },
            format="json",
        )
        assert r2.status_code == 201
        assert "retrieval_details" in r2.data
        details = r2.data["retrieval_details"]
        assert details["retrieval_mode"] == "hybrid"
        assert len(details["selected_examples"]) == 3
        first = details["selected_examples"][0]
        assert {"example_id", "struct_score", "graph_score", "hybrid_score"}.issubset(first.keys())


def test_offline_deterministic_fixture_eval():
    train_examples, schemas, eval_examples = load_fixture_benchmark(split="test")
    index = DemonstrationIndex.from_examples(train_examples, schemas_by_db=schemas, enforce_train_only=True)

    summary_zero, _ = run_condition(
        condition_name="zero_shot",
        retrieval_mode="zero_shot",
        auto_repair=False,
        eval_examples=eval_examples,
        demo_index=index,
        schemas_by_db=schemas,
        model_name="offline_mock",
        top_k=3,
        w_struct=0.45,
        w_graph=0.55,
        seed=42,
        max_retries=2,
        max_model_calls=4,
        max_context_tokens=3500,
        offline_mock=True,
    )
    summary_hybrid_fb, preds = run_condition(
        condition_name="hybrid_feedback",
        retrieval_mode="hybrid",
        auto_repair=True,
        eval_examples=eval_examples,
        demo_index=index,
        schemas_by_db=schemas,
        model_name="offline_mock",
        top_k=3,
        w_struct=0.45,
        w_graph=0.55,
        seed=42,
        max_retries=2,
        max_model_calls=4,
        max_context_tokens=3500,
        offline_mock=True,
    )
    assert summary_zero["num_examples"] == 8
    assert summary_hybrid_fb["execution_accuracy_pct"] >= summary_zero["execution_accuracy_pct"]
    assert all(len(p["selected_example_ids"]) <= 3 for p in preds)


def test_spider_and_bird_adapters_missing_and_valid(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="Spider 1.0 dataset not found"):
        load_spider_benchmark(tmp_path / "missing_spider")

    with pytest.raises(FileNotFoundError, match="BIRD-SQL dataset not found"):
        load_bird_benchmark(tmp_path / "missing_bird")

    # Minimal synthetic Spider layout test
    sp = tmp_path / "spider_mini"
    (sp / "database" / "mini").mkdir(parents=True)
    sqlite3.connect(sp / "database" / "mini" / "mini.sqlite").close()
    (sp / "tables.json").write_text(
        json.dumps(
            [
                {
                    "db_id": "mini",
                    "table_names_original": ["users"],
                    "column_names_original": [[-1, "*"], [0, "id"], [0, "name"]],
                    "column_types": ["text", "number", "text"],
                    "primary_keys": [1],
                    "foreign_keys": [],
                }
            ]
        )
    )
    (sp / "train_spider.json").write_text(
        json.dumps([{"db_id": "mini", "question": "List users", "query": "SELECT name FROM users"}])
    )
    (sp / "dev.json").write_text(
        json.dumps([{"db_id": "mini", "question": "Count users", "query": "SELECT COUNT(*) FROM users"}])
    )
    tr, sc, ev = load_spider_benchmark(sp, split="dev")
    assert len(tr) == 1 and tr[0]["source_split"] == "train"
    assert len(ev) == 1 and "mini" in sc


def _ollama_ready() -> bool:
    try:
        r = httpx.get("http://localhost:11434/api/tags", timeout=1.5)
        return r.status_code == 200
    except Exception:
        return False


@pytest.mark.skipif(not _ollama_ready(), reason="Local Ollama server not available")
def test_real_ollama_ads_smoke_end_to_end():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path), "read_only": True})
    pipeline = NLToSQLPipeline(introspector=introspector)

    res = pipeline.run(
        nl_query="Count distinct customers who placed an order",
        mode="llm",
        model="qwen2.5-coder:7b",
        retrieval_mode="hybrid",
        top_k=3,
        auto_repair=True,
        verify_execution=True,
    )
    assert res.validation.is_valid is True
    assert len(res.selected_examples) == 3
    assert res.model_calls >= 2
    exec_res = introspector.execute_query(res.sql_query)
    assert "error" not in exec_res
    assert exec_res["row_count"] == 1
    assert list(exec_res["results"][0].values())[0] == 8
