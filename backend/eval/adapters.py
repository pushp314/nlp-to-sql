"""
Dataset Adapters for Local Fixture, E-Commerce Smoke Suite, Spider 1.0, and BIRD.

Enforces strict train/val/test split isolation so only `train` demonstrations
are ever indexed for retrieval, while reference SQL and expected answers stay
strictly outside inference and retrieval.
"""

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sql_converter.db_introspector import DatabaseIntrospector
from sql_converter.sample_db import ensure_sample_database


EVAL_DIR = Path(__file__).resolve().parent
DEFAULT_FIXTURE_PATH = EVAL_DIR / "fixtures" / "ads_demo_fixture.json"
DEFAULT_SMOKE_PATH = EVAL_DIR / "dataset.json"


@dataclass
class EvalExample:
    example_id: str
    split: str  # "train" | "val" | "test" | "dev"
    db_id: str
    db_path: str
    question: str
    gold_sql: str
    difficulty: str = "medium"
    order_sensitive: bool = False
    evidence: str = ""


def _convert_spider_tables_json(tables_path: Path) -> Dict[str, Dict[str, Any]]:
    """Convert Spider/BIRD `tables.json` schema definitions into internal schema dicts."""
    raw_list = json.loads(tables_path.read_text())
    schemas: Dict[str, Dict[str, Any]] = {}
    for db in raw_list:
        db_id = db["db_id"]
        table_names = db["table_names_original"]
        col_names = db["column_names_original"]
        col_types = db.get("column_types", ["text"] * len(col_names))
        pk_indices = set(db.get("primary_keys", []))

        tables: Dict[str, Any] = {t: {"columns": [], "primary_keys": []} for t in table_names}
        for col_idx, (t_idx, c_name) in enumerate(col_names):
            if t_idx < 0:
                continue
            t_name = table_names[t_idx]
            is_pk = col_idx in pk_indices
            tables[t_name]["columns"].append(
                {
                    "Field": c_name,
                    "Type": str(col_types[col_idx]).upper(),
                    "Null": "NO" if is_pk else "YES",
                    "Key": "PRI" if is_pk else "",
                }
            )
            if is_pk:
                tables[t_name]["primary_keys"].append(c_name)

        relationships = []
        for src_idx, tgt_idx in db.get("foreign_keys", []):
            src_t_idx, src_col = col_names[src_idx]
            tgt_t_idx, tgt_col = col_names[tgt_idx]
            if src_t_idx >= 0 and tgt_t_idx >= 0:
                relationships.append(
                    {
                        "source_table": table_names[src_t_idx],
                        "source_column": src_col,
                        "target_table": table_names[tgt_t_idx],
                        "target_column": tgt_col,
                    }
                )

        schemas[db_id] = {"db_type": "sqlite", "tables": tables, "relationships": relationships}
    return schemas


def load_fixture_benchmark(
    split: str = "test",
    fixture_path: Path = DEFAULT_FIXTURE_PATH,
) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]], List[EvalExample]]:
    """
    Load the redistributable ADS fixture (`train` demos + `val` or `test` eval items).
    Returns: (train_examples, schemas_by_db, eval_examples)
    """
    payload = json.loads(Path(fixture_path).read_text())
    db_path = str(ensure_sample_database())
    schemas = payload.get("schemas", {})

    train_examples = [ex for ex in payload["examples"] if ex.get("source_split") == "train"]
    eval_examples = []
    for ex in payload["examples"]:
        if ex.get("source_split") == split:
            eval_examples.append(
                EvalExample(
                    example_id=ex["example_id"],
                    split=split,
                    db_id=ex["db_id"],
                    db_path=db_path,
                    question=ex["question"],
                    gold_sql=ex["sql"],
                    difficulty=ex.get("difficulty", "medium"),
                    order_sensitive=bool(ex.get("order_sensitive", False)),
                )
            )
    return train_examples, schemas, eval_examples


def load_ecommerce_smoke_benchmark(
    fixture_path: Path = DEFAULT_FIXTURE_PATH,
    smoke_path: Path = DEFAULT_SMOKE_PATH,
) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]], List[EvalExample]]:
    """Load the 15-query e-commerce smoke suite alongside train-only demonstrations."""
    payload = json.loads(Path(fixture_path).read_text())
    db_path = str(ensure_sample_database())
    schemas = payload.get("schemas", {})
    train_examples = [ex for ex in payload["examples"] if ex.get("source_split") == "train"]

    raw_smoke = json.loads(Path(smoke_path).read_text())
    eval_examples = [
        EvalExample(
            example_id=item["id"],
            split="smoke",
            db_id="ecommerce",
            db_path=db_path,
            question=item["question"],
            gold_sql=item["gold_sql"],
            difficulty=item.get("difficulty", "medium"),
            order_sensitive=bool(item.get("order_sensitive", False)),
        )
        for item in raw_smoke
    ]
    return train_examples, schemas, eval_examples


def load_spider_benchmark(
    spider_dir: Path,
    split: str = "dev",
    limit: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]], List[EvalExample]]:
    """
    Adapter for locally supplied Spider 1.0 dataset.

    Expected layout under `spider_dir`:
      - `tables.json`
      - `train_spider.json` (and optional `train_others.json`)
      - `dev.json`
      - `database/<db_id>/<db_id>.sqlite`
    """
    spider_dir = Path(spider_dir)
    tables_path = spider_dir / "tables.json"
    train_path = spider_dir / "train_spider.json"
    eval_path = spider_dir / ("dev.json" if split in ("dev", "val", "test") else f"{split}.json")
    db_root = spider_dir / "database"

    missing = [str(p) for p in (tables_path, train_path, eval_path, db_root) if not p.exists()]
    if missing:
        raise FileNotFoundError(
            "Spider 1.0 dataset not found at expected layout. Missing: "
            + ", ".join(missing)
            + ". Place Spider files (`tables.json`, `train_spider.json`, `dev.json`, `database/<db_id>/<db_id>.sqlite`) "
            f"under '{spider_dir}' and re-run."
        )

    schemas = _convert_spider_tables_json(tables_path)
    raw_train = json.loads(train_path.read_text())
    others_path = spider_dir / "train_others.json"
    if others_path.exists():
        raw_train.extend(json.loads(others_path.read_text()))

    train_examples = [
        {
            "example_id": f"spider_train_{idx:05d}",
            "source_split": "train",
            "db_id": item["db_id"],
            "question": item["question"],
            "sql": item["query"],
        }
        for idx, item in enumerate(raw_train)
    ]

    raw_eval = json.loads(eval_path.read_text())
    if limit is not None:
        raw_eval = raw_eval[:limit]

    eval_examples = []
    for idx, item in enumerate(raw_eval):
        db_id = item["db_id"]
        sqlite_path = db_root / db_id / f"{db_id}.sqlite"
        eval_examples.append(
            EvalExample(
                example_id=f"spider_{split}_{idx:04d}",
                split=split,
                db_id=db_id,
                db_path=str(sqlite_path),
                question=item["question"],
                gold_sql=item["query"],
                order_sensitive="order by" in item["query"].lower(),
            )
        )
    return train_examples, schemas, eval_examples


def load_bird_benchmark(
    bird_dir: Path,
    split: str = "dev",
    limit: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]], List[EvalExample]]:
    """
    Adapter for locally supplied BIRD-SQL dataset.

    Expected layout under `bird_dir`:
      - `train/train.json`, `train/train_tables.json`
      - `dev/dev.json`, `dev/dev_tables.json`, `dev/dev_databases/<db_id>/<db_id>.sqlite`
    """
    bird_dir = Path(bird_dir)
    train_json = bird_dir / "train" / "train.json"
    train_tables = bird_dir / "train" / "train_tables.json"
    dev_json = bird_dir / "dev" / "dev.json"
    dev_tables = bird_dir / "dev" / "dev_tables.json"
    dev_dbs = bird_dir / "dev" / "dev_databases"

    missing = [str(p) for p in (train_json, train_tables, dev_json, dev_tables, dev_dbs) if not p.exists()]
    if missing:
        raise FileNotFoundError(
            "BIRD-SQL dataset not found at expected layout. Missing: "
            + ", ".join(missing)
            + ". Place BIRD train/ and dev/ directories under "
            f"'{bird_dir}' and re-run."
        )

    schemas = {
        **_convert_spider_tables_json(train_tables),
        **_convert_spider_tables_json(dev_tables),
    }

    raw_train = json.loads(train_json.read_text())
    train_examples = [
        {
            "example_id": f"bird_train_{idx:05d}",
            "source_split": "train",
            "db_id": item["db_id"],
            "question": item["question"],
            "sql": item["SQL"],
        }
        for idx, item in enumerate(raw_train)
    ]

    raw_eval = json.loads(dev_json.read_text())
    if limit is not None:
        raw_eval = raw_eval[:limit]

    eval_examples = []
    for idx, item in enumerate(raw_eval):
        db_id = item["db_id"]
        sqlite_path = dev_dbs / db_id / f"{db_id}.sqlite"
        q_text = item["question"]
        if item.get("evidence"):
            q_text = f"{q_text} (Hint: {item['evidence']})"
        eval_examples.append(
            EvalExample(
                example_id=f"bird_{split}_{item.get('question_id', idx)}",
                split=split,
                db_id=db_id,
                db_path=str(sqlite_path),
                question=q_text,
                gold_sql=item["SQL"],
                difficulty=item.get("difficulty", "moderate"),
                order_sensitive="order by" in item["SQL"].lower(),
                evidence=item.get("evidence", ""),
            )
        )
    return train_examples, schemas, eval_examples
