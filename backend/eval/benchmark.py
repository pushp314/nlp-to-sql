"""
Empirical Text-to-SQL Ablation Benchmark Script.

Evaluates:
  - Valid SQL Rate (%)
  - Strict Execution Accuracy (EX %)
  - Superset Execution Accuracy (Superset EX %, allowing extra ID columns)
  - Self-Repair Recovery Count
  - Mean Inference Latency (ms)

Usage:
  cd backend && ./venv/bin/python eval/benchmark.py --model qwen2.5-coder:7b
"""

import argparse
import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nlp_to_sql.settings")

import django
django.setup()

from sql_converter.db_introspector import DatabaseIntrospector
from sql_converter.nlp_processor import NLToSQLPipeline
from sql_converter.sample_db import ensure_sample_database


def _normalize_value(val):
    if isinstance(val, float):
        return round(val, 2)
    return val


def _rows_to_multiset(rows, order_sensitive: bool):
    tuples = [tuple(_normalize_value(v) for v in row.values()) for row in rows]
    if order_sensitive:
        return tuples
    return sorted(tuples, key=lambda t: tuple(str(x) for x in t))


def _is_superset_match(pred_rows, gold_rows, order_sensitive: bool) -> bool:
    """Check if every gold row's values are a subsequence of the corresponding predicted row."""
    if len(pred_rows) != len(gold_rows):
        return False

    def _norm_row(r):
        return [_normalize_value(v) for v in r.values()]

    p_list = [_norm_row(r) for r in pred_rows]
    g_list = [_norm_row(r) for r in gold_rows]

    if not order_sensitive:
        p_list = sorted(p_list, key=lambda row: [str(x) for x in row])
        g_list = sorted(g_list, key=lambda row: [str(x) for x in row])

    for p_row, g_row in zip(p_list, g_list):
        # Every value in g_row must appear in p_row in order
        it = iter(p_row)
        if not all(val in it for val in g_row):
            return False
    return True


def evaluate_config(
    name: str,
    dataset: list,
    introspector: DatabaseIntrospector,
    schema_with_samples: dict,
    schema_no_samples: dict,
    mode: str,
    model: str,
    use_schema_linking: bool,
    auto_repair: bool,
    include_samples: bool,
):
    schema = schema_with_samples if include_samples else schema_no_samples
    pipeline = NLToSQLPipeline(introspector=introspector, schema=schema)

    records = []
    valid_count = 0
    ex_match_count = 0
    superset_match_count = 0
    repaired_success = 0
    total_latency = 0

    for item in dataset:
        gold_exec = introspector.execute_query(item["gold_sql"])
        gold_rows = gold_exec.get("results", [])

        result = pipeline.run(
            nl_query=item["question"],
            mode=mode,
            model=model,
            use_schema_linking=use_schema_linking,
            auto_repair=auto_repair,
            include_samples=include_samples,
        )
        total_latency += result.latency_ms

        exec_res = introspector.execute_query(result.sql_query)
        is_valid = "error" not in exec_res and "results" in exec_res
        if is_valid:
            valid_count += 1

        is_ex_match = False
        is_superset = False
        if is_valid:
            pred_norm = _rows_to_multiset(exec_res["results"], item["order_sensitive"])
            gold_norm = _rows_to_multiset(gold_rows, item["order_sensitive"])
            is_ex_match = pred_norm == gold_norm
            is_superset = is_ex_match or _is_superset_match(
                exec_res["results"], gold_rows, item["order_sensitive"]
            )
            if is_ex_match:
                ex_match_count += 1
            if is_superset:
                superset_match_count += 1
                if result.repair_attempts > 0:
                    repaired_success += 1

        records.append(
            {
                "id": item["id"],
                "difficulty": item["difficulty"],
                "valid_sql": is_valid,
                "execution_match": is_ex_match,
                "superset_match": is_superset,
                "repair_attempts": result.repair_attempts,
                "latency_ms": result.latency_ms,
                "predicted_sql": result.sql_query,
                "error": exec_res.get("error"),
            }
        )

    n = len(dataset)
    summary = {
        "configuration": name,
        "total_queries": n,
        "valid_sql_rate_pct": round(100.0 * valid_count / n, 1),
        "strict_ex_pct": round(100.0 * ex_match_count / n, 1),
        "superset_ex_pct": round(100.0 * superset_match_count / n, 1),
        "repaired_successes": repaired_success,
        "mean_latency_ms": round(total_latency / n, 1),
        "by_difficulty": {},
    }

    for tier in ("easy", "medium", "hard"):
        subset = [r for r in records if r["difficulty"] == tier]
        if subset:
            tier_ex = sum(1 for r in subset if r["superset_match"])
            summary["by_difficulty"][tier] = f"{tier_ex}/{len(subset)} ({round(100*tier_ex/len(subset), 1)}%)"

    return summary, records


def main():
    parser = argparse.ArgumentParser(description="Run Text-to-SQL ablation benchmark.")
    parser.add_argument("--model", default="qwen2.5-coder:7b", help="Ollama model tag")
    args = parser.parse_args()

    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path)})
    schema_with_samples = introspector.get_database_schema(include_samples=True)
    schema_no_samples = introspector.get_database_schema(include_samples=False)

    dataset_path = Path(__file__).resolve().parent / "dataset.json"
    dataset = json.loads(dataset_path.read_text())

    configs = [
        {
            "name": "1. Baseline (NLTK/Regex)",
            "mode": "rule_based",
            "use_schema_linking": False,
            "auto_repair": False,
            "include_samples": False,
        },
        {
            "name": f"2. Zero-Shot ({args.model})",
            "mode": "llm",
            "use_schema_linking": False,
            "auto_repair": False,
            "include_samples": False,
        },
        {
            "name": f"3. Full RAG + Self-Repair ({args.model})",
            "mode": "llm",
            "use_schema_linking": True,
            "auto_repair": True,
            "include_samples": True,
        },
    ]

    all_summaries = []
    all_details = {}
    for cfg in configs:
        print(f"Running {cfg['name']}...")
        summary, details = evaluate_config(
            name=cfg["name"],
            dataset=dataset,
            introspector=introspector,
            schema_with_samples=schema_with_samples,
            schema_no_samples=schema_no_samples,
            mode=cfg["mode"],
            model=args.model,
            use_schema_linking=cfg["use_schema_linking"],
            auto_repair=cfg["auto_repair"],
            include_samples=cfg["include_samples"],
        )
        all_summaries.append(summary)
        all_details[cfg["name"]] = details

    out_path = Path(__file__).resolve().parent / "results_latest.json"
    out_path.write_text(json.dumps({"summaries": all_summaries, "details": all_details}, indent=2))

    print("\n### Benchmark Results Summary\n")
    print("| Configuration | Valid SQL (%) | Strict EX (%) | Superset EX (%) | Easy | Medium | Hard | Mean Latency (ms) |")
    print("|---|---:|---:|---:|---|---|---|---:|")
    for s in all_summaries:
        d = s["by_difficulty"]
        print(
            f"| {s['configuration']} | {s['valid_sql_rate_pct']}% | {s['strict_ex_pct']}% | {s['superset_ex_pct']}% | "
            f"{d.get('easy', '-')} | {d.get('medium', '-')} | {d.get('hard', '-')} | {s['mean_latency_ms']} |"
        )


if __name__ == "__main__":
    main()
