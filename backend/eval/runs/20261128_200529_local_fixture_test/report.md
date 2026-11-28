# ADS Evaluation Run: `20261128_200529_local_fixture_test`
- **Dataset / Split:** `local_fixture_test` (`n=8`)
- **Model:** `qwen2.5-coder:7b` | **GNN Encoder:** `trained_gnn_checkpoint`
- **Train Examples Indexed:** 20 (`source_split == 'train'` only)
- **Config:** `top_k=3`, `w_struct=0.45`, `w_graph=0.55`, `seed=42`, `max_calls=4`

| Condition | n | Valid SQL (%) | Exec Acc (EX %) | Exact Match (%) | Mean Calls | Mean Prompt Tokens | Mean Cost | Mean Reward | Mean Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| zero_shot | 8 | 100.0% | 87.5% | 25.0% | 1.0 | 1166.8 | 0.2278 | 0.8181 | 4642.9 |
| random | 8 | 100.0% | 100.0% | 25.0% | 1.0 | 1333.8 | 0.2389 | 0.9403 | 4927.8 |
| structure_only | 8 | 100.0% | 100.0% | 37.5% | 2.0 | 2515.8 | 0.4677 | 0.8831 | 13304.5 |
| graph_only | 8 | 100.0% | 100.0% | 37.5% | 2.0 | 2504.8 | 0.467 | 0.8833 | 15885.4 |
| hybrid | 8 | 100.0% | 100.0% | 37.5% | 2.0 | 2516.5 | 0.4678 | 0.8831 | 9525.4 |
| hybrid_feedback | 8 | 100.0% | 100.0% | 37.5% | 2.0 | 2516.5 | 0.4678 | 0.8831 | 8386.8 |