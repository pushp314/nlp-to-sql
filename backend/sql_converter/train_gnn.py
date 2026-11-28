"""
Reproducible training script for SQLGraphGNN using InfoNCE graph-contrastive learning
on `train`-split demonstrations ONLY.

Usage:
  cd backend && ./venv/bin/python -m sql_converter.train_gnn
"""

import argparse
import json
from pathlib import Path

from .demo_index import FIXTURE_PATH
from .sql_graph_gnn import DEFAULT_CHECKPOINT_PATH, train_sql_gnn_encoder


def main() -> None:
    parser = argparse.ArgumentParser(description="Train SQLGraphGNN encoder on train demonstrations.")
    parser.add_argument("--fixture", default=str(FIXTURE_PATH), help="Path to demonstration JSON fixture")
    parser.add_argument("--out", default=str(DEFAULT_CHECKPOINT_PATH), help="Output checkpoint path")
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    payload = json.loads(Path(args.fixture).read_text())
    train_examples = [ex for ex in payload.get("examples", []) if ex.get("source_split") == "train"]
    result = train_sql_gnn_encoder(
        train_examples=train_examples,
        checkpoint_path=Path(args.out),
        epochs=args.epochs,
        seed=args.seed,
    )
    print(json.dumps(result["metadata"], indent=2))


if __name__ == "__main__":
    main()
