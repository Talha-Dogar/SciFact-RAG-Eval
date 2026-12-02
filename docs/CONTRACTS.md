# CONTRACTS.md

Evaluation harness contracts, schemas, interfaces, and file formats locked at Task 05.

## 1. Schemas (`schemas.py`)

Every model and field:

| Model / Enum | Field | Type | Description |
|---|---|---|---|
| `Verdict` (Enum) | `SUPPORT`, `CONTRADICT`, `NOT_ENOUGH_INFO` | `str` | Claim verification labels |
| `QueryType` (Enum) | `direct_factual`, `conversational`, `evidence_explanation`, `unanswerable` | `str` | Query style classifications |
| `Level` (Enum) | `l1`, `l2`, `l3` | `str` | Evaluation stages |
| `FailureCause` (Enum) | `retrieval_miss`, `ranking_loss`, `generation_error`, `unsupported_answer`, `false_abstention`, `missed_abstention`, `citation_error`, `format_error`, `none` | `str` | L3 failure attribution taxonomy |
| `CorpusDocument` | `doc_id` | `str` | Document ID |
| | `title` | `str` | Title |
| | `abstract` | `str` | Full abstract text |
| | `sentences` | `list[str]` | Sentence list |
| `GoldEvidence` | `document_id` | `str` | Corpus document ID |
| | `sentences` | `list[int]` | Sentence indices |
| | `sentence_texts` | `list[str]` | Ground truth sentence texts |
| `Example` | `query_id` | `str` | Unique query ID |
| | `source_claim_id` | `int` | SciFact source claim ID |
| | `question` | `str` | Question / claim prompt |
| | `reference_answer` | `str \| None` | Reference answer |
| | `expected_verdict` | `Verdict \| None` | Ground truth verdict |
| | `gold_evidence` | `list[GoldEvidence]` | Gold evidence citations |
| | `context_doc_ids` | `list[str]` | Document IDs provided in context |
| | `query_type` | `QueryType \| None` | Query type classification |
| | `split` | `train \| dev \| test \| None` | Dataset split |
| | `pool` | `str \| None` | `main` or `reserve` |
| | `status` | `str \| None` | `accepted`, `rejected`, or `draft` |
| | `validation_note` | `str \| None` | Reviewer notes |
| | `nei_check` | `str \| None` | `passed` or `failed` |
| `RetrievedDoc` | `doc_id` | `str` | Retrieved document ID |
| | `score` | `float` | Relevance / retrieval score |
| | `rank` | `int` | 1-based rank |
| | `text` | `str` | Retrieved text |
| `Citation` | `doc_id` | `str` | Cited document ID |
| | `sentence` | `str` | Cited sentence content |
| `ParsedAnswer` | `verdict` | `Verdict` | Parsed prediction |
| | `answer` | `str` | Explanation text |
| | `citations` | `list[Citation]` | Document-level citations |
| `GenerationRecord` | `query_id` | `str` | Query ID |
| | `repeat_idx` | `int` | Repetition index (0-based) |
| | `raw_output` | `str` | Raw generator text |
| | `parsed` | `ParsedAnswer \| None` | Parsed structured answer |
| | `parse_error` | `str \| None` | Error description if unparsed |
| | `prompt_tokens` | `int` | Prompt tokens used |
| | `completion_tokens` | `int` | Completion tokens generated |
| | `latency_ms` | `float` | Generation duration in ms |
| | `cost_usd` | `float \| None` | Calculated cost in USD |
| | `model` | `str` | Model identifier |
| | `langsmith_run_id` | `str \| None` | Tracing run ID |
| `RetrievalRecord` | `query_id` | `str` | Query ID |
| | `docs` | `list[RetrievedDoc]` | Top-k retrieved docs |
| | `latency_ms` | `float` | Retrieval duration in ms |
| `ScoreRecord` | `query_id` | `str` | Query ID |
| | `repeat_idx` | `int` | Repetition index |
| | `langsmith_run_id` | `str \| None` | Tracing run ID |
| | `metrics` | `dict[str, float \| None]` | Metric scores |
| | `judge_reasons` | `dict[str, str]` | DeepEval judge reasons |
| | `judge_errors` | `dict[str, str]` | Non-fatal judge errors |
| `FailureRecord` | `query_id` | `str` | Query ID |
| | `cause` | `FailureCause` | Primary classified failure cause |

## 2. Slot Table (`slots.py`, `registry.py`)

| Slot | Used At | Protocol Input -> Output | Registered Names | Params Schema |
|---|---|---|---|---|
| `chunker` | L1, L3 | `CorpusDocument` -> `list[dict[str, str]]` | `dryrun` | `DryrunChunkerParams(chunk_size: int = 500)` |
| `embedder` | L1, L3 | `list[str]` -> `list[list[float]]` | `dryrun` | `DryrunEmbedderParams(dim: int = 64)` |
| `retriever` | L1, L3 | `query: str, k: int` -> `list[RetrievedDoc]` | `dryrun` | `DryrunRetrieverParams(k: int = 5)` |
| `reranker` | L1, L3 | `query: str, list[RetrievedDoc]` -> `list[RetrievedDoc]` | `passthrough`, `dryrun` | `EmptyParams` |
| `context_formatter` | L2, L3 | `list[RetrievedDoc]` -> `str` | `dryrun` | `EmptyParams` |
| `prompt` | L2, L3 | `get_prompt_text()`, `get_prompt_hash()` | `rag_dryrun_v1` | `PromptParams(prompt_file: str)` |
| `generator` | L2, L3 | `prompt_template, context, question, query_id` -> `GenerationRecord` | `dryrun` | `EmptyParams` |

## 3. JSONL Output Files

| File Name | Record Model | Purpose |
|---|---|---|
| `retrieval.jsonl` | `RetrievalRecord` | Records retrieved documents and latency per query (L1, L3) |
| `generations.jsonl` | `GenerationRecord` | Records raw/parsed model generation, token counts, latency, and cost per query (L2, L3) |
| `scores.jsonl` | `ScoreRecord` | Records deterministic and judged metric scores per query and repeat |
| `failures.jsonl` | `FailureRecord` | Records failure cause attribution per query (L3 only) |

## 4. Config Schema and Hash Rule (`config.py`)

`EvalConfig` fields:
- `name: str`
- `level: Level` (`l1`, `l2`, `l3`)
- `source: Literal["scifact_claims", "golden"]`
- `split: Literal["train", "dev", "test"]`
- `golden_path: str = "data/golden.jsonl"`
- `slots: dict[str, SlotConfig]` (requires exact slots per level)
- `context_k: int | None = None` (optional L3 cut: passes `retrieved_docs[:context_k]` to `context_formatter`)
- `metrics: list[str]` (validated against `LEVEL_METRICS`)
- `judge: bool = False`
- `judge_metrics: list[str] | None = None` (optional subset of `faithfulness`, `answer_relevancy`, `contextual_relevancy`; `contextual_relevancy` is L3-only)
- `example_ids_file: str | None = None` (optional path to a text file of `query_id`s, one per line; mutually exclusive with `--limit`)
- `allow_test: bool = False` (must be `true` together with `example_ids_file` to allow `split: test` without `--allow-test`)
- `repeats: int = 1`
- `seed: int = 42`
- `trace: bool = True`

**Canonical Hash Rule:**
`config_hash` is computed as the SHA-256 hex digest of canonical JSON (sorted keys, compact separators `","` and `":"`) containing:
`level`, `source`, `split`, `slots` (canonical names and params), `metrics` (sorted), `judge`, `repeats`, `seed`, `prompt_hash` (SHA-256 of prompt template), and `example_file_hash` (SHA-256 of example file).
Excluded fields: `name`, `trace`, and `--limit`.

## 5. Run Folder Layout

Each run creates `runs/<YYYYmmdd-HHMMSS>_<name>_<hash8>/` containing:
- `config.yaml`: resolved configuration copy
- `retrieval.jsonl`: per-query retrieval records (L1, L3)
- `generations.jsonl`: per-query generation records (L2, L3)
- `scores.jsonl`: per-query evaluation scores
- `failures.jsonl`: failure attribution classifications (L3 only)
- `metrics.json`: aggregated headline metrics, confusion matrix, counts, excluded retrieval counts, and failure breakdown
- `latency.json`: stage latencies (p50, p95), total tokens, total cost
- `report.md`: human-readable markdown run summary

## 6. Registry Rules

- `@register(slot, name, params_schema)` registers components into `_REGISTRY`.
- Duplicate registration raises `ValueError`.
- Unknown slot or component name raises `ValueError` listing valid names.
- `build(slot, name, params)` validates parameters against `params_schema`. No unvalidated kwargs.

## 7. Compare Rules

- Evaluated only on L3 runs (`level: l3`).
- Both runs must share the identical split, parameters (`judge`, `metrics`, `repeats`, `seed`), and evaluated `query_id` set.
- **One-slot rule**: configs must differ in exactly one component slot. If multiple slots differ, compare terminates with an error.
- Primary metric: `verdict_macro_f1` evaluated with paired bootstrap resampling (10,000 iterations, 95% confidence interval).
- Adoption criterion: `ADOPT: yes` requires delta > 0 and 95% CI strictly excluding zero (`ci_low > 0`).

Status: LOCKED at task 05.
