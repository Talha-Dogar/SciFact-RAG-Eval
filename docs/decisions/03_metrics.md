# Decision 03: Metrics per level, tiers, golden-set requirements

## Use case

Given a scientific claim as input, the system searches a corpus of scientific paper abstracts (SciFact, 5,183 abstracts), retrieves the papers that bear on the claim, and returns a verdict (SUPPORT, CONTRADICT, or NOT_ENOUGH_INFO) with citations to the evidence sentences. The goal is to validate the claim against the corpus, not to check which paper a claim originated from.

Three levels are evaluated separately:
- **L1 Retriever:** does the right paper reach the generator?
- **L2 Generator (gold context):** given the right papers, is the verdict and citation correct?
- **L3 End to end:** what does a real user get, and which component caused each failure?

Ground truth comes from each claim's `evidence` field in the labeled splits (see `docs/findings/02_dataset.md`). The SciFact `claims_test.jsonl` has no labels and is not used. The golden file's own `test` partition is held out: it is not used for tuning, variant comparison, or the contextual relevancy spot-check (task 14, which uses dev examples). It is reserved for a possible single final run, which needs its own decision first.

## Tiers

- **Tier A (deterministic, free):** run at every level where applicable.
- **Tier B (LLM-judged via `deepeval`, paid):** run at L2 and L3; use `--limit` during development. Use the native `deepeval` metric where one exists. Use `GEval` only for a judged criterion that no native metric covers.

## L1: Retriever

Data: golden set dev partition (`source: golden`, `split: dev`). Relevance is binary at document level based on `GoldEvidence.document_id`. Examples with empty gold evidence (unanswerable / NEI) are excluded from retrieval metrics by the harness and reported as an excluded count.

| Metric | Rationale | Eval requirements |
|---|---|---|
| Recall@K (primary) | The gold paper must reach the generator or no verdict can be right. | Question text as query; gold = evidence doc IDs; report K=5 and K=20. |
| MRR | Shows how high the first gold paper ranks, which matters for small context windows. | Same inputs; reciprocal rank of the first gold doc, averaged over claims. |
| NDCG@K, binary (secondary) | Rewards good ordering for multi-evidence claims, but adds little over MRR with binary labels. | Same inputs; binary relevance from evidence doc IDs. |
| Retrieval latency | A practical cost check when comparing hybrid or reranked variants. | Wall-clock time per query, reported as median and p95. |

Diagnostic only: Precision@K is capped by the median of one gold doc per claim and penalizes unlabeled but relevant papers, so it is never a headline number.

## L2: Generator with gold context

Data: golden set. The generator receives the question plus the gold evidence abstracts.

| Metric | Rationale | Eval requirements |
|---|---|---|
| Verdict accuracy | Simple headline for correctness on a balanced golden set. | Parsed verdict vs `expected_verdict`; requires a valid format. |
| Verdict macro-F1 | Stops weakness on one class from hiding behind strength on another. | Per-class F1 averaged over SUPPORT, CONTRADICT, NEI; report per-class counts. |
| Confusion matrix | Shows error patterns, especially SUPPORT and CONTRADICT flips. | 3x3 matrix of expected vs predicted verdict. |
| False and missed abstention rate | Measures whether the model says "not enough evidence" only when appropriate. | Compare NEI predictions to expected NEI; requires verified unanswerable examples. |
| Citation precision | Shows whether the model cites noise instead of evidence. | Cited doc IDs vs gold doc IDs. |
| Citation recall | Shows whether the cited evidence is complete. | Gold doc IDs covered by cited doc IDs. |
| Citation validity | Catches fabricated citations, critical for a verification system. | Cited doc was in the provided context and the cited sentence exists in it. |
| Faithfulness (`deepeval`) | Catches claims in the explanation that the context does not support, which verdict F1 cannot see. | Judge model `DeepSeek-V4-Pro-0813`; context is the gold abstracts; run with `--limit` in dev. |
| Answer relevancy (`deepeval`, secondary) | Confirms the explanation addresses the question asked. | Same judge and `--limit` rules; L2 only. |

## L3: End to end

Data: golden set. The generator receives retrieved context instead of gold context.

| Metric | Rationale | Eval requirements |
|---|---|---|
| Verdict accuracy and macro-F1 | The number a real user experiences; the gap to L2 is the retrieval cost. | Same definitions as L2, computed on pipeline output. |
| Confusion matrix | Shows whether retrieval noise shifts the error pattern. | Same as L2. |
| False and missed abstention rate | Tests abstention under missing or noisy evidence. | Same as L2. |
| Citation precision, recall, validity | Tests citing ability under distractor documents. | Same as L2, with validity checked against the retrieved context. |
| Faithfulness (`deepeval`) | Catches answers that go beyond the retrieved context, including reliance on distractor papers. | Judge model `DeepSeek-V4-Pro-0813`; context is the retrieved docs passed to the generator; `--limit` in dev. |
| Answer relevancy (`deepeval`) | Confirms the explanation addresses the question under noisy retrieval. | Same judge and `--limit` rules; question and generated answer. |
| Contextual relevancy (`deepeval`, spot-check only) | Measures how much of the retrieved context is relevant to the question, a judged view of retrieval noise. | Not run on every dev example. Run once on the frozen baseline on 8 golden dev examples (2 per query type), listed in `configs/samples/dev_cr_sample.txt` (task 14). Same judge; question and retrieved context. Diagnostic only, not a statistic. |
| Failure breakdown by cause | Identifies which component to improve in the variant phase. | Rule-based classifier comparing retrieved docs to gold docs; causes: `retrieval_miss`, `ranking_loss`, `generation_error`, `unsupported_answer`, `false_abstention`, `missed_abstention`, `citation_error`, `format_error`. |
| Latency and cost per query | Needed to judge whether a gain justifies a more expensive variant. | Token counts and wall-clock time per query from the run's `latency.json`. |

## Excluded

- Toxicity: irrelevant for scientific abstracts.
- GEval against a reference answer: verdict and citations are already checkable deterministically. `GEval` is reserved for judged criteria that no native `deepeval` metric covers (see Tiers).
- Redundant retrieval metrics beyond those listed: with about one gold doc per claim they move together.
- Contextual relevancy on every dev example: it makes the most judge calls per example (about one per retrieved document). It is replaced by the test-sample spot-check in the L3 table.
## Golden-set requirements

- Evaluated on the dev partition for L1, L2, and L3 benchmarks. The test split is unused until final testing.
- Balanced across SUPPORT, CONTRADICT, and NEI. State in the report that this differs from the natural class ratio.
- Questions and reference answers are LLM-drafted, then human-validated, and inherit verdict and evidence from `source_claim_id`.
- Question phrasing must not leak the verdict; check this during validation.
- Unanswerable (NEI) examples must pass a corpus search showing no relevant paper exists, because empty evidence alone does not prove this.
- Spot-check multi-document claims to confirm one expected verdict fits all gold docs.
- Dev and test examples never share a `source_claim_id`.
- Report per-class counts beside every percentage; with about 25 examples per class, one example moves a class score by about 4 points.
- Counts come from the golden file's own `stats` output.
- Built from dev claims only. Train stays free for L1 tuning and L1 metrics. The SciFact test split is unused. The golden file is split into `dev` and `test` partitions by `source_claim_id`; the `test` partition is held out as described in the use case section.