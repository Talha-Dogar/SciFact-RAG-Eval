# Task 14: Contextual Relevancy Spot-Check

## Setup

- **Config**: `configs/l3_baseline_cr_spotcheck.yaml`
- **Sample file**: `configs/samples/dev_cr_sample.txt` (8 representative golden `dev` examples: 2 per `query_type`, 8 unique `source_claim_id`s)
- **Run folder**: `runs/20261201-215123_l3_baseline_cr_spotcheck_576fd39d`
- **Judge metric**: `contextual_relevancy` (DeepEval `ContextualRelevancyMetric` with `include_reason=False`)

## Results

### Per-example scores

| `query_id` | `query_type` | `contextual_relevancy` |
|---|---|---|
| `g012` | `direct_factual` | 0.0222 |
| `g008` | `direct_factual` | 0.2667 |
| `g028` | `conversational` | 0.0339 |
| `g031` | `conversational` | 0.4286 |
| `g056` | `evidence_explanation` | 0.1091 |
| `g053` | `evidence_explanation` | 0.4615 |
| `g076` | `unanswerable` | 0.1296 |
| `g077` | `unanswerable` | 0.0182 |

### Mean by `query_type` and overall

| Group | Mean `contextual_relevancy` |
|---|---|
| `direct_factual` (n=2) | 0.1444 |
| `conversational` (n=2) | 0.2312 |
| `evidence_explanation` (n=2) | 0.2853 |
| `unanswerable` (n=2) | 0.0739 |
| **Overall (n=8)** | **0.1837** |

## Caveat

- This is a non-binding spot-check on 8 golden `dev` examples (2 per `query_type`), not a full-split evaluation.
- Retrieved `doc_id` lists in `runs/20261201-215123_l3_baseline_cr_spotcheck_576fd39d/retrieval.jsonl` did not identically match `runs/20261201-154353_l3_baseline_17c3601b/retrieval.jsonl`.
