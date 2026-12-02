# Baseline

> Results from task 7 and later tasks are appended here as sections.

## L1 retrieval (task 7)

> [!NOTE]
> This section will be filled after the user runs the verification commands.
> Run: `uv run rageval run --config configs/l1_baseline.yaml`

| Field | Value |
|---|---|
| Run folder | `runs/20261201-103845_l1_baseline_46d8b70d` |
| recall_at_5 | 1.0000 |
| recall_at_20 | 1.0000 |
| mrr | 0.9097 |
| ndcg_at_5 | 0.9330 |
| ndcg_at_20 | 0.9330 |
| Scored examples | 29 |
| Excluded (unanswerable) | 5 |

### Main weaknesses

None with zero recall (`recall_at_5 = 1.0`, `recall_at_20 = 1.0`).

## L2 generation

| Field | Value |
|---|---|
| Run folder | `runs/20261201-102718_l2_baseline_15952083` |
| verdict_accuracy | 0.7586 |
| verdict_macro_f1 | 0.7584 |
| verdict_f1 (SUPPORT / CONTRADICT / NOT_ENOUGH_INFO) | 0.7692 / 0.7368 / 0.7692 |
| abstention_accuracy | 0.8966 |
| missed_abstention_rate | 0.0000 |
| false_abstention_rate | 0.1250 |
| citation_validity | 0.9310 |
| citation_precision | 0.9310 |
| citation_recall | 0.9310 |
| faithfulness | 1.0000 |
| answer_relevancy | 0.9655 |
| unparsed_count | 0 |
| Scored examples | 29 |

### Main weaknesses

- `CONTRADICT` has the lowest per-class F1 (`0.7368`, 7/12 correct; 4 misclassified as `SUPPORT`, 1 as `NOT_ENOUGH_INFO`).
- `false_abstention_rate` is `0.1250` (3/24 answerable claims predicted as `NOT_ENOUGH_INFO`: 2 `SUPPORT`, 1 `CONTRADICT`).

## L3 baseline (task 9)

Approval: approved

| Field | Value |
|---|---|
| Run folder | `runs/20261201-154353_l3_baseline_17c3601b` |
| recall_at_5 | 1.0000 |
| recall_at_20 | 1.0000 |
| mrr | 0.9097 |
| ndcg_at_5 | 0.9330 |
| ndcg_at_20 | 0.9330 |
| verdict_accuracy | 0.7931 |
| verdict_macro_f1 | 0.8009 |
| verdict_f1 (SUPPORT / CONTRADICT / NOT_ENOUGH_INFO) | 0.7692 / 0.8000 / 0.8333 |
| abstention_accuracy | 0.9310 |
| missed_abstention_rate | 0.0000 |
| false_abstention_rate | 0.0833 |
| citation_validity | 0.9655 |
| citation_precision | 0.8563 |
| citation_recall | 0.9310 |
| faithfulness | 1.0000 |
| answer_relevancy | 1.0000 |
| unparsed_count | 0 |
| Scored examples | 29 |
| Excluded from retrieval (unanswerable) | 5 |
| Retrieval latency (p50 / p95 ms) | 28.4 / 109.6 |
| Generation latency (p50 / p95 ms) | 7707.5 / 22654.0 |
| Total tokens (prompt / completion) | 79671 (59398 / 20273) |

### Main weaknesses

- `CONTRADICT` has the lowest recall (8/12 correct; 4 misclassified as `SUPPORT`, `generation_error`: 4).
- `false_abstention_rate` is `0.0833` (2/24 answerable `SUPPORT` claims predicted as `NOT_ENOUGH_INFO`).
