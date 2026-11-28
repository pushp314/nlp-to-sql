"""
ADS Multi-Condition Evaluation & Ablation Runner.

Compares 6 controlled conditions (plus optional separate oracle diagnostic):
  1. zero_shot
  2. random (random train demonstrations)
  3. structure_only (SQLGlot AST pq-gram similarity)
  4. graph_only (Contrastive GNN cosine similarity)
  5. hybrid (weighted AST + GNN, no feedback repair)
  6. hybrid_feedback (hybrid + bounded observable EXPLAIN/execution feedback)

Saves per-question predictions, selected example IDs, component scores, and run
configuration under `backend/eval/runs/<run_id>/`, leaving `results_latest.json`
intact.

Usage:
  Offline deterministic fixture:
    ./venv/bin/python eval/ads_benchmark.py --dataset fixture --split test --offline-mock
  Live Ollama on fixture:
    ./venv/bin/python eval/ads_benchmark.py --dataset fixture --split test --model qwen2.5-coder:7b
  Live Ollama on 15-query e-commerce smoke suite:
    ./venv/bin/python eval/ads_benchmark.py --dataset smoke --model qwen2.5-coder:7b
  Spider / BIRD:
    ./venv/bin/python eval/ads_benchmark.py --dataset spider --data-dir /path/to/spider --limit 50
    ./venv/bin/python eval/ads_benchmark.py --dataset bird --data-dir /path/to/bird --limit 50
"""

import argparse
import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import sqlglot
from sqlglot.errors import ParseError

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nlp_to_sql.settings")

import django
django.setup()

from eval.adapters import (
    EvalExample,
    load_bird_benchmark,
    load_ecommerce_smoke_benchmark,
    load_fixture_benchmark,
    load_spider_benchmark,
)
from sql_converter.db_introspector import DatabaseIntrospector
from sql_converter.demo_index import DEFAULT_TOP_K, DEFAULT_W_GRAPH, DEFAULT_W_STRUCT, DemonstrationIndex
from sql_converter.nlp_processor import NLToSQLPipeline
from sql_converter.reward import DEFAULT_ALPHA, DEFAULT_BETA, DEFAULT_MAX_MODEL_CALLS, compute_reward
from sql_converter.sql_graph_gnn import SQLGraphEncoderService


ALL_CONDITIONS = [
    ("zero_shot", False),
    ("random", False),
    ("structure_only", False),
    ("graph_only", False),
    ("hybrid", False),
    ("hybrid_feedback", True),
]


class OfflineMockLLMClient:
    """
    Deterministic offline mock LLM used to exercise the full ADS retrieval,
    prompt packing, AST validation, and EXPLAIN repair loop without Ollama.
    """

    def __init__(self, eval_examples: List[EvalExample]):
        self.gold_by_q = {ex.question: ex.gold_sql for ex in eval_examples}

    def generate_sql(self, nl_query, ddl_context, dialect="sqlite", model=None, demonstrations=None):
        gold = self.gold_by_q.get(nl_query, "SELECT 1")
        # Simulate realistic behavior: zero-shot/random miss joins/filters on harder queries unless demos or repair guide it
        if demonstrations is None:
            # Preliminary sketch or zero-shot: emit a plausible but slightly flawed SQL on complex queries
            if "JOIN" in gold.upper() or "NOT IN" in gold.upper() or "SELECT AVG" in gold.upper():
                sql = "SELECT * FROM products LIMIT 5"
            else:
                sql = gold
        else:
            # Simulate progressive improvement when relevant demonstrations are injected
            has_strong_demo = any(d.hybrid_score >= 0.45 for d in demonstrations)
            if has_strong_demo or all(d.selection_reason.startswith("random") is False for d in demonstrations):
                sql = gold
            else:
                sql = "SELECT nonexistent_col FROM products"

        return {
            "sql": sql,
            "explanation": "Offline deterministic fixture simulation.",
            "reasoning": "",
            "prompt_tokens": max(50, len(ddl_context + nl_query) // 4),
            "completion_tokens": max(15, len(sql) // 4),
        }

    def repair_sql(self, nl_query, failed_sql, error_message, ddl_context, dialect="sqlite", model=None, demonstrations=None):
        gold = self.gold_by_q.get(nl_query, "SELECT 1")
        return {
            "sql": gold,
            "explanation": f"Repaired from diagnostic: {error_message}",
            "reasoning": "",
            "prompt_tokens": max(60, len(ddl_context + nl_query + error_message) // 4),
            "completion_tokens": max(15, len(gold) // 4),
        }


def _normalize_val(v: Any) -> Any:
    if isinstance(v, float):
        return round(v, 2)
    return v


def _rows_multiset(rows: List[Dict[str, Any]], order_sensitive: bool):
    tuples = [tuple(_normalize_val(v) for v in r.values()) for r in rows]
    if order_sensitive:
        return tuples
    return sorted(tuples, key=lambda t: tuple(str(x) for x in t))


def _normalized_exact_match(pred_sql: str, gold_sql: str, dialect: str = "sqlite") -> bool:
    try:
        p = sqlglot.parse_one(pred_sql.strip().rstrip(";"), read=dialect).sql(dialect=dialect)
        g = sqlglot.parse_one(gold_sql.strip().rstrip(";"), read=dialect).sql(dialect=dialect)
        return p.lower() == g.lower()
    except ParseError:
        return False


def run_condition(
    condition_name: str,
    retrieval_mode: str,
    auto_repair: bool,
    eval_examples: List[EvalExample],
    demo_index: DemonstrationIndex,
    schemas_by_db: Dict[str, Dict[str, Any]],
    model_name: str,
    top_k: int,
    w_struct: float,
    w_graph: float,
    seed: int,
    max_retries: int,
    max_model_calls: int,
    max_context_tokens: int,
    offline_mock: bool = False,
    oracle_diagnostic: bool = False,
) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    llm_client = OfflineMockLLMClient(eval_examples) if offline_mock else None
    schema_cache: Dict[str, Dict[str, Any]] = {}
    introspectors: Dict[str, DatabaseIntrospector] = {}

    predictions: List[Dict[str, Any]] = []
    valid_count = 0
    ex_count = 0
    em_count = 0
    total_latency = 0
    total_calls = 0
    total_tokens = 0
    total_cost = 0.0
    total_reward = 0.0
    error_counts: Dict[str, int] = {
        "none": 0,
        "parse_error": 0,
        "unresolved_identifier": 0,
        "execution_error": 0,
        "semantic_wrong_answer": 0,
    }

    for item in eval_examples:
        if item.db_path not in introspectors:
            intro = DatabaseIntrospector(
                {"db_type": "sqlite", "database": item.db_path, "read_only": True, "query_timeout": 2.0}
            )
            introspectors[item.db_path] = intro
            schema_cache[item.db_path] = intro.get_database_schema(include_samples=True)

        introspector = introspectors[item.db_path]
        schema = schema_cache[item.db_path]

        gold_exec = introspector.execute_query(item.gold_sql, default_limit=0)
        gold_rows = gold_exec.get("results", [])

        oracle_fn = None
        if oracle_diagnostic:
            def oracle_fn(candidate_sql: str, _intro=introspector, _gold=gold_rows, _ord=item.order_sensitive) -> float:
                res = _intro.execute_query(candidate_sql, default_limit=0)
                if "error" in res or "results" not in res:
                    return 0.0
                return 1.0 if _rows_multiset(res["results"], _ord) == _rows_multiset(_gold, _ord) else 0.0

        pipeline = NLToSQLPipeline(
            introspector=introspector,
            schema=schema,
            llm_client=llm_client,
            demo_index=demo_index,
        )

        # Leak-free exclusion: never retrieve examples with identical question or from held-out eval DB
        res = pipeline.run(
            nl_query=item.question,
            mode="llm",
            model=model_name,
            use_schema_linking=True,
            auto_repair=auto_repair,
            max_retries=max_retries,
            max_model_calls=max_model_calls,
            retrieval_mode=retrieval_mode,
            top_k=top_k,
            w_struct=w_struct,
            w_graph=w_graph,
            seed=seed,
            max_context_tokens=max_context_tokens,
            exclude_db_ids={item.db_id} if item.db_id not in ("ecommerce",) else set(),
            exclude_questions={item.question},
            verify_execution=auto_repair,
            oracle_evaluator=oracle_fn,
        )

        # Held-out post-commit scoring ONLY after pipeline commits to final SQL
        pred_exec = introspector.execute_query(res.sql_query, default_limit=0)
        is_valid = "error" not in pred_exec and "results" in pred_exec
        ex_score = 0.0
        em_score = 0.0

        if is_valid:
            valid_count += 1
            pred_rows = pred_exec["results"]
            if _rows_multiset(pred_rows, item.order_sensitive) == _rows_multiset(gold_rows, item.order_sensitive):
                ex_score = 1.0
                ex_count += 1
                final_err_cat = "none"
            else:
                final_err_cat = "semantic_wrong_answer"
        else:
            final_err_cat = pred_exec.get("error_category", res.error_category or "execution_error")

        if _normalized_exact_match(res.sql_query, item.gold_sql):
            em_score = 1.0
            em_count += 1

        error_counts[final_err_cat] = error_counts.get(final_err_cat, 0) + 1
        reward_obj = compute_reward(
            execution_accuracy=ex_score,
            model_calls=res.model_calls,
            prompt_tokens=res.prompt_tokens,
            alpha=DEFAULT_ALPHA,
            beta=DEFAULT_BETA,
            max_model_calls=max_model_calls,
        )

        total_latency += res.latency_ms
        total_calls += res.model_calls
        total_tokens += res.prompt_tokens
        total_cost += reward_obj.normalized_cost
        total_reward += float(reward_obj.reward or 0.0)

        predictions.append(
            {
                "condition": condition_name,
                "example_id": item.example_id,
                "db_id": item.db_id,
                "difficulty": item.difficulty,
                "question": item.question,
                "gold_sql": item.gold_sql,
                "predicted_sql": res.sql_query,
                "valid_sql": is_valid,
                "execution_accuracy": ex_score,
                "exact_match": em_score,
                "error_category": final_err_cat,
                "stopping_reason": res.stopping_reason,
                "selected_example_ids": [d["example_id"] for d in res.selected_examples],
                "selected_examples": res.selected_examples,
                "sketch_sql": res.sketch_sql,
                "sketch_fallback_used": res.sketch_fallback_used,
                "model_calls": res.model_calls,
                "model_calls_breakdown": res.model_calls_breakdown,
                "prompt_tokens": res.prompt_tokens,
                "normalized_cost": round(reward_obj.normalized_cost, 4),
                "reward": round(float(reward_obj.reward or 0.0), 4),
                "latency_ms": res.latency_ms,
                "error": pred_exec.get("error"),
            }
        )

    n = max(1, len(eval_examples))
    summary = {
        "condition": condition_name,
        "retrieval_mode": retrieval_mode,
        "auto_repair": auto_repair,
        "oracle_diagnostic": oracle_diagnostic,
        "num_examples": len(eval_examples),
        "valid_sql_rate_pct": round(100.0 * valid_count / n, 1),
        "execution_accuracy_pct": round(100.0 * ex_count / n, 1),
        "exact_match_pct": round(100.0 * em_count / n, 1),
        "mean_latency_ms": round(total_latency / n, 1),
        "total_model_calls": total_calls,
        "mean_model_calls": round(total_calls / n, 2),
        "mean_prompt_tokens": round(total_tokens / n, 1),
        "mean_normalized_cost": round(total_cost / n, 4),
        "mean_reward": round(total_reward / n, 4),
        "error_breakdown": error_counts,
        "failures": valid_count < len(eval_examples),
    }
    return summary, predictions


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ADS multi-condition Text-to-SQL benchmark.")
    parser.add_argument("--dataset", choices=["fixture", "smoke", "spider", "bird"], default="fixture")
    parser.add_argument("--split", default="test", help="Evaluation split (val/test/dev)")
    parser.add_argument("--data-dir", default="", help="Root directory for Spider or BIRD data")
    parser.add_argument("--limit", type=int, default=None, help="Optional cap on eval examples")
    parser.add_argument("--model", default="qwen2.5-coder:7b", help="Ollama model tag")
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--w-struct", type=float, default=DEFAULT_W_STRUCT)
    parser.add_argument("--w-graph", type=float, default=DEFAULT_W_GRAPH)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--max-calls", type=int, default=DEFAULT_MAX_MODEL_CALLS)
    parser.add_argument("--max-context-tokens", type=int, default=3500)
    parser.add_argument("--offline-mock", action="store_true", help="Run deterministic offline mock LLM")
    parser.add_argument("--include-oracle", action="store_true", help="Also run separate oracle diagnostic")
    args = parser.parse_args()

    if args.dataset == "fixture":
        train_examples, schemas, eval_examples = load_fixture_benchmark(split=args.split)
        dataset_label = f"local_fixture_{args.split}"
    elif args.dataset == "smoke":
        train_examples, schemas, eval_examples = load_ecommerce_smoke_benchmark()
        dataset_label = "ecommerce_smoke_15"
    elif args.dataset == "spider":
        if not args.data_dir:
            raise SystemExit("Please pass --data-dir /path/to/spider_data")
        train_examples, schemas, eval_examples = load_spider_benchmark(Path(args.data_dir), split=args.split, limit=args.limit)
        dataset_label = f"spider_{args.split}_{len(eval_examples)}"
    else:
        if not args.data_dir:
            raise SystemExit("Please pass --data-dir /path/to/bird_data")
        train_examples, schemas, eval_examples = load_bird_benchmark(Path(args.data_dir), split=args.split, limit=args.limit)
        dataset_label = f"bird_{args.split}_{len(eval_examples)}"

    if args.limit is not None and args.dataset in ("fixture", "smoke"):
        eval_examples = eval_examples[: args.limit]

    encoder = SQLGraphEncoderService()
    demo_index = DemonstrationIndex.from_examples(
        examples=train_examples,
        schemas_by_db=schemas,
        encoder=encoder,
        enforce_train_only=True,
    )

    run_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + f"_{dataset_label}"
    run_dir = Path(__file__).resolve().parent / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    summaries: List[Dict[str, Any]] = []
    all_predictions: List[Dict[str, Any]] = []

    for cond_name, use_feedback in ALL_CONDITIONS:
        retrieval_mode = "hybrid" if cond_name == "hybrid_feedback" else cond_name
        print(f"Evaluating condition={cond_name} (n={len(eval_examples)})...")
        summary, preds = run_condition(
            condition_name=cond_name,
            retrieval_mode=retrieval_mode,
            auto_repair=use_feedback,
            eval_examples=eval_examples,
            demo_index=demo_index,
            schemas_by_db=schemas,
            model_name="offline_mock" if args.offline_mock else args.model,
            top_k=args.top_k,
            w_struct=args.w_struct,
            w_graph=args.w_graph,
            seed=args.seed,
            max_retries=args.max_retries,
            max_model_calls=args.max_calls,
            max_context_tokens=args.max_context_tokens,
            offline_mock=args.offline_mock,
            oracle_diagnostic=False,
        )
        summaries.append(summary)
        all_predictions.extend(preds)

    oracle_summary = None
    if args.include_oracle:
        print("Evaluating separate oracle_diagnostic run (not included in headline metrics)...")
        oracle_summary, oracle_preds = run_condition(
            condition_name="oracle_diagnostic",
            retrieval_mode="hybrid",
            auto_repair=True,
            eval_examples=eval_examples,
            demo_index=demo_index,
            schemas_by_db=schemas,
            model_name="offline_mock" if args.offline_mock else args.model,
            top_k=args.top_k,
            w_struct=args.w_struct,
            w_graph=args.w_graph,
            seed=args.seed,
            max_retries=args.max_retries,
            max_model_calls=args.max_calls,
            max_context_tokens=args.max_context_tokens,
            offline_mock=args.offline_mock,
            oracle_diagnostic=True,
        )
        all_predictions.extend(oracle_preds)

    run_config = {
        "run_id": run_id,
        "dataset_label": dataset_label,
        "split": args.split,
        "model": "offline_mock" if args.offline_mock else args.model,
        "gnn_encoder_status": encoder.status,
        "gnn_metadata": encoder.metadata,
        "train_examples_indexed": len(demo_index.records),
        "held_out_eval_examples": len(eval_examples),
        "held_out_eval_dbs": sorted({ex.db_id for ex in eval_examples}),
        "top_k": args.top_k,
        "w_struct": args.w_struct,
        "w_graph": args.w_graph,
        "seed": args.seed,
        "max_retries": args.max_retries,
        "max_model_calls": args.max_calls,
        "max_context_tokens": args.max_context_tokens,
        "published_comparison_targets": {
            "spider_published_ads_ex_pct": 88.6,
            "bird_published_ads_ex_pct": 85.7,
            "note": "Published paper figures for reference only; local measurements reported below.",
        },
    }

    (run_dir / "summary.json").write_text(
        json.dumps(
            {
                "config": run_config,
                "headline_summaries": summaries,
                "oracle_diagnostic_summary": oracle_summary,
            },
            indent=2,
        )
    )
    with (run_dir / "predictions.jsonl").open("w") as f:
        for p in all_predictions:
            f.write(json.dumps(p) + "\n")

    md_lines = [
        f"# ADS Evaluation Run: `{run_id}`",
        f"- **Dataset / Split:** `{dataset_label}` (`n={len(eval_examples)}`)",
        f"- **Model:** `{run_config['model']}` | **GNN Encoder:** `{encoder.status}`",
        f"- **Train Examples Indexed:** {len(demo_index.records)} (`source_split == 'train'` only)",
        f"- **Config:** `top_k={args.top_k}`, `w_struct={args.w_struct}`, `w_graph={args.w_graph}`, `seed={args.seed}`, `max_calls={args.max_calls}`",
        "",
        "| Condition | n | Valid SQL (%) | Exec Acc (EX %) | Exact Match (%) | Mean Calls | Mean Prompt Tokens | Mean Cost | Mean Reward | Mean Latency (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in summaries:
        md_lines.append(
            f"| {s['condition']} | {s['num_examples']} | {s['valid_sql_rate_pct']}% | {s['execution_accuracy_pct']}% | "
            f"{s['exact_match_pct']}% | {s['mean_model_calls']} | {s['mean_prompt_tokens']} | "
            f"{s['mean_normalized_cost']} | {s['mean_reward']} | {s['mean_latency_ms']} |"
        )
    if oracle_summary:
        s = oracle_summary
        md_lines.extend(
            [
                "",
                "## Separate Oracle Diagnostic (Not Headline)",
                f"- `oracle_diagnostic`: EX={s['execution_accuracy_pct']}%, Mean Calls={s['mean_model_calls']}, Mean Reward={s['mean_reward']}",
            ]
        )

    report_text = "\n".join(md_lines)
    (run_dir / "report.md").write_text(report_text)
    print(f"\nSaved run artifacts to: {run_dir}\n")
    print(report_text)


if __name__ == "__main__":
    main()
