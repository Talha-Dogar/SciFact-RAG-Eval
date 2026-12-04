# Variant plan (task 4)

Comparative evaluation happens only at L3 (end to end), on the golden dev set. L1 and L2 numbers from the baseline are diagnostics, not the yardstick. The test split is not used for variant comparison. See `docs/decisions/03_metrics.md` for metric definitions.

## Rules

- Each variant changes exactly one component slot. Everything else matches `baseline-v1`: golden dev set, prompts, generator, judge, seed, `repeats: 1`.
- Variant cap: 5 (V1 to V5). No variant is added without a new decision here.
- No bundling during task 10. A combined run is allowed only after task 11, labelled `V-combo`, as a confirmation run and not a new hypothesis.
- Every variant is scored on the same queries as the baseline (paired comparison).

## Variants

| ID | Slot | Baseline | Variant | Hypothesis | Expected failure-cause shift |
|---|---|---|---|---|---|
| V1 | Retrieval method | Dense (`bge-small-en-v1.5`) | Hybrid dense + BM25 (RRF) | Scientific terminology favours lexical matching, so recall rises | Fewer `retrieval_miss` |
| V2 | Reranker | None | `cross-encoder/ms-marco-MiniLM-L-6-v2`, top-20 to top-5 | Better ranking improves citation precision and faithfulness | Fewer `ranking_loss` |
| V3 | Embedding model | `bge-small-en-v1.5` | `SmartComponents/bge-micro-v2` | A smaller, faster embedding model lowers retrieval quality and may degrade end-to-end metrics | More `retrieval_miss` |
| V4 | Top-K to generator | K = 5 | K = 3 | Gold evidence is usually one document, so less context reduces noise | Fewer `unsupported_answer`, possible more `retrieval_miss` |
| V5 | Prompt | `rag_grounded_v1` | `rag_grounded_v2` (stricter abstention and citation rules) | Clearer rules cut abstention and citation errors | Fewer `missed_abstention` and `citation_error` |

Chunking is dropped from this plan: abstracts are short and the expected effect is small.

## Primary metric and guardrails

- **Primary metric:** L3 verdict macro-F1 (headline for every variant).
- **Secondary (reported, not decisive):** `deepeval` faithfulness, citation precision/recall/validity, abstention accuracy.
- **Guardrails** (a breach blocks adoption):
  - Abstention accuracy does not drop by more than 5 points absolute versus baseline.
  - Citation validity does not drop by more than 5 points absolute versus baseline.
  - End-to-end p50 latency stays at or below 2x baseline p50.

## Adopt rule

1. Compute the per-variant delta in verdict macro-F1 versus baseline on the same dev queries.
2. Estimate the delta's 95% CI with a paired bootstrap: resample queries with replacement (10,000 resamples, fixed seed), recompute macro-F1 for baseline and variant on each resample, and take the percentile interval of the differences.
3. Decide:
   - **Adopted:** delta > 0, the CI excludes zero, and no guardrail is breached.
   - **Rejected:** delta < 0 and the CI excludes zero, or a guardrail is breached.
   - **Inconclusive:** the CI includes zero. Record "no reliable difference"; do not adopt.

## Small-sample caveat

The golden dev set is small (about 31 examples), so most CIs will be wide and many variants will be inconclusive. Report this plainly. An inconclusive result is a valid finding. Do not loosen the rule after seeing results.

## Per-variant findings

Each variant writes `docs/findings/10_V<n>.md` with: the single change, the config diff, macro-F1 delta with CI, secondary metrics, guardrail status, the failure-cause breakdown versus baseline, and the adopt decision.
