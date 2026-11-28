# ADS Evaluation Run: `20261128_200519_local_fixture_test`
- **Dataset / Split:** `local_fixture_test` (`n=8`)
- **Model:** `offline_mock` | **GNN Encoder:** `trained_gnn_checkpoint`
- **Train Examples Indexed:** 20 (`source_split == 'train'` only)
- **Config:** `top_k=3`, `w_struct=0.45`, `w_graph=0.55`, `seed=42`, `max_calls=4`

| Condition | n | Valid SQL (%) | Exec Acc (EX %) | Exact Match (%) | Mean Calls | Mean Prompt Tokens | Mean Cost | Mean Reward | Mean Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| zero_shot | 8 | 100.0% | 37.5% | 25.0% | 1.0 | 789.2 | 0.2026 | 0.3243 | 1.8 |
| random | 8 | 0.0% | 0.0% | 0.0% | 1.0 | 789.2 | 0.2026 | -0.0507 | 1.4 |
| structure_only | 8 | 100.0% | 100.0% | 62.5% | 2.0 | 1578.5 | 0.4052 | 0.8987 | 2.8 |
| graph_only | 8 | 100.0% | 100.0% | 62.5% | 2.0 | 1578.5 | 0.4052 | 0.8987 | 2.6 |
| hybrid | 8 | 100.0% | 100.0% | 62.5% | 2.0 | 1578.5 | 0.4052 | 0.8987 | 2.4 |
| hybrid_feedback | 8 | 100.0% | 100.0% | 62.5% | 2.0 | 1578.5 | 0.4052 | 0.8987 | 2.9 |