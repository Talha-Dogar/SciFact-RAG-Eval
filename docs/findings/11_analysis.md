# Cross-variant analysis

## Summary table

Evaluation on the golden `dev` split (`29` examples: `SUPPORT`: 12, `CONTRADICT`: 12, `NOT_ENOUGH_INFO`: 5; `5` unanswerable excluded from retrieval metrics).

| Run | Slot changed | L3 macro-F1 | Macro-F1 delta | 95% CI (paired bootstrap) | Guardrail status | Decision | Retrieval p50 (ms) | Generation p50 (ms) | Cost / tokens vs baseline |
|---|---|---|---|---|---|---|---|---|---|
| `baseline-v1` (`runs/20261201-154353_l3_baseline_17c3601b`) | — (frozen baseline) | `0.8009` | — | — | — | **Baseline** (approved) | `28.4` | `7707.5` | `total_cost_usd: null` (`pricing: missing`); `79,671` tokens (`59,398` prompt / `20,273` completion) |
| `V3` (`runs/20261201-233119_l3_V3_10d87aa6`) | `embedder`: `BAAI/bge-small-en-v1.5` → `SmartComponents/bge-micro-v2` (configured `BAAI/bge-micro-v2`) | `0.7631` | `-0.0378` | `[-0.1275, +0.0000]` | Abstention acc: **pass** (`-0.0345`); Citation validity: **breach** (`-0.0690`); E2E p50: not reported in `metrics.json` / `compare` | **Rejected** (`ADOPT: no`) | `40.4` (vs `28.4`) | `5780.6` (vs `7707.5`) | `total_cost_usd: null` (`pricing: missing`); `73,072` tokens (`54,880` prompt / `18,192` completion) vs `79,671` |
| `V5` (`runs/20261202-120227_l3_V5_cf94156e`) | `prompt`: `rag_grounded_v1` → `rag_grounded_v2` | `0.8009` | `+0.0000` | `[+0.0000, +0.0000]` | Abstention acc: **pass** (`+0.0000`); Citation validity: **pass** (`-0.0345`); E2E p50: not reported in `metrics.json` / `compare` | **Inconclusive** (`ADOPT: no`) | `38.5` (vs `28.4`) | `7476.0` (vs `7707.5`) | `total_cost_usd: null` (`pricing: missing`); `89,997` tokens (`60,964` prompt / `29,033` completion) vs `79,671` |

*Note:* Planned variants V1 (retrieval method), V2 (reranker), and V4 (top-K to generator) from `docs/decisions/04_variants.md` were **not run** per decision D11. In `latency.json` / `report.md`, retrieval and generation p50 latencies are reported separately (no combined end-to-end p50 is reported), and `total_cost_usd` is `null` (`pricing: missing`) in all runs.

### Secondary metrics (reported, not decisive)

| Metric | Baseline (`l3_baseline`) | V3 (`l3_V3`) | V5 (`l3_V5`) |
|---|---|---|---|
| `faithfulness` | `1.0000` | `0.9310` (`-0.0690`) | `1.0000` (`+0.0000`) |
| `answer_relevancy` | `1.0000` | `0.9655` | `1.0000` |
| `citation_precision` | `0.8563` | `0.7701` (`-0.0862`) | `0.8046` (`-0.0517`) |
| `citation_recall` | `0.9310` | `0.8276` (`-0.1034`) | `0.8621` (`-0.0690`) |
| `citation_validity` | `0.9655` | `0.8966` (`-0.0690`) | `0.9310` (`-0.0345`) |
| `abstention_accuracy` | `0.9310` | `0.8966` (`-0.0345`) | `0.9310` (`+0.0000`) |
| `recall_at_5` | `1.0000` | `0.8750` (`-0.1250`) | `1.0000` |
| `mrr` | `0.9097` | `0.8102` (`-0.0995`) | `0.9097` |

## Where the baseline loses

Observations only (`docs/findings/baseline.md`, L1/L2/L3 `metrics.json`, `failures.jsonl`, `scores.jsonl`):

- **L3 failure breakdown (`29` examples):** `none`: `23`; `generation_error`: `4` (`g064`, `g066`, `g067`, `g075`); `false_abstention`: `2` (`g001`, `g012`); all other causes (`retrieval_miss`, `ranking_loss`, `unsupported_answer`, `missed_abstention`, `citation_error`, `format_error`): `0`.
- **Dominant cause:** `generation_error` is the dominant cause, covering `4` of the `6` failing examples. All `4` are `CONTRADICT` claims predicted as `SUPPORT` (`CONTRADICT` confusion row: `4` `SUPPORT`, `8` `CONTRADICT`, `0` `NOT_ENOUGH_INFO`). The remaining `2` failing examples (`g001`, `g012`) are `SUPPORT` claims predicted as `NOT_ENOUGH_INFO` (`false_abstention`).
- **L1 retrieval (`29` scored, `5` unanswerable excluded):** `recall_at_5 = 1.0000`, `recall_at_20 = 1.0000`, `mrr = 0.9097`, `ndcg_at_5 = 0.9330`, `ndcg_at_20 = 0.9330` (identical in L1 and L3 baseline). No answerable claim had zero recall at `K = 5`.
- **L2 vs L3 gap:** L2 (gold context) achieved `verdict_macro_f1 = 0.7584` (`verdict_accuracy = 0.7586`, `22/29`), whereas L3 (retrieved context) achieved `verdict_macro_f1 = 0.8009` (`verdict_accuracy = 0.7931`, `23/29`)—`0.0425` higher in L3 than in L2. In L2 `scores.jsonl`, the same `4` `CONTRADICT` examples (`g064`, `g066`, `g067`, `g075`) and `2` `SUPPORT` examples (`g001`, `g012`) failed, plus `1` additional `CONTRADICT` example (`g019`) that had `false_abstention = 1.0` in L2 but `verdict_correct = 1.0` in L3.
- **Abstention and citations (L3 vs L2):** L3 `abstention_accuracy = 0.9310` (`27/29`), `missed_abstention_rate = 0.0000` (`0/5`), `false_abstention_rate = 0.0833` (`2/24`, `g001` and `g012`), vs L2 `0.8966`, `0.0000`, and `0.1250` (`3/24`). L3 `citation_validity = 0.9655` (`28/29`; `g001` scored `0.0`), `citation_precision = 0.8563` (lower than L2's `0.9310`, with `g001` and `g019` at `0.0`, `g053` at `0.3333`, and `g022`, `g031`, `g040` at `0.5` in `scores.jsonl`), and `citation_recall = 0.9310` (same as L2's `0.9310`). L3 `faithfulness` and `answer_relevancy` are both `1.0000`, with `unparsed_count = 0`.

## Hypotheses vs results

| Variant | Hypothesis (`04_variants.md`) | Expected failure-cause shift (`04_variants.md`) | Observed failure-cause shift (`failures.jsonl`) | Match |
|---|---|---|---|---|
| **V3** (`embedder`) | A smaller, faster embedding model lowers retrieval quality and may degrade end-to-end metrics | More `retrieval_miss` | `retrieval_miss`: `0 → 0` (`+0`); `false_abstention`: `2 → 3` (`+1`, adding `g028` alongside `g001`, `g012`); `generation_error`: `4 → 4` (`+0`, same `g064`, `g066`, `g067`, `g075`); `none`: `23 → 22` (`-1`). Note: `recall_at_5` dropped `1.0000 → 0.8750` (`g012`, `g019`, `g028` had `recall_at_5 = 0.0` in `scores.jsonl`). | **Not matched** (`retrieval_miss` count stayed `0`; shift appeared as `+1` `false_abstention`) |
| **V5** (`prompt`) | Clearer rules cut abstention and citation errors | Fewer `missed_abstention` and `citation_error` | `missed_abstention`: `0 → 0` (`+0`); `citation_error`: `0 → 0` (`+0`); `false_abstention`: `2 → 2` (`+0`); `generation_error`: `4 → 4` (`+0`); `none`: `23 → 23` (`+0`). Per-example causes in `failures.jsonl` are identical to baseline. | **No change** (both target causes were already `0` in baseline) |

## Per-class effects

Class support in all L3 runs (`29` examples): `SUPPORT` (`12`), `CONTRADICT` (`12`), `NOT_ENOUGH_INFO` (`5`).

- **Baseline L3 (`metrics.json`):**
  - `SUPPORT` (`n=12`): `10/12` (`83.3%`) correct (`2` predicted `NOT_ENOUGH_INFO`), `verdict_f1 = 0.7692` (`14` predicted as `SUPPORT`: `10` `SUPPORT` + `4` `CONTRADICT`).
  - `CONTRADICT` (`n=12`): `8/12` (`66.7%`) correct (`4` predicted `SUPPORT`), `verdict_f1 = 0.8000` (`8` predicted as `CONTRADICT`).
  - `NOT_ENOUGH_INFO` (`n=5`): `5/5` (`100.0%`) correct, `verdict_f1 = 0.8333` (`7` predicted as `NOT_ENOUGH_INFO`: `5` `NOT_ENOUGH_INFO` + `2` `SUPPORT`).
- **V3 (`metrics.json`):**
  - `SUPPORT` (`n=12`) changed: `9/12` (`75.0%`) correct (`3` predicted `NOT_ENOUGH_INFO`: `g001`, `g012`, `g028`), `verdict_f1 = 0.7200` (`-0.0492`; `13` predicted as `SUPPORT`).
  - `CONTRADICT` (`n=12`) unchanged: `8/12` (`66.7%`) correct (`4` predicted `SUPPORT`), `verdict_f1 = 0.8000` (`+0.0000`).
  - `NOT_ENOUGH_INFO` (`n=5`) precision changed: recall unchanged at `5/5` (`100.0%`), but false abstentions on `SUPPORT` rose from `2` to `3` (`8` predicted as `NOT_ENOUGH_INFO`), lowering `verdict_f1` to `0.7692` (`-0.0641`).
- **V5 (`metrics.json`):**
  - All three classes are unchanged from baseline: `SUPPORT` `10/12` (`83.3%`, F1 `0.7692`), `CONTRADICT` `8/12` (`66.7%`, F1 `0.8000`), `NOT_ENOUGH_INFO` `5/5` (`100.0%`, F1 `0.8333`).

## Contextual relevancy spot-check

**Observations** (`docs/findings/14_cr_spotcheck.md`, `runs/20261201-215123_l3_baseline_cr_spotcheck_576fd39d/scores.jsonl`, `runs/20261201-154353_l3_baseline_17c3601b/failures.jsonl`):

| `query_id` | `query_type` | `contextual_relevancy` | L3 baseline `cause` / `verdict_correct` |
|---|---|---|---|
| `g012` | `direct_factual` | `0.0222` | `false_abstention` / `0.0` |
| `g008` | `direct_factual` | `0.2667` | `none` / `1.0` |
| `g028` | `conversational` | `0.0339` | `none` / `1.0` |
| `g031` | `conversational` | `0.4286` | `none` / `1.0` (`citation_precision = 0.5`) |
| `g056` | `evidence_explanation` | `0.1091` | `none` / `1.0` |
| `g053` | `evidence_explanation` | `0.4615` | `none` / `1.0` (`citation_precision = 0.3333`) |
| `g076` | `unanswerable` | `0.1296` | `none` / `1.0` |
| `g077` | `unanswerable` | `0.0182` | `none` / `1.0` |

Group means (`14_cr_spotcheck.md`): `direct_factual` (`n=2`): `0.1444`; `conversational` (`n=2`): `0.2312`; `evidence_explanation` (`n=2`): `0.2853`; `unanswerable` (`n=2`): `0.0739`; **Overall (`n=8`)**: `0.1837`. Note that retrieved `doc_id` lists in the spot-check run did not identically match the L3 baseline run (`14_cr_spotcheck.md`), and none of the `4` baseline `generation_error` examples (`g064`, `g066`, `g067`, `g075`) were in the 8-example sample. All 8 examples scored below `0.50` on `contextual_relevancy`, while `7` of `8` had `cause: none` in baseline (only `g012` failed, with `false_abstention` and `contextual_relevancy = 0.0222`).

**Interpretation (not tested):** Passing top-5 retrieved abstracts (`K = 5`) when claims typically have one gold document (`03_metrics.md`, `04_variants.md`) introduces substantial non-relevant context (`0.1837` mean `contextual_relevancy`), even when `recall_at_5 = 1.0000`. In the baseline, this retrieval noise did not reduce verdict macro-F1 relative to L2 (`0.8009` vs `0.7584`), but coincided with lower `citation_precision` (`0.8563` in L3 vs `0.9310` in L2, with distractors cited on `g022`, `g031`, `g040`, `g053`) and `g012`'s `false_abstention` (`0.0222` `contextual_relevancy`). *Evidence:* `14_cr_spotcheck.md`, `baseline.md`, `scores.jsonl` for L2 and L3 baseline.

## Interpretation (not tested)

**Interpretation (not tested) — Why V3 hurt performance and breached `citation_validity`:** Switching to the smaller `SmartComponents/bge-micro-v2` embedder reduced `recall_at_5` from `1.0000` to `0.8750`, moving the gold document out of the top-5 window for `g012` (rank 9), `g019` (rank 6), and `g028` (rank 6) in V3 `scores.jsonl`. Because `g028`'s gold abstract was absent from top-5 context, the generator abstained (`false_abstention`), dropping `SUPPORT` recall (`9/12` vs `10/12`), `faithfulness` (`0.9310` vs `1.0000`), and `citation_validity` (`0.8966` vs `0.9655`, breaching the 5-point guardrail). The rule-based classifier assigned `g028` to `false_abstention` rather than `retrieval_miss`, which explains why `retrieval_miss` stayed `0` while `false_abstention` rose by `+1`. *Evidence:* `10_V3.md`, `runs/20261201-233119_l3_V3_10d87aa6/metrics.json`, `failures.jsonl`, `scores.jsonl`.

**Interpretation (not tested) — Why V5 showed no verdict shift:** `rag_grounded_v2` added stricter abstention and citation rules targeting `missed_abstention` and `citation_error` (`04_variants.md`), but both failure counts were already `0` in the baseline (`failures.jsonl`), leaving no failures of those types to eliminate. Meanwhile, the exact same `4` `generation_error` cases (`g064`, `g066`, `g067`, `g075`) and `2` `false_abstention` cases (`g001`, `g012`) failed in baseline L2 (gold context), baseline L3, and V5, indicating those errors stem from verdict reasoning on the evidence rather than missing prompt rules for abstention or citation formatting. On `g012`, stricter citation rules coincided with `citation_validity`, `citation_precision`, and `citation_recall` dropping from `1.0` to `0.0` (`10_V5.md`, V5 `scores.jsonl`). *Evidence:* `10_V5.md`, `04_variants.md`, `runs/20261202-120227_l3_V5_cf94156e/failures.jsonl`, `scores.jsonl`, `runs/20261201-102718_l2_baseline_15952083/scores.jsonl`.

**Interpretation (not tested) — Largest remaining opportunity:** `generation_error` on `CONTRADICT` claims (`4/6` baseline L3 failures: `g064`, `g066`, `g067`, `g075`, all predicted `SUPPORT` across L2, L3 baseline, V3, and V5) is the largest remaining bottleneck for verdict macro-F1. Because all `6` L3 baseline verdict errors (`4` `generation_error`, `2` `false_abstention`) also fail in L2 with gold context (`l2_baseline/scores.jsonl`), retrieval tweaks alone have limited headroom on verdict macro-F1 on this dev set, whereas generator reasoning on `CONTRADICT` vs `SUPPORT` is the primary lever. Reducing distractor context remains a secondary opportunity for `citation_precision` (`0.8563` L3 vs `0.9310` L2) and `contextual_relevancy` (`0.1837` spot-check mean). *Evidence:* `baseline.md`, `14_cr_spotcheck.md`, `runs/20261201-102718_l2_baseline_15952083/scores.jsonl`, `runs/20261201-154353_l3_baseline_17c3601b/failures.jsonl`.

## Caveats

- **Small dev set:** `29` golden dev examples (`SUPPORT`: 12, `CONTRADICT`: 12, `NOT_ENOUGH_INFO`: 5; `5` unanswerable excluded from retrieval metrics). With ~25 examples per class across full splits, one example moves a class score by about `4` points (`03_metrics.md`), and on this 29-example dev slice (`12` / `12` / `5`) single examples cause even larger swings, resulting in wide bootstrap CIs (`04_variants.md`, `10_V3.md`, `10_V5.md`).
- **Multiple comparisons:** Two variants (V3 and V5) were each compared once at 95% confidence against the same baseline, so some false positives or false negatives are expected.
- **V3 sensitivity test:** V3 used a weaker embedding model (`SmartComponents/bge-micro-v2`), so a negative result is the expected outcome of the sensitivity test, not a failure (`10_V3.md`).
- **Judge vs generator & single repeat:** The judge model (`DeepSeek-V4-Pro-0813`, `03_metrics.md`) differs from the generator, and all runs used `repeats: 1` (`seed: 42`), so run-to-run variance is not measured (`report.md`, `04_variants.md`).
- **Balanced golden set:** The golden dev set (`12` / `12` / `5`) is balanced across verdict classes and differs from the natural SciFact class ratio (`03_metrics.md`).
- **Spot-check & telemetry gaps:** Task 14 (`14_cr_spotcheck.md`) is a non-binding 8-example sample whose retrieved `doc_id` lists did not identically match the L3 baseline run. `total_cost_usd` is `null` (`pricing: missing`) across all runs, and combined end-to-end p50 latency was not reported in `metrics.json` / `compare` output (`10_V3.md`, `10_V5.md`).

## Options for the user

**No variant was adopted** (V3 was **Rejected** in `10_V3.md`; V5 was **Inconclusive** in `10_V5.md`). Consequently, a `V-combo` confirmation run combining adopted variants (`04_variants.md`) is not applicable because there are no adopted variants to combine. The remaining options supported by the findings are:

1. **Stop experimentation here and proceed with `baseline-v1` to the final report (task 12):** Neither tested variant improved over `baseline-v1`, which achieved `recall_at_5 = 1.0000`, L3 `verdict_macro_f1 = 0.8009`, `citation_validity = 0.9655`, and `faithfulness = 1.0000` on golden `dev` (`baseline.md`, `10_V3.md`, `10_V5.md`).
2. **Run a single final evaluation of `baseline-v1` on the held-out golden `test` partition:** Obtain an unbiased final measurement of the frozen `baseline-v1` pipeline on the held-out `test` partition (`03_metrics.md`, `04_variants.md`). This requires its own decision and task spec before execution.
3. **Authorize further variant runs before `test` (either unexecuted `04_variants.md` candidates V1/V2/V4 or a new `04_variants.md` decision targeting `generation_error`):** If addressing `citation_precision` / low `contextual_relevancy` (`0.8563` L3 vs `0.9310` L2; `0.1837` spot-check mean in `14_cr_spotcheck.md`) or the `4` `CONTRADICT` `generation_error` cases (`baseline.md`, `l2_baseline/scores.jsonl`) is desired before freezing for `test`, V1/V2/V4 or a new generator/prompt variant (requiring a decision update in `04_variants.md`) could be scoped as a separate task.
