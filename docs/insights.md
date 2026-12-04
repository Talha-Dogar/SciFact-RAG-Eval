# Experimentation Insights: SciFact RAG Evaluation

This document distills the key technical, metric, and experimental lessons from evaluating a three-level scientific claim verification RAG pipeline over the BEIR SciFact corpus (`5,183` abstracts) and a balanced `29`-example golden `dev` set (`SUPPORT`: 12, `CONTRADICT`: 12, `NOT_ENOUGH_INFO`: 5). Every metric and example ID below comes directly from the saved run artifacts (`runs/`), `docs/findings/`, `docs/decisions/`, and `src/rageval/metrics/`.

---

## 1. Answering the Core Metric Paradoxes

### Q1. Why does `contextual_relevancy` stay low (`0.1837` mean) even when `recall_at_5` is `1.0000`?

**Observed facts:**
- In `baseline-v1`, retrieval hit `recall_at_5 = 1.0000` (`mrr = 0.9097`), meaning the gold evidence document reached the top-5 context on **24/24** answerable dev claims (`docs/findings/baseline.md`).
- Yet in the Task 14 spot-check across `8` representative dev examples (`2` per `query_type`), `deepeval` `ContextualRelevancyMetric` averaged **`0.1837`** overall—and every single example scored below `0.50` (`0.0182` to `0.4615`; `docs/findings/14_cr_spotcheck.md`).

**Why both are true at the same time:**
1. **Recall and contextual relevancy measure opposite ends of the signal-to-noise ratio.** `Recall@5` asks *"did the needle enter the haystack?"* (`1.0` if at least one gold doc is in top-5). `ContextualRelevancyMetric` (`src/rageval/metrics/judged.py`) inspects the full text of *every* retrieved document in `retrieval_context` and measures the fraction of statements/sentences across the entire retrieved context that are relevant to answering the question.
2. **Whole-abstract retrieval with ~1 gold document per claim guarantees a noisy denominator.** In SciFact `dev`, the median number of gold documents per claim is **`1.0`** (`docs/findings/02_dataset.md`), while the pipeline uses `whole_doc` chunking and passes multiple whole abstracts (`context_k = 5` in `configs/l3_baseline.yaml`; `context_k = 3` in `configs/l3_baseline_cr_spotcheck.yaml`). Even when the 1 gold abstract is at rank 1, the remaining retrieved abstracts are topically adjacent distractors, and even within the gold abstract only 1–3 sentences directly answer the claim (out of a median of `8` sentences per abstract, up to `367`).
3. **Unanswerable queries drive contextual relevancy near zero.** For `NOT_ENOUGH_INFO` claims (`g076`: `0.1296`, `g077`: `0.0182`; group mean `0.0739`), *no* paper in the 5,183-abstract corpus answers the question, so 100% of retrieved abstracts are irrelevant background noise—even when the pipeline correctly abstains (`verdict_correct = 1.0`).

> **Takeaway:** A `1.00` `Recall@5` with `0.18` `ContextualRelevancy` is normal for whole-document top-K retrieval with single-document evidence. High recall tells you the retriever isn't dropping evidence; low contextual relevancy tells you how much distractor context the LLM must filter out (and why reranking or tighter `context_k` targets noise rather than recall).

---

### Q2. Why wasn't `Precision@K` added as a retrieval metric?

**Observed facts:**
- `docs/decisions/03_metrics.md` explicitly excludes `Precision@K` as a headline metric: *"Diagnostic only: Precision@K is capped by the median of one gold doc per claim and penalizes unlabeled but relevant papers, so it is never a headline number."*

**Two structural reasons `Precision@K` misleads on SciFact:**
1. **Artificial mathematical ceiling:** Because the median claim has **`1`** gold document (`docs/findings/02_dataset.md`), a **perfect** retriever that puts the gold document at rank 1 inside `K = 5` can never score above `1/5 = 0.20` on `Precision@5` (or `1/20 = 0.05` on `Precision@20`).
2. **Incomplete corpus labels (false negatives in qrels):** SciFact only labels the specific evidence paper(s) tied to the original claim (`GoldEvidence.document_id`), not every paper in the 5,183-abstract corpus that supports or refutes the question. In `runs/20261201-154353_l3_baseline_17c3601b/generations.jsonl`, queries like `g019`, `g022`, `g031`, `g040`, and `g053` retrieved *other* genuinely relevant clinical trials or mechanistic studies from the corpus. `Precision@K` would punish the retriever for surfacing real scientific evidence simply because it wasn't in the sparse qrels set.

> **Takeaway:** In single-evidence, sparsely labeled corpora, `Recall@K`, `MRR`, and `NDCG@K` measure whether gold evidence reaches the top of the context window without punishing valid extra evidence. Context noise is better tracked downstream via `citation_precision` and `contextual_relevancy`.

---

### Q3. Why is `citation_precision` (`0.8563`) below `0.90` in L3 baseline while all other L3 metrics exceed `0.90`?

**Observed facts (`runs/20261201-154353_l3_baseline_17c3601b/metrics.json`, `scores.jsonl`, `generations.jsonl`):**
- In L3 baseline: `recall_at_5 = 1.0000`, `mrr = 0.9097`, `abstention_accuracy = 0.9310`, `citation_validity = 0.9655`, `citation_recall = 0.9310`, `faithfulness = 1.0000`, `answer_relevancy = 1.0000`—yet **`citation_precision = 0.8563`** (compared to **`0.9310`** in L2 gold-context baseline, a `-0.0747` drop).
- Per-example inspection of `scores.jsonl` (`29` examples) shows that **6 examples** account for the entire gap from `1.0000` (`(23*1.0 + 0.0 + 0.0 + 0.5 + 0.5 + 0.5 + 0.3333) / 29 = 0.8563`):

| `query_id` | `citation_precision` | `citation_recall` | `citation_validity` | `faithfulness` | What actually happened (`generations.jsonl`) |
|---|---|---|---|---|---|
| `g053` | `0.3333` | `1.0` | `1.0` | `1.0` | Cited **3** folic-acid/homocysteine trials (`11705328`, `5152028`, `21636085`); all 3 directly answered the dose-response question, but only 1 was in `gold_doc_ids`. |
| `g022` | `0.5000` | `1.0` | `1.0` | `1.0` | Cited **2** bariatric-surgery depression studies (`18872233`, `43220289`); both valid and faithful, only 1 in `gold_doc_ids`. |
| `g031` | `0.5000` | `1.0` | `1.0` | `1.0` | Cited **2** YAP/TAZ–TEAD abstracts (`52873726`, `12737132`); both valid and faithful, only 1 in `gold_doc_ids`. |
| `g040` | `0.5000` | `1.0` | `1.0` | `1.0` | Cited **2** CNS microglia abstracts (`15493354`, `17438862`); both valid and faithful, only 1 in `gold_doc_ids`. |
| `g019` | `0.0000` | `0.0` | `1.0` | `1.0` | Retrieved and cited **2** cohorts (`12770738`, `24918110`) showing inverse association between fitness and mortality (`verdict_correct = 1.0`), instead of the 1 labeled `gold_doc_id` (`13230773`). |
| `g001` | `0.0000` | `0.0` | `0.0` | `1.0` | `false_abstention` (`NOT_ENOUGH_INFO`) with `citations: []` while `gold_doc_ids` was non-empty. |

**Why this happened (`src/rageval/metrics/deterministic.py`):**
- `citation_precision` is computed deterministically as `|cited_doc_ids ∩ gold_doc_ids| / |cited_doc_ids|`.
- In **L2** (`0.9310`), the prompt only sees `gold_doc_ids`, so the generator physically *cannot* cite a non-gold paper (`g001` and `g012` were the only 0s due to abstaining with empty citations).
- In **L3**, the retriever surfaces other genuinely relevant abstracts in top-5 (`context_k = 5`). Because the generator is faithful (`faithfulness = 1.0000`) and follows instructions (`citation_validity = 0.9655`), it cites all retrieved documents that directly support its answer—even though SciFact's sparse `gold_doc_ids` only list 1 paper.

> **Takeaway:** `citation_precision` dropping from `0.9310` (L2) to `0.8563` (L3) is **not** a hallucination or fabrication problem (`citation_validity = 0.9655`, `faithfulness = 1.0000`). Five of the six penalized cases (`g019`, `g022`, `g031`, `g040`, `g053`) were accurate, validly cited, multi-study syntheses penalized by single-study ground-truth labels.

---

## 2. Deeper Experimental Insights from the Pipeline

### 1. High Faithfulness (`1.00`) and Relevancy (`1.00`) Can Hide a `20.7%` Verdict Error Rate
- **Observation:** In L3 baseline, `faithfulness = 1.0000`, `answer_relevancy = 1.0000`, and `citation_validity = 0.9655`, yet `verdict_accuracy` was **`0.7931`** (`23/29`) and `CONTRADICT` recall was only **`8/12`** (`66.7%`).
- **Look at the 4 `generation_error` failures (`g064`, `g066`, `g067`, `g075`):** On every one of those four examples (`l3_baseline/scores.jsonl`), the model scored **`1.0` on `faithfulness`, `answer_relevancy`, `citation_validity`, `citation_precision`, and `citation_recall`**! In `g066` (zebrafish TNF and granuloma formation), the model literally wrote *"TNF is not required for tuberculous granuloma formation"*—quoting the exact refuting sentence—yet output `"verdict": "SUPPORT"` instead of `"CONTRADICT"`.
- **Insight:** Generic RAG judge metrics (`faithfulness`, `answer_relevancy`) verify *grounding* and *topic alignment*, not *logical polarity* (`SUPPORT` vs `CONTRADICT`). Without deterministic verdict checks against a balanced `SUPPORT`/`CONTRADICT` benchmark, an automated judge dashboard would report `1.00 / 1.00` and miss every contradiction inversion.

### 2. The "L3 > L2 Paradox": Retrieved Context Beat Gold Context (`0.8009` vs `0.7584` Macro-F1)
- **Observation:** Normally L2 (oracle gold context) is treated as the upper bound for L3 (retrieved context). Here, L3 baseline outperformed L2 baseline by **`+0.0425` macro-F1** (`0.8009` vs `0.7584`, `23/29` vs `22/29`).
- **Why (`l2_baseline/generations.jsonl` vs `l3_baseline/generations.jsonl`):** On `g019` (*Does high cardiopulmonary fitness increase mortality?*), the single labeled gold abstract (`13230773`) only mentioned that *low* fitness is a risk factor, so the strict L2 generator abstained (`NOT_ENOUGH_INFO`, `false_abstention`). In L3, dense retrieval surfaced two *other* corpus abstracts (`12770738` and `24918110`) explicitly showing an inverse association between exercise capacity and mortality—turning a false abstention into a correct `CONTRADICT` verdict.
- **Insight:** When ground-truth evidence sets are single-document and indirect, end-to-end retrieval across a corpus can surface stronger, more direct corroborating evidence than the single annotated gold document.

### 3. Why Prompt Tuning (`V5`) Had `+0.0000` Impact—and Hurt Latency/Tokens
- **Observation:** `V5` (`rag_grounded_v2`) tightened rules against defaulting to `SUPPORT` on `CONTRADICT` claims, discouraged false abstentions, and forbade citing tangential papers. Result: **`+0.0000` macro-F1 delta** (`95% CI: [+0.0000, +0.0000]`, **Inconclusive**), identical failure counts (`4` `generation_error`, `2` `false_abstention`), **higher token usage** (`89,997` vs `79,671` tokens), and **lower citation scores** (`citation_precision` `0.8563 → 0.8046`, `citation_recall` `0.9310 → 0.8621`, `citation_validity` `0.9655 → 0.9310`).
- **Why:**
  1. `V5`'s target failure modes (`missed_abstention` and `citation_error`) were already **`0`** in baseline (`failures.jsonl`).
  2. All `6` baseline verdict errors (`g064`, `g066`, `g067`, `g075`, `g001`, `g012`) already occurred in **L2 with gold context** (`l2_baseline/scores.jsonl`), meaning they are generator-level reasoning bottlenecks—not prompt formatting issues.
  3. On `g012`, stricter rules caused the model to spend **`7,758` completion tokens (`123.4s`)** deliberating and then drop its citation (`citations: []`), which dropped `g012` from `1.0` to `0.0` across all three deterministic citation metrics (`deterministic.py` penalizes empty citations whenever `gold_doc_ids` is non-empty).

### 4. Why `V3` (`bge-micro-v2`) Caught a Hidden Failure-Attribution Blind Spot
- **Observation:** Swapping `BAAI/bge-small-en-v1.5` for `SmartComponents/bge-micro-v2` dropped `recall_at_5` from `1.0000` to `0.8750`, dropped macro-F1 by `-0.0378`, breached the `citation_validity` guardrail (`-0.0690`, **Rejected**), and wasn't even faster on retrieval p50 (`40.4 ms` vs `28.4 ms`).
- **Attribution blind spot:** In `V3`, `g028`'s gold abstract fell from rank 1 to rank 6 (`recall_at_5 = 0.0`), causing the generator to abstain (`false_abstention`). Yet the rule-based failure breakdown logged `false_abstention: 2 → 3` and **`retrieval_miss: 0 → 0`**. Without checking per-query `recall_at_5` alongside `failures.jsonl`, an engineer looking only at `failure_breakdown` would blame the generator for an upstream embedding regression!

---

## 3. Shareable Takeaways (Posts, Interviews & Resume)

### Key Themes for LinkedIn / Technical Blog Posts
1. **"Why our RAG system scored 1.00 on Faithfulness, 1.00 on Answer Relevancy, and 1.00 on Recall@5—and still got 21% of verdicts wrong."**
   - Great hook showing why generic LLM-as-judge metrics (`deepeval` faithfulness/relevancy) are necessary but insufficient: every single `CONTRADICT` inversion (`4/12` errors) passed faithfulness (`1.0`), relevancy (`1.0`), and citation validity (`1.0`).
2. **"Why Precision@K lied to us—and why Contextual Relevancy was 0.18 when Recall@5 was 1.00."**
   - Explains sparse-qrels evaluation, single-evidence denominator effects (`1` gold abstract inside `K=5` whole abstracts), and why multi-study citations (`g053`, `g022`) lowered `citation_precision` (`0.8563`) despite `1.00` faithfulness and `0.9655` citation validity.
3. **"Controlled single-slot ablation saved us from shipping two bad changes."**
   - Shows disciplined ML engineering: rejecting a smaller embedder (`V3`, `bge-micro-v2`) that breached the citation validity guardrail (`-6.9 pts`), and reporting a `+0.0000` prompt iteration (`V5`) honestly as **Inconclusive** (paired bootstrap CI `[+0.0000, +0.0000]`) rather than cherry-picking or bundling changes.

### Resume-Ready Bullet Points (Grounded in Measured Numbers)
- **Built a 3-level RAG evaluation harness** (`L1` retrieval, `L2` oracle-context generation, `L3` end-to-end) over the `5,183`-abstract SciFact corpus using `LangChain`, `Chroma`, `DeepEval`, and deterministic citation/verdict/abstention metrics.
- **Diagnosed pipeline failure modes across levels:** achieved `1.0000` `Recall@5` (`0.9097` MRR), `0.8009` L3 verdict macro-F1, `0.9655` `citation_validity`, and `1.0000` `faithfulness` on the human-validated golden `dev` split (`n=29`), isolating `CONTRADICT` polarity errors (`4/6` L3 failures, persisting in L2 gold context) as the primary bottleneck.
- **Executed paired single-slot ablations with bootstrap CIs (`10,000` resamples) and guardrails:** rejected a smaller embedding variant (`bge-micro-v2`, `-0.0378` macro-F1, `citation_validity` guardrail breach `-0.0690`) and demonstrated zero verdict gain (`+0.0000` delta, 95% CI `[+0.0000, +0.0000]`) from stricter prompting when target error modes (`missed_abstention`, `citation_error`) were already `0`.
- **Identified metric & noise trade-offs:** uncovered why `L3` retrieval surfaced extra unannotated valid papers (`citation_precision` `0.8563` vs `0.9310` in L2; even beating L2 macro-F1 `0.8009` vs `0.7584` on `g019`) and quantified context noise via an 8-query `ContextualRelevancy` spot-check (`0.1837` mean).
