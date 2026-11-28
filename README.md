# Adaptive Demonstration Selection (ADS) Text-to-SQL Reproduction & Platform

A full-stack, security-hardened **Natural Language to SQL**, **Schema Introspection**, **ER Diagram**, and **Django ORM Code Generation** platform implementing and evaluating the April 2025 paper:

> **Adaptive Demonstration Selection with Reinforcement Feedback for Enhanced Text-to-SQL Generation**
> Sameeksh Thakur, Saurabh Chandra, Shekhar Sahu, Pushp Raj Sharma, Manoj Kumar Singh — *IJRPR Vol. 6, Issue 4 (April 2025), pp. 13198–13202* ([Publisher PDF](https://ijrpr.com/uploads/V6ISSUE4/IJRPR43457.pdf)).

- **Reproduction Date:** `2026-11-29`
- **Source Branch / Base Revision:** Branch `feat/ads-reproduction` branched from `4452ba7` (immediately following `a5dfe63` on `main`; original commits and archived `backend/eval/results_latest.json` preserved intact).

---

## System & ADS Pipeline Architecture

```mermaid
flowchart LR
    UI["React + TypeScript UI<br/>(Mode Selector & Expandable Selected Demos)"] --> API["Django REST API<br/>(/api/queries/?include_retrieval_details=true)"]
    API --> SL["Stage 1: Schema Linker<br/>(TF-IDF + 1-Hop FK Graph)"]
    SL --> SK["Stage 2a: Preliminary SQL Sketch<br/>(Zero-Shot LLM, AST Fallback on Parse Error)"]
    SK --> RET["Stage 2b: Leak-Free Train Demo Index<br/>(SQLGlot AST pq-gram + InfoNCE GNN Cosine)"]
    RET --> GEN["Stage 3: Budgeted Prompt Generation<br/>(Local Ollama: qwen2.5-coder:7b)"]
    GEN --> FB["Stage 4: Bounded Observable Feedback<br/>(sqlglot AST + EXPLAIN + Read-Only Timeout)"]
    FB -- "Error & budget remaining (<=2 retries)" --> GEN
    FB -- "Commit" --> DB[("Read-Only Target DB<br/>SQLite / MySQL")]
```

---

## Reproduction Choices (Where the Paper Leaves Details Open)

| Component | Paper Reference | Documented Implementation Choice |
|---|---|---|
| **Preliminary SQL Sketch** | Section B (p. 13199) compares *input SQL* against candidate SQL | Because only an English question is available at inference time, we generate a preliminary zero-shot SQL sketch (counted as `1` LLM call) for AST & GNN comparison. If `sqlglot` fails to parse the sketch, we fall back to the deterministic `NLPtoSQL` rule-based sketch and record `sketch_fallback_used=True`. |
| **AST Tree-Edit Approximation** | pq-gram approximations ([13]–[14], p. 13199) | `sql_ast_pqgram.py` normalizes SQLGlot ASTs (preserving `Join`, `Group`, `Having`, `AggFunc`, `Subquery`, `With`, set ops) and computes symmetric `(p=2, q=3)`-gram multiset similarity. |
| **SQL Query Graph & GNN** | Typed graph + GNN + contrastive learning (pp. 13199–13200) | `sql_graph_gnn.py` constructs typed graphs (`CLAUSE:*`, `OP:*`, `AGG:*`, `REF:TABLE`, `REF:COLUMN`; edges `CLAUSE_CONTAINS`, `JOIN_EDGE`, `FILTER_ON`, `AGGREGATES`, `SUBQUERY_OF`, `COL_OF_TABLE`, `PREDICATE_OP`), encoded by a 2-layer `SQLGraphGNN` (64-dim) trained via **Symmetric InfoNCE (NT-Xent)** loss (`train_gnn.py`, `seed=42`, `epochs=80`) on `train` split only. Cosine similarity is mapped monotonically via `(cos + 1) / 2`. An intermediate `HeuristicGraphHistogramSimilarity` baseline is also retained. |
| **Hybrid Scoring & Budget** | Weighted combination + prompt packing | `score = (w_struct * sim_ast + w_graph * sim_graph) / (w_struct + w_graph)` with defaults `w_struct=0.45`, `w_graph=0.55`, `top_k=3`, `max_context_tokens=3500` (16 GB MacBook Air sequential config). |
| **Reward & Feedback** | $R = \alpha \cdot \text{EX} - \beta \cdot \text{Cost}$ (p. 13200) | $\alpha=1.0$, $\beta=0.25$, threshold $=0.70$, `max_model_calls=4` (sketch + generation + up to 2 repairs), `cost = 0.6*(calls/4) + 0.4*min(1, tokens/6000)`. Live mode reports `semantic_correctness="unknown"` and uses **observable diagnostics only** (`parse_error`, `unresolved_identifier`, `execution_error`). Labelled evaluation scores predictions post-commit. |

---

## Evaluation & Supported Benchmarks

### 1. Local Fixture Evaluation (Live `qwen2.5-coder:7b`, Run `20261128_200529_local_fixture_test`)
- **Train pool:** 20 worked examples (`university`, `hospital`, `library`, `source_split="train"` only).
- **Held-out test split:** 8 `ecommerce` queries (`test_ecom_01`–`test_ecom_08`, reference SQL & labels excluded from retrieval/inference).

| Condition | n | Valid SQL (%) | Exec Acc (EX %) | Exact Match (%) | Mean Calls | Mean Prompt Tokens | Mean Cost | Mean Reward | Mean Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `zero_shot` | 8 | 100.0% | 87.5% | 25.0% | 1.0 | 1166.8 | 0.2278 | 0.8181 | 4642.9 |
| `random` | 8 | 100.0% | 100.0% | 25.0% | 1.0 | 1333.8 | 0.2389 | 0.9403 | 4927.8 |
| `structure_only` | 8 | 100.0% | 100.0% | 37.5% | 2.0 | 2515.8 | 0.4677 | 0.8831 | 13304.5 |
| `graph_only` | 8 | 100.0% | 100.0% | 37.5% | 2.0 | 2504.8 | 0.4670 | 0.8833 | 15885.4 |
| `hybrid` | 8 | 100.0% | 100.0% | 37.5% | 2.0 | 2516.5 | 0.4678 | 0.8831 | 9525.4 |
| `hybrid_feedback` | 8 | 100.0% | 100.0% | 37.5% | 2.0 | 2516.5 | 0.4678 | 0.8831 | 8386.8 |

*Note:* Published paper comparison targets are **88.6% on Spider** and **85.7% on BIRD** (Thakur et al., April 2025, Table II). Local Spider/BIRD dataset archives are not bundled in this repository; external adapters in `backend/eval/adapters.py` support running full or subset evaluations once supplied locally.

### 2. Supported Benchmark Layouts
- **Spider 1.0 (`--dataset spider`):** Expects `tables.json`, `train_spider.json` (optional `train_others.json`), `dev.json`, and `database/<db_id>/<db_id>.sqlite`.
- **BIRD-SQL (`--dataset bird`):** Expects `train/train.json`, `train/train_tables.json`, `dev/dev.json`, `dev/dev_tables.json`, and `dev/dev_databases/<db_id>/<db_id>.sqlite`.

---

## Reproducible Commands

### Run Tests (24 unit & integration tests, including live Ollama smoke test)
```bash
cd backend && ./venv/bin/pytest -v
```

### Train / Verify GNN Checkpoint (Train Split Only)
```bash
cd backend && ./venv/bin/python -m sql_converter.train_gnn
```

### Run Evaluators
```bash
# 1. Deterministic offline fixture (no Ollama required)
cd backend && ./venv/bin/python eval/ads_benchmark.py --dataset fixture --split test --offline-mock

# 2. Live local Ollama on redistributable fixture
cd backend && ./venv/bin/python eval/ads_benchmark.py --dataset fixture --split test --model qwen2.5-coder:7b

# 3. 15-query e-commerce smoke suite (live Ollama)
cd backend && ./venv/bin/python eval/ads_benchmark.py --dataset smoke --model qwen2.5-coder:7b

# 4. Spider 1.0 (when supplied locally)
cd backend && ./venv/bin/python eval/ads_benchmark.py --dataset spider --data-dir /path/to/spider_data --split dev --model qwen2.5-coder:7b

# 5. BIRD-SQL (when supplied locally)
cd backend && ./venv/bin/python eval/ads_benchmark.py --dataset bird --data-dir /path/to/bird_data --split dev --model qwen2.5-coder:7b
```

### Start Web Application
```bash
# Terminal 1 (Backend on :8000)
cd backend && ./venv/bin/python manage.py runserver 8000

# Terminal 2 (Frontend on :5173)
cd frontend && npm run dev
```
