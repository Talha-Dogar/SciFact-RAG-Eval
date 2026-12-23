# SciFact RAG Evaluation

A three-level evaluation harness and controlled ablation study for scientific claim verification over the SciFact abstract corpus. Given a scientific claim or question, the pipeline retrieves relevant paper abstracts and outputs a structured verdict (`SUPPORT`, `CONTRADICT`, or `NOT_ENOUGH_INFO`) backed by sentence-level citations.

---

## Scope and Goal

This project is built to practice disciplined, component-isolated Retrieval-Augmented Generation (RAG) evaluation—measuring retrieval, generation, and end-to-end behavior separately, changing one component slot at a time, and diagnosing *why* metrics move rather than blindly tuning prompts or models.

Evaluation is split into three levels:

- **L1 (Retriever):** Runs only the retriever on a query to measure whether gold evidence documents are found and ranked near the top.
- **L2 (Generator, Oracle Context):** Feeds the generator only the ground-truth evidence abstracts (`gold_evidence`) to measure verdict accuracy, citation grounding, and abstention behavior without retrieval noise.
- **L3 (End to End):** Connects retriever and generator to measure what an end user actually receives, and assigns every failure to a concrete stage or cause.

```mermaid
flowchart LR
    Q["Golden dev query"] --> C["chunker<br/>(whole_doc)"]
    C --> E["embedder<br/>(bge-small / V3: bge-micro-v2)"]
    E --> R["retriever<br/>(dense Chroma, k=20)"]
    R --> RR["reranker<br/>(passthrough)"]
    RR -->|"L1 eval:<br/>Recall@K, MRR, NDCG@K"| L1["L1 Metrics"]
    RR -->|"top-5 docs (L3)"| F["context_formatter<br/>([doc_id: ...])"]
    G["gold_evidence (L2)"] -->|"oracle context"| F
    F --> P["prompt<br/>(v1 / V5: v2)"]
    P --> GEN["generator<br/>(DeepSeek-V4.1-Flash-1017)"]
    GEN -->|"verdict + citations"| OUT["L2 / L3 Metrics<br/>+ Judge (DeepSeek-V4-Pro-0813)"]
```

**Non-goals:**
- Full-text PDF ingestion (operates strictly on paper abstracts).
- Training or fine-tuning custom embedding models or LLMs.
- Clinical or medical decision support.
- Multi-user production deployment, real-time ingestion, or a web UI beyond the `rageval` CLI.
- Toxicity scoring (irrelevant to peer-reviewed scientific abstracts).

---

## Dataset

### Original SciFact Dataset (Manual GitHub Download)

Because the automated BEIR UKP download server was unreachable from the local network, the original SciFact release archive (`.tar` / `.tar.gz`) was downloaded manually from the official SciFact GitHub repository and unpacked/verified with `rageval data check`.

The raw dataset consists of:
- **`corpus.jsonl`:** `5,183` unique scientific paper abstracts (`doc_id`, `title`, sentence-split `abstract`, structured flag), with `0` empty abstracts and `3` to `367` sentences per abstract (median `8`).
- **`claims_train.jsonl` (`809` claims):** `505` claims with non-empty evidence (`SUPPORT`: `616` evidence entries, `CONTRADICT`: `341`) and `304` empty-evidence claims.
- **`claims_dev.jsonl` (`300` claims):** `188` claims with non-empty evidence (`SUPPORT`: `216`, `CONTRADICT`: `122`) and `112` empty-evidence claims.
- **`claims_test.jsonl` (`300` claims):** Labels and evidence are withheld (`0` non-empty evidence entries), so it is never used.

Integrity checks confirmed `0` missing corpus IDs, `0` out-of-range sentence indices, `0` overlapping claim IDs across splits, `0` claims mixing `SUPPORT` and `CONTRADICT`, and a median of `1` gold evidence document per claim (`1–5` in `dev`).

### Why a Custom Golden Dataset Was Needed

1. **No usable labeled test split:** Raw `claims_test.jsonl` withholds ground-truth verdicts and evidence, making honest held-out evaluation impossible without constructing a clean `dev` / `test` partition from labeled `dev` claims (leaving raw `train` untouched).
2. **Query-style diversity:** Original SciFact entries are uniform, formal declarative assertions. Real users do not query a RAG assistant in a single synthetic template—they ask direct yes/no factual questions, conversational questions, open-ended mechanism/evidence questions, and out-of-scope questions. Rewriting claims into four distinct styles (`direct_factual`, `conversational`, `evidence_explanation`, and `unanswerable`) tests whether retrieval and verdict grounding hold under realistic phrasing shifts without leaking the expected verdict in the question wording.
3. **Verified unanswerable (`NOT_ENOUGH_INFO`) examples via NEI check:** In SciFact, empty `evidence` only means the claim's originally cited abstract did not resolve the claim—another paper among the `5,183` corpus abstracts might still confirm or refute it. To ensure unanswerable queries truly cannot be answered from the corpus, `rageval golden nei-check` builds a shuffled 7-document pool per candidate (its originally cited abstracts plus top BM25 matches across the entire corpus) and runs two independent judge evaluations using the same judge model (`DeepSeek-V4-Pro-0813`) with two different prompts: a **neutral** prompt (asking whether a yes/no direction is supported) and an **adversarial** prompt (explicitly hunting for any supporting or refuting sentence). Only examples judged `NOT_ENOUGH_INFO` by **both** evaluators pass; any disagreement or `ANSWERABLE` decision rejects the example and promotes a replacement from the reserve pool into the same split.
4. **Class balance, human validation, and leak-free splitting:** The golden set is balanced across `SUPPORT`, `CONTRADICT`, and `NOT_ENOUGH_INFO` (`29` evaluated golden `dev` examples: `12` `SUPPORT`, `12` `CONTRADICT`, `5` `NOT_ENOUGH_INFO`), LLM-drafted then human-validated, and strictly partitioned by `source_claim_id` so the `dev` and held-out `test` partitions never share an underlying claim.

### Golden Dataset Distribution (`dev` split)

![Golden Dev Dataset Distribution](docs/assets/golden_dev_distribution.svg)

### Golden Dataset Structure

Each record in the golden JSONL follows the validated `Example` schema:

| Field | Description |
|---|---|
| `query_id` | Unique identifier for the golden evaluation query. |
| `source_claim_id` | Integer ID of the originating SciFact claim (enforces zero leakage across splits). |
| `question` | Human-validated question or claim text phrased without leaking the verdict. |
| `reference_answer` | Optional concise reference explanation accompanying the golden label. |
| `expected_verdict` | Question-relative ground-truth verdict: `SUPPORT`, `CONTRADICT`, or `NOT_ENOUGH_INFO`. |
| `gold_evidence` | List of evidence entries (`document_id`, `sentences` indices, `sentence_texts`) grounding the verdict. |
| `context_doc_ids` | List of gold document IDs supplied directly as context during L2 evaluation. |
| `query_type` | Query style category: `direct_factual`, `conversational`, `evidence_explanation`, or `unanswerable`. |
| `split` | Assigned partition (`dev` or held-out `test`). |
| `pool` | `"main"` (active benchmark pool) or `"reserve"` (backup pool for replacements). |
| `status` | Review state (`"draft"`, `"accepted"`, or `"rejected"`). |
| `validation_note` | Optional human review or automated check annotation. |
| `nei_check` | Dual-evaluator corpus check status for unanswerable queries (`"passed"`, `"failed"`, or `null`). |

---

## Evaluation Metrics

### Goal

Separate deterministic, free **Tier A** checks (retrieval coverage, verdict accuracy/F1, abstention, citation grounding, and failure attribution) from paid **Tier B** LLM-as-judge checks (`deepeval` using `DeepSeek-V4-Pro-0813`, separate from the `DeepSeek-V4.1-Flash-1017` generator). `Precision@K` is intentionally excluded as a headline retrieval metric because with a median of `1` gold document per claim it is mathematically capped at `1/K` (`0.20` at `K=5`) and unfairly penalizes retrieving genuinely relevant unannotated papers.

### Metrics Summary

| Level | Metric Name | Conceptual Measurement Steps | Dataset / Subset Used |
|---|---|---|---|
| L1, L3 | `Recall@5`, `Recall@20` | Sort retrieved documents by rank, take the top `K`, and compute the fraction of `gold_evidence` document IDs present in that top-`K` slice. | Golden `dev` answerable examples (`unanswerable` excluded) |
| L1, L3 | `MRR` | Find the rank `r` of the highest-ranked gold document in the retrieved list and take `1 / r` (or `0` if absent), averaged across queries. | Golden `dev` answerable examples (`unanswerable` excluded) |
| L1, L3 | `NDCG@5`, `NDCG@20` | Sum `1 / log2(rank + 1)` for each gold document inside top `K` (`DCG@K`) and divide by the ideal ranking score (`IDCG@K`) for binary relevance. | Golden `dev` answerable examples (`unanswerable` excluded) |
| L2, L3 | `Verdict Accuracy` & `Verdict Macro-F1` | Parse the structured JSON verdict, compare against `expected_verdict` (`SUPPORT`, `CONTRADICT`, `NOT_ENOUGH_INFO`), compute per-class F1 from TP/FP/FN, and average equally across all three classes. | Full golden `dev` split (all 3 classes) |
| L2, L3 | `Confusion Matrix` | Tabulate `3 x 3` counts of expected verdict rows against predicted verdict columns to expose directional flips (such as `CONTRADICT` predicted as `SUPPORT`). | Full golden `dev` split |
| L2, L3 | `Abstention Accuracy`, `False` & `Missed Abstention Rate` | Track `missed_abstention` (answering `SUPPORT`/`CONTRADICT` when `NOT_ENOUGH_INFO` is expected) and `false_abstention` (answering `NOT_ENOUGH_INFO` on answerable claims). | Golden `dev` (`NOT_ENOUGH_INFO` for missed; answerable for false) |
| L2, L3 | `Citation Precision`, `Citation Recall`, `Citation Validity` | Compare unique cited `doc_id`s against `gold_evidence` (`precision = |cited & gold| / |cited|`, `recall = |cited & gold| / |gold|`) and against the provided context (`validity = |cited & context| / |cited|`; empty citations score `0` when gold evidence exists). | Full golden `dev` split |
| L2, L3 | `Faithfulness` | LLM judge extracts claims from the generated answer and checks whether any claim contradicts or goes beyond the provided context abstracts. | Full golden `dev` split |
| L2, L3 | `Answer Relevancy` | LLM judge evaluates whether statements in the generated answer directly address the input question without irrelevant digressions. | Full golden `dev` split |
| L3 | `Contextual Relevancy` | LLM judge evaluates what fraction of statements across *all* retrieved context abstracts are relevant to answering the input question. | 8-example golden `dev` spot-check sample (2 per `query_type`) |
| L3 | `Failure Breakdown by Cause` | Deterministic waterfall per query (first match wins): `format_error` → `retrieval_miss` / `ranking_loss` → `missed_abstention` / `false_abstention` → `citation_error` → `generation_error` → `none`. | Full golden `dev` split |
| L1, L2, L3 | `Latency` & `Token Cost` | Record wall-clock p50/p95 retrieval and generation milliseconds plus prompt/completion token counts and USD cost (when pricing is configured). | Full golden `dev` split |

---

## Baseline, Variants, and Contextual Relevancy Scope

- **Frozen Baseline (`baseline-v1`):** Uses `whole_doc` chunking (title + abstract as one chunk), normalized `BAAI/bge-small-en-v1.5` embeddings, dense Chroma retrieval (`k = 20` retrieved, top `5` passed to the generator via `context_k = 5`), `passthrough` reranking, `[doc_id: ...]` context formatting, the `rag_grounded_v1` prompt, and DeepSeek generation (`temperature = 0.0`, `repeats = 1`, `seed = 42`).
- **Single-Slot Variant Discipline:** Every variant modifies **exactly one component slot** while keeping the golden `dev` queries, seed, judge, and remaining slots identical to `baseline-v1`. Adoption requires a positive L3 `verdict_macro_f1` delta whose `10,000`-resample paired bootstrap 95% CI excludes zero and passes three guardrails (abstention accuracy drop `<= 5` pts, citation validity drop `<= 5` pts, end-to-end p50 latency `<= 2x` baseline):
  - **Evaluated variants:** An embedding sensitivity check swapping `BAAI/bge-small-en-v1.5` for smaller `SmartComponents/bge-micro-v2` (`V3`), and a prompt variant tightening abstention and citation rules (`V5`: `rag_grounded_v2`).
  - **Planned but deferred variants:** Hybrid dense + BM25 retrieval (`V1`), cross-encoder reranking (`V2`), and shrinking generator context from `5` to `3` documents (`V4`) were defined in the variant plan but not executed.
- **Contextual Relevancy Scope:** Evaluating `ContextualRelevancyMetric` on every example requires the highest number of judge calls (scoring statements across every retrieved abstract). By design, it was excluded from per-example dev runs and executed **once** as a non-binding diagnostic spot-check on `8` representative `dev` queries (`2` per `query_type`), while per-example retrieval coverage is tracked deterministically via `Recall@K`, `MRR`, and failure attribution.

---

## Evaluation Harness and Key Commands

The `rageval` harness separates configuration, slot implementations, and execution:
- YAML configs in `configs/` declare the evaluation level (`l1`, `l2`, `l3`), dataset split, and registered slot implementations (`chunker`, `embedder`, `retriever`, `reranker`, `context_formatter`, `prompt`, `generator`).
- Vector indexes are built lazily once and cached under `data/indexes/` keyed by chunker, embedder, and corpus SHA-256 hash.
- Every run writes reproducible stage outputs (`config.yaml`, `retrieval.jsonl`, `generations.jsonl`, `scores.jsonl`, `failures.jsonl`, `metrics.json`, `latency.json`, `report.md`) to a new folder under `runs/`.
- The `compare` command programmatically enforces the **one-slot rule**, verifies identical `query_id` sets and evaluation parameters, and computes the paired bootstrap confidence interval.
- Access to the held-out `test` split is blocked at both loader and CLI levels unless explicitly unlocked with `--allow-test`.

### Most Important Commands

```powershell
# 1. Install Python 3.12 environment and pinned dependencies
uv sync

# 2. Extract and run integrity checks on the manually downloaded SciFact archive
uv run rageval data check --archive <path-to-scifact.tar.gz>

# 3. Golden dataset creation, human review, stratification, NEI check, and stats
uv run rageval golden generate --seed 42
uv run rageval golden validate
uv run rageval golden split --seed 42
uv run rageval golden nei-check
uv run rageval golden stats

# 4. Run L1 (retrieval), L2 (gold-context generation), and L3 (end-to-end) evaluations
uv run rageval run --config configs/l1_baseline.yaml
uv run rageval run --config configs/l2_baseline.yaml
uv run rageval run --config configs/l3_baseline.yaml
uv run rageval run --config configs/l3_baseline_cr_spotcheck.yaml
uv run rageval run --config configs/l3_V3.yaml
uv run rageval run --config configs/l3_V5.yaml

# Optional flags: --limit N (smoke test), --no-trace (disable LangSmith), --metrics-only <run_dir>

# 5. Paired statistical comparison (enforces one-slot rule + 10,000-resample bootstrap)
uv run rageval compare <baseline_run_dir> <variant_run_dir>

# 6. Lint, formatting, and static type checks
uv run ruff check src
uv run ruff format --check src
uv run mypy src
```

---

## Project Structure

```text
SciFact_RAG_Eval/
├── AGENTS.md                  # Session rules, quality gates, and data safety rules
├── pyproject.toml             # Python 3.12 dependencies and ruff/mypy settings
├── configs/                   # YAML configs for dry-runs, L1/L2/L3 baselines, variants, pricing
│   └── samples/               # Fixed query-ID list for the 8-example CR spot-check
├── prompts/                   # Versioned prompt templates for RAG, golden drafting, and NEI check
├── scripts/
│   └── spike.py               # Initial DeepSeek / DeepEval connectivity verification
├── src/rageval/
│   ├── cli.py                 # Typer CLI (run, compare, data, golden subcommands)
│   ├── config.py              # Pydantic config validation and deterministic hashing
│   ├── registry.py / slots.py # Component slot protocols and pluggable registry
│   ├── runner.py              # Staged L1/L2/L3 execution, latency tracking, artifact writer
│   ├── attribution.py         # Deterministic L3 failure-cause classifier
│   ├── schemas.py             # Core Pydantic models (Example, RetrievedDoc, ScoreRecord, etc.)
│   ├── tracing.py / report.py # LangSmith span helpers and Markdown run-report generator
│   ├── dataset_analysis/      # Archive integrity checks, golden generation/validation, NEI check
│   ├── indexing/              # Whole-doc chunker, embedder wrapper, Chroma index builder
│   ├── retrieval/             # Dense retriever and passthrough reranker
│   ├── generation/            # Context formatter, DeepSeek ChatOpenAI generator, JSON parser
│   └── metrics/               # L1 retrieval, L2/L3 deterministic, DeepEval judged, bootstrap stats
├── docs/
│   ├── SPEC.md / DECISIONS.md # Project scope, locked choices, and architecture contracts
│   ├── STACK.md / STRUCTURE.md# Locked model/library stack and repository layout rules
│   ├── decisions/             # Approved metric definitions and variant experiment plans
│   ├── findings/              # Measured dataset, baseline, variant, spot-check, and analysis docs
│   ├── report.md              # Formal project synthesis report
│   └── insights.md            # Shareable experimentation takeaways and deep-dive Q&A
├── tasks/                     # Step-by-step task specifications for each project milestone
├── data/                      # Gitignored: raw SciFact corpus/claims, Chroma indexes, golden JSONL
└── runs/                      # Gitignored: per-run evaluation outputs, metrics, and compare reports
```

---

## Results: Key Insights

Rather than reporting raw run logs, the experimentation on the `29`-example golden `dev` set surfaced six practical RAG evaluation insights:

1. **High Retrieval Recall (`1.000`) Naturally Coexists with Low Contextual Relevancy (`0.184` mean):**
   `Recall@5 = 1.000` means the gold abstract reached the top-5 context window on every answerable claim, whereas `ContextualRelevancy` (`0.184` overall across the 8-query spot-check, all individual queries `< 0.50`) measures the fraction of *all* sentences across *all* retrieved abstracts that directly help answer the query. Because SciFact claims typically rely on a single gold document (median `1.0`) inside `3–5` retrieved whole abstracts (`whole_doc` chunking, median `8` sentences per abstract), ~80%+ of the context window consists of topically adjacent distractor abstracts or non-evidence abstract sentences. Unanswerable queries push the score even closer to zero (`0.074` group mean) because no document in the corpus answers them, turning the entire retrieved context into background noise even when the model correctly abstains.

   ![Contextual Relevancy Spot-Check vs. Recall@5](docs/assets/contextual_relevancy.svg)

2. **Why `Precision@K` Misleads on Single-Evidence Scientific Corpora:**
   With a median of `1` gold document per claim, even a theoretically perfect retriever returning the gold document at rank 1 inside `K = 5` is mathematically capped at `Precision@5 = 0.20` (`0.05` at `K = 20`). Worse, SciFact's `gold_evidence` labels are sparse—they record the specific paper linked to the original claim rather than exhaustively labeling every paper in the `5,183`-abstract corpus that addresses the question. A retriever that surfaces additional valid clinical or mechanistic papers would be penalized as false positives by `Precision@K`, making `Recall@K`, `MRR`, and `NDCG@K` much cleaner signals of retrieval quality.

3. **Why `Citation Precision` (`0.856`) Trails Other `>0.90` L3 Metrics:**
   In L3 baseline, `Recall@5` (`1.000`), `abstention_accuracy` (`0.931`), `citation_validity` (`0.966`), `citation_recall` (`0.931`), `faithfulness` (`1.000`), and `answer_relevancy` (`1.000`) all exceeded `0.90`, yet `citation_precision` sat at `0.856` (down from `0.931` in L2 oracle-context). Inspecting the predictions reveals this is **not** citation hallucination or unfaithfulness: in L2, the generator only sees gold documents and cannot cite outside them; in L3, top-5 retrieval surfaces *other* genuinely relevant studies from the corpus alongside the labeled gold paper. Because the generator faithfully cites all retrieved abstracts that directly support or refute the claim (`citation_validity = 0.966`, `faithfulness = 1.000`), those valid extra citations are scored as non-matches against single-paper `gold_evidence` (`|cited ∩ gold| / |cited|`).

4. **Perfect LLM-Judge Scores (`1.00` Faithfulness & Relevancy) Can Mask `20.7%` Verdict Errors:**
   Every single `generation_error` in the L3 baseline (`4` of the `6` total errors, all on `CONTRADICT` claims misclassified as `SUPPORT`, yielding `66.7%` `CONTRADICT` recall) scored **`1.00` on `faithfulness`, `1.00` on `answer_relevancy`, and `1.00` on `citation_validity`**. In each case, the generator retrieved the right document, copied the exact refuting sentence, and summarized what the paper found accurately—yet still assigned the wrong logical polarity (`SUPPORT` instead of `CONTRADICT`). Standard RAG judge metrics verify grounding and on-topic answers, not logical negation/entailment polarity; without deterministic verdict checks against a balanced `SUPPORT`/`CONTRADICT` set, an LLM-judge dashboard alone would report `1.00` across the board and miss the primary failure mode.

   ![L3 Baseline Metric Gap and 3x3 Confusion Matrix](docs/assets/baseline_metrics_and_confusion.svg)

5. **The `L3 > L2` Retrieval Paradox (`0.801` vs. `0.758` Macro-F1):**
   Oracle-context generation (L2) is usually assumed to be an upper bound for end-to-end RAG (L3), yet L3 slightly outperformed L2 (`+0.043` macro-F1). On a claim where the single annotated gold document only stated an indirect risk relationship (causing the cautious L2 generator to abstain with `NOT_ENOUGH_INFO`), L3 corpus retrieval surfaced two other cohort studies stating the direct inverse relationship—turning a false abstention into a correct `CONTRADICT` verdict. When ground-truth annotations are single-document and indirect, corpus-wide retrieval can provide clearer corroborating evidence than the oracle label alone.

   ![Baseline Stage Comparisons: L1 vs. L3 and L2 vs. L3](docs/assets/retrieval_generation_and_variants.svg)

6. **Why Neither Variant Was Adopted (`V5` & `V3`) and What Attribution Missed:**
   - **Stricter prompting (`V5`, `rag_grounded_v2`):** Produced **`+0.000` macro-F1 delta** (`95% CI: [+0.000, +0.000]`, **Inconclusive**), left every failure count unchanged, increased total tokens (`89,997` vs. `79,671`), and lowered citation scores (`citation_precision` `0.856 → 0.805`, `citation_validity` `0.966 → 0.931`). Because the targeted errors (`missed_abstention`, `citation_error`) were already `0` in the baseline while all `6` baseline verdict errors already occurred in L2 with gold context, prompt rules could not fix reasoning-level polarity errors—and stricter rules only caused a false-abstention query to drop its citation, incurring a deterministic citation penalty.
   - **Smaller embedder sensitivity test (`V3`, `bge-micro-v2`):** Dropped `Recall@5` (`1.000 → 0.875`), lowered macro-F1 (`-0.038`), breached the 5-point `citation_validity` guardrail (`0.966 → 0.897`, **Rejected**), and did not even reduce retrieval p50 latency (`40.4 ms` vs. `28.4 ms`). Critically, when a gold document dropped out of the top-5 window and caused the generator to abstain, the rule-based failure classifier logged **`false_abstention` (`+1`)** while keeping **`retrieval_miss` at `0`**—showing that failure-attribution waterfalls must be paired with stage-level retrieval metrics (`Recall@5`) so upstream retrieval regressions are not misread as generator conservatism.

   ![Variant Comparison: L3 Baseline vs. V3 vs. V5](docs/assets/variant_comparison.svg)
