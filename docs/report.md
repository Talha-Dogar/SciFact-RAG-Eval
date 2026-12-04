# SciFact RAG evaluation: final report

## 1. Purpose and scope

This project builds and evaluates a retrieval-augmented generation (RAG) pipeline over the SciFact scientific abstract corpus (`source: SPEC.md`). Given a scientific claim or question as input, the pipeline searches paper abstracts and returns a structured verdict (`SUPPORT`, `CONTRADICT`, or `NOT_ENOUGH_INFO`) with sentence-level citations to the supporting or refuting abstracts (`source: decisions/03_metrics.md`). The goal is to practice disciplined RAG evaluation: measure retrieval, generation, and end-to-end behaviour separately, change one component slot at a time, and explain why results moved (`source: SPEC.md`).

Evaluation is structured across three levels (`source: SPEC.md`, `decisions/03_metrics.md`):

- **L1 (Retriever):** runs only the retriever on the query to test whether gold evidence documents are retrieved and ranked high.
- **L2 (Generator):** runs only the generator on the query plus gold evidence abstracts to test verdict accuracy, citation behaviour, and abstention independent of retrieval.
- **L3 (End to end):** runs retriever plus generator on the query to measure real user-facing quality and attribute each failure to a stage or cause.

**Non-goals** (`source: SPEC.md`, `decisions/03_metrics.md`): full PDF processing (abstracts only), training custom embedding models or LLMs, medical advice or clinical deployment, production multi-user serving, real-time ingestion, a UI beyond the `rageval` CLI, and toxicity evaluation.

## 2. Dataset and golden set

The corpus is the BEIR SciFact dataset loaded via Hugging Face (because the BEIR UKP server was unreachable) (`source: SPEC.md`, `DECISIONS.md` D1). Corpus and raw claim counts (`source: findings/02_dataset.md`):

- **Corpus (`data/corpus.jsonl`):** `5,183` unique documents, `0` empty abstracts; sentences per abstract range from `3` (min) to `367` (max), with median `8`.
- **Raw SciFact claim splits:** `train` has `809` claims (`505` non-empty evidence, `304` empty; `616` `SUPPORT`, `341` `CONTRADICT`); `dev` has `300` claims (`188` non-empty evidence, `112` empty; `216` `SUPPORT`, `122` `CONTRADICT`); `test` has `300` claims with withheld labels (`0` non-empty evidence, `300` empty, unused). Integrity checks found `0` missing doc IDs, `0` out-of-range sentence indices, `0` cross-split claim IDs, and `0` claims mixing `SUPPORT` and `CONTRADICT` (`source: findings/02_dataset.md`).

Because SciFact `test` has no labels and L2/L3 require verified unanswerable queries and question-style variety, L2 and L3 use a custom golden dataset (`data/golden/golden.jsonl`) built from SciFact `dev` claims, leaving `train` free and SciFact `test` unused (`source: SPEC.md`, `decisions/03_metrics.md`):

- **Construction and validation:** questions and reference answers were LLM-drafted and human-validated (`source: DECISIONS.md` D5, `decisions/03_metrics.md`), with `expected_verdict` defined relative to the question as asked (`source: DECISIONS.md` D6) and phrased not to leak the verdict (`source: decisions/03_metrics.md`). Unanswerable (`NOT_ENOUGH_INFO`) claims were verified via corpus search showing no relevant paper exists (`source: decisions/03_metrics.md`, `STATUS.md` task 13 `data/golden/nei_check.jsonl`).
- **Design and partitions:** planned as `90` main evaluation examples (`25` `direct_factual`, `25` `conversational`, `25` `evidence_explanation`, `15` `unanswerable`) plus a `17`-example reserve pool, split ~1/3 `dev` (`31` planned) and ~2/3 `test` (`~60` planned), strictly disjoint by `source_claim_id` (`source: DECISIONS.md` D2, D3, D9).
- **Evaluated `dev` counts:** `29` accepted main-pool `dev` examples (`SUPPORT`: `12`, `CONTRADICT`: `12`, `NOT_ENOUGH_INFO`: `5`), with `5` unanswerable examples excluded from retrieval metrics (`source: findings/baseline.md`, `runs/20261201-154353_l3_baseline_17c3601b/metrics.json`). Full `golden stats` totals across `query_type` and the held-out `test` partition are **not measured** in the saved findings/run files, as the held-out `test` partition was not touched or inspected (`source: DECISIONS.md` D4, `findings/11_analysis.md`).
- **Class balance:** the golden `dev` set is balanced between `SUPPORT` (`12`) and `CONTRADICT` (`12`) plus `5` `NOT_ENOUGH_INFO`, which differs from the natural SciFact class ratio (`216` `SUPPORT` vs `122` `CONTRADICT` in raw `dev`) (`source: decisions/03_metrics.md`, `findings/02_dataset.md`).

## 3. Metrics

Metrics are organized into **Tier A** (deterministic, free) and **Tier B** (LLM-judged via `deepeval`, using `DeepSeek-V4-Pro-0813`, separate from generator `DeepSeek-V4.1-Flash-1017`) (`source: decisions/03_metrics.md`, `STACK.md`):

| Level | Metric | Tier | Meaning |
|---|---|---|---|
| L1, L3 | `recall_at_5`, `recall_at_20` (primary at L1) | A | Share of gold evidence documents retrieved in top-K |
| L1, L3 | `mrr` | A | Mean reciprocal rank of the first gold document |
| L1, L3 | `ndcg_at_5`, `ndcg_at_20` (secondary) | A | Binary relevance ranking quality within top-K |
| L1, L3 | Retrieval / generation latency (p50, p95) | A | Wall-clock ms per query (`latency.json`) |
| L2, L3 | `verdict_accuracy`, `verdict_macro_f1` (primary at L3) | A | Overall correctness and mean per-class F1 across the three verdicts |
| L2, L3 | Confusion matrix | A | 3x3 counts of expected vs predicted verdicts |
| L2, L3 | `false_abstention_rate`, `missed_abstention_rate`, `abstention_accuracy` | A | Over-abstention on answerable claims and missed abstention on `NOT_ENOUGH_INFO` |
| L2, L3 | `citation_precision`, `citation_recall`, `citation_validity` | A | Gold doc coverage, distractor avoidance, and sentence/doc existence in context |
| L2, L3 | `faithfulness`, `answer_relevancy` | B | Judge check that explanation aligns with context and answers the question |
| L3 | `contextual_relevancy` (spot-check only) | B | Judge check of retrieval noise; run once on 8 dev examples (task 14) |
| L3 | Failure breakdown by cause | A | Rule-based attribution (`retrieval_miss`, `ranking_loss`, `generation_error`, `unsupported_answer`, `false_abstention`, `missed_abstention`, `citation_error`, `format_error`) |
| L3 | Total tokens / cost (`latency.json`) | A | Prompt/completion token counts and USD cost per run |

**Excluded metrics** (`source: decisions/03_metrics.md`): toxicity (irrelevant to scientific abstracts), `GEval` against reference answers (verdict and citations are checked deterministically), `Precision@K` and extra retrieval metrics (capped by ~1 gold doc per claim), and every-example `contextual_relevancy` (replaced by the non-binding 8-example `dev` spot-check per `DECISIONS.md` D10 and `findings/14_cr_spotcheck.md`).

## 4. Baseline

The frozen baseline (`baseline-v1`, `configs/l3_baseline.yaml`) uses (`source: findings/baseline.md`, `configs/l3_baseline.yaml`): `chunker = whole_doc`, `embedder = bge_small` (`BAAI/bge-small-en-v1.5`, normalized), `retriever = dense` (`k: 20`, Chroma, `max` aggregation), `reranker = passthrough`, `context_formatter = id_tagged`, `prompt = rag_grounded_v1`, `generator = deepseek_chat` (`DeepSeek-V4.1-Flash-1017`, `temperature: 0.0`, `max_tokens: 1024`), `context_k = 5`, `repeats = 1`, `seed = 42`, and `judge = true` (`faithfulness`, `answer_relevancy`).

All baseline evaluations scored `29` golden `dev` examples (`SUPPORT`: `12`, `CONTRADICT`: `12`, `NOT_ENOUGH_INFO`: `5`), with `5` unanswerable examples excluded from retrieval metrics in L1 and L3 (`source: findings/baseline.md`, `runs/.../metrics.json`):

- **L1 (`runs/20261201-103845_l1_baseline_46d8b70d`):** `recall_at_5 = 1.0000`, `recall_at_20 = 1.0000`, `mrr = 0.9097`, `ndcg_at_5 = 0.9330`, `ndcg_at_20 = 0.9330` (`0` zero-recall examples) (`source: findings/baseline.md`).
- **L2 (`runs/20261201-102718_l2_baseline_15952083`):** `verdict_macro_f1 = 0.7584`, `verdict_accuracy = 0.7586` (`22/29`), per-class F1 `0.7692` (`SUPPORT` `10/12`), `0.7368` (`CONTRADICT` `7/12`), `0.7692` (`NOT_ENOUGH_INFO` `5/5`); `abstention_accuracy = 0.8966`, `missed_abstention_rate = 0.0000`, `false_abstention_rate = 0.1250` (`3/24`); `citation_validity = 0.9310`, `citation_precision = 0.9310`, `citation_recall = 0.9310`; `faithfulness = 1.0000`, `answer_relevancy = 0.9655`, `unparsed_count = 0` (`source: findings/baseline.md`).
- **L3 (`runs/20261201-154353_l3_baseline_17c3601b`, `Approval: approved`):** `recall_at_5 = 1.0000`, `recall_at_20 = 1.0000`, `mrr = 0.9097`, `ndcg_at_5 = 0.9330`; `verdict_macro_f1 = 0.8009`, `verdict_accuracy = 0.7931` (`23/29`), per-class F1 `0.7692` (`SUPPORT` `10/12`), `0.8000` (`CONTRADICT` `8/12`), `0.8333` (`NOT_ENOUGH_INFO` `5/5`); `abstention_accuracy = 0.9310`, `missed_abstention_rate = 0.0000`, `false_abstention_rate = 0.0833` (`2/24`); `citation_validity = 0.9655` (`28/29`), `citation_precision = 0.8563`, `citation_recall = 0.9310`; `faithfulness = 1.0000`, `answer_relevancy = 1.0000`, `unparsed_count = 0` (`source: findings/baseline.md`). Retrieval latency p50/p95 was `28.4 / 109.6 ms`, generation latency p50/p95 was `7707.5 / 22654.0 ms`, total tokens were `79,671` (`59,398` prompt / `20,273` completion), and `total_cost_usd` was **not measured** (`null`, `pricing: missing` in `latency.json`) (`source: findings/baseline.md`, `runs/20261201-154353_l3_baseline_17c3601b/latency.json`).
- **L3 failure breakdown & L2-to-L3 gap:** `none: 23`, `generation_error: 4` (`g064`, `g066`, `g067`, `g075` — all `CONTRADICT` claims predicted as `SUPPORT`), `false_abstention: 2` (`g001`, `g012` — `SUPPORT` claims predicted as `NOT_ENOUGH_INFO`), and `0` for all other causes (`source: findings/baseline.md`, `findings/11_analysis.md`). L3 `verdict_macro_f1` (`0.8009`) exceeded L2 (`0.7584`) by `+0.0425` (`1` more `CONTRADICT` claim correct in L3), while L3 `citation_precision` (`0.8563`) was lower than L2 (`0.9310`) (`source: findings/baseline.md`, `findings/11_analysis.md`).

## 5. Variants

Per `decisions/04_variants.md`, variants change one slot against `baseline-v1` on the same `29` `dev` queries (`10,000`-resample paired bootstrap 95% CI, three guardrails: abstention accuracy drop `<= 5` pts, citation validity drop `<= 5` pts, E2E p50 latency `<= 2x` baseline). Under `DECISIONS.md` D11, only V3 and V5 were run (`source: findings/10_V3.md`, `findings/10_V5.md`, `findings/11_analysis.md`):

| Variant | Single change | L3 macro-F1 (delta vs `0.8009`) | 95% CI | Guardrails | Decision |
|---|---|---|---|---|---|
| **V3** (`runs/20261201-233119_l3_V3_10d87aa6`) | `embedder`: `BAAI/bge-small-en-v1.5` → `SmartComponents/bge-micro-v2` (configured `BAAI/bge-micro-v2`) | `0.7631` (`-0.0378`) | `[-0.1275, +0.0000]` | Abstention acc: **pass** (`-0.0345`); Citation validity: **breach** (`-0.0690`); E2E p50: not reported in `metrics.json` / `compare` | **Rejected** (`ADOPT: no`) |
| **V5** (`runs/20261202-120227_l3_V5_cf94156e`) | `prompt`: `rag_grounded_v1` → `rag_grounded_v2` | `0.8009` (`+0.0000`) | `[+0.0000, +0.0000]` | Abstention acc: **pass** (`+0.0000`); Citation validity: **pass** (`-0.0345`); E2E p50: not reported in `metrics.json` / `compare` | **Inconclusive** (`ADOPT: no`) |

Neither variant improved over `baseline-v1`: **V3** lowered retrieval (`recall_at_5` `1.0000 → 0.8750`, `mrr` `0.9097 → 0.8102`), reduced `faithfulness` (`1.0000 → 0.9310`), breached the `citation_validity` guardrail (`0.9655 → 0.8966`, `-0.0690`), and was **Rejected**; **V5** yielded `+0.0000` verdict macro-F1 delta (`[+0.0000, +0.0000]`), identical failure-cause counts, and slight drops in secondary citation metrics (`citation_precision` `-0.0517`, `citation_recall` `-0.0690`, `citation_validity` `-0.0345`), and was **Inconclusive** (`source: findings/10_V3.md`, `findings/10_V5.md`, `findings/11_analysis.md`). Retrieval/generation p50 latencies were `40.4 / 5780.6 ms` (V3) and `38.5 / 7476.0 ms` (V5) vs `28.4 / 7707.5 ms` (baseline), and `total_cost_usd` was **not measured** (`null`, `pricing: missing`) (`source: findings/11_analysis.md`). Planned candidates **V1** (hybrid dense + BM25), **V2** (cross-encoder reranker), and **V4** (`context_k = 3`) in `decisions/04_variants.md` were **not run**, per `DECISIONS.md` D11 limiting task 10 to V3 (sensitivity test) and V5 (prompt rules) (`source: findings/11_analysis.md`, `DECISIONS.md`).

## 6. Analysis

Full cross-variant analysis lives in [11_analysis.md](file:///C:/Users/dell/Projects/SciFact_RAG_Eval/docs/findings/11_analysis.md); its main points are:

- **Where the baseline loses:** Retrieval at `K = 5` reached `recall_at_5 = 1.0000` (`0` `retrieval_miss`), and `generation_error` on `CONTRADICT` claims (`4/6` failures: `g064`, `g066`, `g067`, `g075`, all predicted `SUPPORT`) dominates the `6` baseline errors, followed by `false_abstention` (`2/6`: `g001`, `g012`) (`source: findings/11_analysis.md`).
- **Hypotheses vs results:** V3 did **not match** the expected `retrieval_miss` shift (`retrieval_miss` stayed `0 → 0`, while `false_abstention` shifted `2 → 3` on `g028` and `recall_at_5` fell `1.0000 → 0.8750`). V5 showed **no change** (`missed_abstention` and `citation_error` were already `0` in baseline, and all per-example causes matched baseline) (`source: findings/11_analysis.md`).
- **Contextual relevancy spot-check:** Across `8` `dev` examples (`2` per `query_type`), `contextual_relevancy` averaged `0.1837` (`direct_factual`: `0.1444`, `conversational`: `0.2312`, `evidence_explanation`: `0.2853`, `unanswerable`: `0.0739`; range `0.0182` to `0.4615`, all `< 0.50`), even though `7/8` had `cause: none` in baseline (`source: findings/14_cr_spotcheck.md`, `findings/11_analysis.md`).
- **Interpretations (`source: findings/11_analysis.md`):**
  - **Interpretation (not tested):** V3 pushed gold docs out of top-5 (`g012`, `g019`, `g028`), causing `g028` to abstain (`false_abstention`) and breaching `citation_validity`, while the rule-based classifier recorded the error as `false_abstention` rather than `retrieval_miss`.
  - **Interpretation (not tested):** V5 targeted error causes that were already `0` in baseline, whereas all `6` baseline verdict errors (`4` `CONTRADICT`, `2` `SUPPORT` false abstentions) also failed in L2 gold context, pointing to evidence-reasoning limits rather than prompt formatting rules.
  - **Interpretation (not tested):** `generation_error` on `CONTRADICT` claims (`4/6` baseline failures) is the largest remaining bottleneck for verdict macro-F1; reducing retrieval noise primarily addresses `citation_precision` (`0.8563` L3 vs `0.9310` L2) and `contextual_relevancy` (`0.1837` mean).

## 7. Limitations

- **Small `dev` set:** `29` examples (`12` `SUPPORT`, `12` `CONTRADICT`, `5` `NOT_ENOUGH_INFO`); at ~25 examples/class one example shifts a class score by ~4 points (`source: decisions/03_metrics.md`), and at `12` or `5` examples shifts are larger, producing wide bootstrap CIs (`source: findings/11_analysis.md`).
- **Multiple comparisons & sensitivity test:** Two variants were compared once at 95% confidence against the same baseline; V3 used a weaker embedder as a sensitivity check, so a negative result was expected (`source: findings/11_analysis.md`, `findings/10_V3.md`).
- **Single repeat (`repeats = 1`, `seed = 42`):** Run-to-run LLM variance is **not measured** (`source: findings/11_analysis.md`).
- **LLM-drafted golden set & single judge:** Golden questions/answers were LLM-drafted prior to human validation (`source: DECISIONS.md` D5, `decisions/03_metrics.md`); judged metrics used a single judge model (`DeepSeek-V4-Pro-0813`) distinct from the generator (`DeepSeek-V4.1-Flash-1017`) (`source: STACK.md`, `findings/11_analysis.md`).
- **Balanced classes:** Equal `SUPPORT`/`CONTRADICT` counts in golden `dev` differ from the natural SciFact class ratio (`source: decisions/03_metrics.md`).
- **Untested held-out partition:** The golden `test` partition was not used (`source: DECISIONS.md` D4, `findings/11_analysis.md`).
- **Spot-check & telemetry gaps:** Task 14 covered `8` examples whose retrieved `doc_id` lists did not identically match the L3 baseline run (`source: findings/14_cr_spotcheck.md`). `total_cost_usd` (`pricing: missing`), combined end-to-end p50 latency in `metrics.json`/`compare`, runtime `env.json`, and saved `golden stats` totals were **not measured** in the run/findings files (`source: findings/11_analysis.md`, `findings/10_V3.md`, `findings/10_V5.md`).

## 8. Conclusion and next steps

On `29` golden `dev` examples, the frozen `baseline-v1` pipeline achieved `recall_at_5 = 1.0000`, L3 `verdict_macro_f1 = 0.8009` (`verdict_accuracy = 0.7931`), `citation_validity = 0.9655`, and `faithfulness = 1.0000`, with `6` verdict errors (`4` `CONTRADICT` `generation_error`s and `2` `SUPPORT` `false_abstention`s) (`source: findings/baseline.md`). Neither evaluated variant improved on `baseline-v1`: **V3** was **Rejected** (`-0.0378` macro-F1, citation validity guardrail breached) (`source: findings/10_V3.md`), and **V5** was **Inconclusive** (`+0.0000` macro-F1, 95% CI `[+0.0000, +0.0000]`, no reliable difference) (`source: findings/10_V5.md`).

Because no variant was adopted, a `V-combo` confirmation run combining adopted variants (`source: decisions/04_variants.md`) is not applicable (`source: findings/11_analysis.md`). The options supported by the findings are (`source: findings/11_analysis.md`):

1. **Stop experimentation with `baseline-v1`** as the final evaluated configuration on `dev`.
2. **Run a single final evaluation of `baseline-v1` on the held-out golden `test` partition** (requires its own decision and task spec before running).
3. **Authorize further variant runs before `test`**—either unexecuted `decisions/04_variants.md` candidates (`V1`, `V2`, `V4`) or a new `decisions/04_variants.md` decision targeting `CONTRADICT` `generation_error`.

## 9. Reproducibility

- **Frozen baseline reference:** git tag `baseline-v1` (`source: SPEC.md`, `findings/baseline.md`).
- **Configs and run folders:**
  - L1 baseline: `configs/l1_baseline.yaml` → `runs/20261201-103845_l1_baseline_46d8b70d` (`source: findings/baseline.md`)
  - L2 baseline: `configs/l2_baseline.yaml` → `runs/20261201-102718_l2_baseline_15952083` (`source: findings/baseline.md`)
  - L3 baseline: `configs/l3_baseline.yaml` → `runs/20261201-154353_l3_baseline_17c3601b` (`source: findings/baseline.md`)
  - L3 CR spot-check: `configs/l3_baseline_cr_spotcheck.yaml` (sample `configs/samples/dev_cr_sample.txt`) → `runs/20261201-215123_l3_baseline_cr_spotcheck_576fd39d` (`source: findings/14_cr_spotcheck.md`)
  - L3 V3: `configs/l3_V3.yaml` → `runs/20261201-233119_l3_V3_10d87aa6` (`source: findings/10_V3.md`)
  - L3 V5: `configs/l3_V5.yaml` → `runs/20261202-120227_l3_V5_cf94156e` (`source: findings/10_V5.md`)
- **Versions, models, and dataset hash:** Runtime `env.json` (resolved package versions, commit SHA, dataset SHA256 hash) was **not measured** (absent from run folders). Declared dependencies (`source: pyproject.toml`): Python `>=3.12`, `rageval` `0.1.0`, `deepeval==4.3.6`, `langchain-core==1.8.5`, `langchain-openai==1.8.5`, `langsmith==0.16.2`, `chromadb>=1.5.9`, `langchain-chroma>=1.2.0`, `langchain-huggingface>=1.3.0`, `sentence-transformers>=6.3.0`, `rank-bm25>=0.2.2`, `pydantic==2.14.4`, `pydantic-settings==2.16.3`, `pyyaml==6.0.4`, `typer==0.29.3`. Models (`source: STACK.md`, `configs/`): generator `DeepSeek-V4.1-Flash-1017`, judge `DeepSeek-V4-Pro-0813`, baseline embedder `BAAI/bge-small-en-v1.5`, V3 embedder `SmartComponents/bge-micro-v2`.
- **Commands (`source: tasks/07`, `08`, `09`, `10`, `14`):**
  ```powershell
  uv run rageval run --config configs/l1_baseline.yaml
  uv run rageval run --config configs/l2_baseline.yaml
  uv run rageval run --config configs/l3_baseline.yaml
  uv run rageval run --config configs/l3_baseline_cr_spotcheck.yaml
  uv run rageval run --config configs/l3_V3.yaml
  uv run rageval compare runs/20261201-154353_l3_baseline_17c3601b runs/20261201-233119_l3_V3_10d87aa6
  uv run rageval run --config configs/l3_V5.yaml
  uv run rageval compare runs/20261201-154353_l3_baseline_17c3601b runs/20261202-120227_l3_V5_cf94156e
  ```
