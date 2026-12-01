# Task 05: Evaluation harness and component slots

Type: Execution. Depends on: tasks 3 and 4 (done). Read order: `AGENTS.md`, `docs/STATUS.md`, this file.

## Goal

Build the harness that every later task runs through: a slot registry, config-driven component selection, a staged runner that writes a run folder, the metric code named in task 3, and a `compare` command that enforces the task 4 adopt rule. Also draft and lock `docs/CONTRACTS.md`.

This task builds **no real baseline components**. Real retriever, chunker, embedder, reranker, prompt and generator come in tasks 7 and 8. This task ships only the slots, plus `dryrun` components (deterministic stand-ins, no LLM calls) so the harness can be verified at no LLM cost.

## Read first (source of truth, do not restate their content)

- `docs/decisions/03_metrics.md`: the exact metric list per level, tiers, definitions. Implement only metrics named there. Add no others.
- `docs/decisions/04_variants.md`: the candidate variants. The slot names you register must cover every slot that any listed variant changes. If a variant changes something that fits no slot below, stop and ask.
- `docs/DECISIONS.md`: split policy and locked choices.
- `docs/STACK.md`: model IDs and library choices. `docs/STRUCTURE.md`: folder layout. If a path below conflicts with STRUCTURE.md, STRUCTURE.md wins; stop and ask if unsure.

## Files you may touch

Create or edit only these (paths relative to `src/rageval/` unless stated):

- `schemas.py`, `slots.py`, `registry.py`, `config.py`
- `dataset_analysis/sources.py` (example loaders)
- `components/dryrun.py` (dry-run components)
- `metrics/retrieval.py`, `metrics/deterministic.py`, `metrics/judged.py`, `metrics/stats.py`, `metrics/__init__.py`
- `attribution.py`, `runner.py`, `report.py`, `tracing.py`, `cli.py`
- `configs/dryrun_l1.yaml`, `configs/dryrun_l2.yaml`, `configs/dryrun_l3.yaml`, `configs/pricing.yaml`
- `docs/CONTRACTS.md`, `docs/STATUS.md`

If you already have `settings.py` from task 1, reuse it; do not rewrite it. If you need any other file, or a dependency missing from `pyproject.toml`, stop and ask.

## Steps

Do the steps in order. Run `uv run ruff check src`, `uv run ruff format --check src` and `uv run mypy src` after steps 3, 7 and 10.

### Step 1: Schemas (`schemas.py`)

Pydantic v2 models, frozen where noted. Field names here become the JSONL field names. Do not rename them later.

- Enums: `Verdict` (`SUPPORT`, `CONTRADICT`, `NOT_ENOUGH_INFO`), `QueryType` (`direct_factual`, `conversational`, `evidence_explanation`, `unanswerable`), `Level` (`l1`, `l2`, `l3`).
- `CorpusDocument`: `doc_id`, `title`, `abstract`, `sentences: list[str]`.
- `GoldEvidence` (mirrors the golden file exactly): `document_id: str`, `sentences: list[int]`, `sentence_texts: list[str]`. Note the name `document_id` here versus `doc_id` on `RetrievedDoc`, `Citation` and `CorpusDocument`; metrics compare `RetrievedDoc.doc_id` to `GoldEvidence.document_id`. Do not rename either side.
- `Example` (one model for both sources; mirrors the golden file): `query_id`, `source_claim_id`, `question`, `reference_answer: str | None`, `expected_verdict: Verdict | None`, `gold_evidence: list[GoldEvidence]`, `context_doc_ids: list[str]`, `query_type: QueryType | None`, `split: "train" | "dev" | "test" | None`, `pool: str | None` (`main` or `reserve`), `status: str | None` (`accepted`, `rejected`, `draft`), `validation_note: str | None`, `nei_check: str | None` (`passed` or `failed`). For `scifact_claims` examples, `context_doc_ids` is the gold doc ids and `pool`, `status`, `validation_note`, `nei_check` are `None`.
- `RetrievedDoc`: `doc_id`, `score`, `rank` (1-based), `text`.
- `Citation`: `doc_id`, `sentence: str`.
- `ParsedAnswer`: `verdict: Verdict`, `answer: str`, `citations: list[Citation]`.
- `GenerationRecord`: `query_id`, `repeat_idx`, `raw_output`, `parsed: ParsedAnswer | None`, `parse_error: str | None`, `prompt_tokens`, `completion_tokens`, `latency_ms`, `cost_usd: float | None`, `model`, `langsmith_run_id: str | None`.
- `RetrievalRecord`: `query_id`, `docs: list[RetrievedDoc]`, `latency_ms`.
- `ScoreRecord`: `query_id`, `repeat_idx`, `langsmith_run_id: str | None`, `metrics: dict[str, float | None]`, `judge_reasons: dict[str, str]`, `judge_errors: dict[str, str]`.
- `FailureCause` enum and `FailureRecord` (`query_id`, `cause`): take the cause names from the failure breakdown in `03_metrics.md`. If that file defines none, stop and ask.

A parse failure is recorded in `parse_error` with `parsed = None`. It never raises and never aborts the run.

### Step 2: Slot interfaces and registry (`slots.py`, `registry.py`)

Slots are the only things a variant may change. Define one `Protocol` per slot in `slots.py`:

| Slot | Used at | Input to output |
|---|---|---|
| `chunker` | L1, L3 | `CorpusDocument` to list of chunks (each keeps `doc_id`) |
| `embedder` | L1, L3 | list of texts to vectors |
| `retriever` | L1, L3 | query, k to list of `RetrievedDoc` (chunk to doc aggregation by `max` score lives inside the retriever) |
| `reranker` | L1, L3 | query, list of `RetrievedDoc` to reordered list (identity allowed, name `passthrough`) |
| `context_formatter` | L2, L3 | list of `RetrievedDoc` to context string with doc ids visible |
| `prompt` | L2, L3 | name of a versioned file in `prompts/`; loader returns text and SHA-256 |
| `generator` | L2, L3 | prompt and context and question to `GenerationRecord` |

If `04_variants.md` needs a slot not in this table (for example query rewriting), stop and ask before adding it.

`registry.py`:

- `@register(slot, name)` decorator; `build(slot, name, params)` returns an instance.
- Duplicate registration raises. An unknown `name` raises an error that lists the valid names for that slot.
- Each registered class exposes `params_schema` (a Pydantic model). `build` validates `params` against it. No unvalidated kwargs.

### Step 3: Config (`config.py`)

Pydantic `EvalConfig`, loaded from YAML:

```yaml
name: dryrun_l3
level: l3                  # l1 | l2 | l3
source: golden             # scifact_claims | golden
split: dev                 # train | dev | test
golden_path: data/golden.jsonl     # only for source: golden
slots:
  chunker:   {name: dryrun, params: {}}
  embedder:  {name: dryrun, params: {}}
  retriever: {name: dryrun, params: {k: 5}}
  reranker:  {name: passthrough, params: {}}
  context_formatter: {name: dryrun, params: {}}
  prompt:    {name: rag_dryrun_v1, params: {}}
  generator: {name: dryrun, params: {}}
metrics: [recall_at_k, mrr]        # must be names from 03_metrics.md for this level
judge: false               # true runs deepeval metrics (paid)
repeats: 1
seed: 42
trace: true                # default true; set false or pass --no-trace to disable
```

Rules:

- Only slots used by the level are required: L1 needs `chunker, embedder, retriever, reranker`; L2 needs `context_formatter, prompt, generator`; L3 needs all seven. Extra slots are an error.
- `metrics` entries are validated against the metric registry for that level (Step 5). Unknown names are an error.
- **Test split guard:** `split: test` is rejected unless the CLI is called with `--allow-test`. The CLI must print a clear refusal otherwise. This is a hard rule from `AGENTS.md`.
- `config_hash` = SHA-256 of canonical JSON (sorted keys) of: level, source, split, slots, metrics, judge, repeats, seed, plus the SHA-256 of the prompt file and of the example file. It excludes `name`, `trace`, and `--limit`.

### Step 4: Example loaders (`dataset_analysis/sources.py`)

Read from `RAGEVAL_DATA_DIR` (default `data/`). Do not modify files there.

- `scifact_claims`: reads `claims_train.jsonl` or `claims_dev.jsonl` (fields per `docs/findings/02_dataset.md`: `id`, `claim`, `evidence`, `cited_doc_ids`). Map to `Example` with `question = claim`, `source_claim_id = id`, `expected_verdict` from the evidence label, and gold evidence doc ids and sentence indices. Used for L1 (task 7), which does not wait for the golden set. `split: test` is refused here too, since test labels are withheld.
- `golden`: reads the JSONL at `golden_path` into `Example` (task 6 is done; field names match). The file also holds rejected examples and reserve drafts, so the loader **keeps only records with `pool == "main"` and `status == "accepted"`** and then filters by the config `split`. Rejected and draft records are never scored. A kept record whose `split` is `None` is an error.
- Loader raises if any `source_claim_id` appears in more than one split among the kept records, or if a field name does not match `Example` (do not adapt silently).
- `load_corpus()` reads `corpus.jsonl` into `CorpusDocument`.
- `--limit N` takes the first N examples after a stable sort by `query_id`. It is deterministic.

### Step 5: Metrics (`metrics/*`)

Implement exactly the metrics named in `docs/decisions/03_metrics.md`, each registered by name with the level(s) it applies to. Definitions below apply unless `03_metrics.md` defines it differently; then `03_metrics.md` wins.

- `metrics/retrieval.py` (L1 and L3 retrieval stage): `recall_at_k` and `mrr` at doc level, using gold doc ids. Examples with no gold evidence (NEI, unanswerable) are excluded from these metrics, and the excluded count is reported next to the metric.
- `metrics/deterministic.py` (L2 and L3):
  - `verdict_accuracy`, `verdict_macro_f1`, and a 3x3 confusion matrix (matrix goes into `metrics.json`, not into per-example scores). Implement macro-F1 by hand (no new dependency).
  - Abstention metrics for NEI and unanswerable examples, as named in `03_metrics.md`.
  - Citation precision, recall and validity at **doc level**, as named in `03_metrics.md`. Validity means the cited `doc_id` was in the context given to the generator.
  - Unparsed outputs count as wrong for verdict metrics and are counted separately in `metrics.json`.
- `metrics/judged.py` (only when `judge: true`):
  - Judge LLM: `DeepSeek-V4-Pro-0813` via LangChain `ChatOpenAI` with the DeepSeek `base_url`, wrapped in a `DeepEvalBaseLLM` subclass. Model ID and base URL come from settings, not from literals in code.
  - `deepeval` metrics: faithfulness and answer relevancy (L2, L3); contextual relevancy (L3 only). Store score in `metrics` and the reason text in `judge_reasons`.
  - `GEval`: provide a generic `make_geval(name, criteria)` hook, and register only the criteria that `03_metrics.md` lists as having no native `deepeval` metric. If none, register none.
  - A judge call that errors stores `null` plus a message in `judge_errors`. It never aborts the run. Judge calls are made per example, never batched across examples.
- `metrics/stats.py`:
  - `paired_bootstrap(a, b, n_resamples=10000, seed, alpha=0.05)`: paired per-example resampling; returns mean delta, CI low, CI high. Use `random.Random(seed)` or numpy only if numpy is already in `pyproject.toml`.
  - Used by `compare` (Step 9). For macro-F1 (not an average of per-example values), recompute macro-F1 on each resample of paired examples rather than averaging.

### Step 6: Attribution (`attribution.py`)

L3 only. Deterministic classifier, evaluated in this order, first match wins. Use the cause names from Step 1.

1. generation produced no parseable output
2. no gold doc in retrieved top-k (retrieval miss) or gold doc present but ranked below the context cutoff (ranking loss)
3. expected verdict is NEI or unanswerable but model answered SUPPORT or CONTRADICT (missed abstention); reverse case (false abstention)
4. a cited doc was not in context (citation error)
5. verdict wrong although gold was in context (generation error)
6. none

If `03_metrics.md` defines a different taxonomy or order, follow it. Write one `FailureRecord` per failed example to `failures.jsonl`. `metrics.json` gets the breakdown counts.

### Step 7: Tracing (`tracing.py`)

- Thin wrapper: re-export `langsmith.traceable`, and `eval_trace_scope(enabled, project_name, tags, metadata)` built on `langsmith.tracing_context`.
- Tracing is **on by default for L1, L2 and L3 runs** (`trace: true` in every config, including the dryrun configs). It is off only when the config has `trace: false` or the CLI has `--no-trace`. When off, nothing is sent to LangSmith. This spec names these runs for tracing, so the `AGENTS.md` rule to set `LANGCHAIN_TRACING_V2=false` does not apply to them; the runner sets tracing through `eval_trace_scope`, not through the environment variable.
- If tracing is on but `LANGCHAIN_API_KEY` is missing, print one warning and continue untraced. Never fail the run because of tracing.
- When on, wrap each example in one root span (`query_id`, `split`, `config_hash`, `level` as metadata) with child spans per stage actually run: L1 `retrieve`, `rerank`; L2 `format_context`, `generate`; L3 all of these; and `metrics` at every level. Save the run id into `GenerationRecord.langsmith_run_id` (L2, L3) and into `ScoreRecord` as `langsmith_run_id` (all levels; add this field to `ScoreRecord` in Step 1).

### Step 8: Runner (`runner.py`, `components/dryrun.py`)

Stages run in order and each writes its JSONL file as it goes (append per example, so an interrupted run keeps partial output):

- **L1:** retrieval stage then retrieval metrics. Writes `retrieval.jsonl`.
- **L2:** gold context. For each example, build context from the corpus docs listed in the example's `context_doc_ids` (for golden examples this includes unanswerable ones, whose context is the near-miss document the generator must abstain on; do not substitute an empty context and do not use `gold_evidence` docs instead). Then context_formatter, prompt, generator. Writes `generations.jsonl`.
- **L3:** retrieval, rerank, context_formatter, prompt, generator. Writes `retrieval.jsonl` and `generations.jsonl`.
- Then metrics, writing `scores.jsonl`. At L3 then attribution, writing `failures.jsonl`.

Run folder `runs/<YYYYmmdd-HHMMSS>_<name>_<hash8>/` (hash8 = first 8 chars of `config_hash`) contains:

`config.yaml` (resolved copy), `retrieval.jsonl`, `generations.jsonl`, `scores.jsonl`, `failures.jsonl` (L3 only), `metrics.json` (aggregate metrics, confusion matrix, counts, excluded counts, failure breakdown), `latency.json` (per-stage p50 and p95, total tokens, total cost), `report.md`.

Cost: read per-million-token prices from `configs/pricing.yaml` keyed by model ID, with keys left **empty for the user to fill**. Do not invent prices. If a price is missing, `cost_usd` is `null` and `latency.json` says `"pricing": "missing"`.

Options: `--limit N`, `--repeats N` (overrides config), `--seed`, `--no-trace`, `--allow-test`, `--metrics-only <run_folder>` (recompute `scores.jsonl` from saved outputs, no generation), and `--reuse retrieval=<run_folder>` (skip retrieval and load its `retrieval.jsonl`; allowed only if that run's slots for `chunker`, `embedder`, `retriever`, `reranker`, split, and example file hash match the current config, otherwise error).

Generator and judge calls: one retry on transient HTTP errors (429, 5xx) with a short backoff; then record the failure and continue.

`components/dryrun.py` registers `dryrun` entries for every slot (and `passthrough` for `reranker`), plus a `rag_dryrun_v1` prompt file in `prompts/` if prompts must be files (stop and ask if `prompts/` is not in `docs/STRUCTURE.md`). Behavior: deterministic from `seed` and `query_id`; the dryrun generator returns valid JSON with a verdict and one citation to the first context doc; it makes no LLM call. Do not name any module, class or registry entry after a Python built-in or standard-library module (for example `mock`, `none`, `random`, `types`).

### Step 9: Report and compare (`report.py`, `cli.py`)

`report.md` per run: config summary, headline metrics for that level (from `03_metrics.md`), confusion matrix, failure breakdown at L3, latency and cost totals. About one page.

CLI commands (Typer, registered in `cli.py`):

- `rageval run --config <path> [options from Step 8]` prints the run folder path at the end.
- `rageval compare <run_a> <run_b>` where `run_a` is the baseline.
  - **L3 only.** Error if either run is not `l3`.
  - Error unless both runs have the same split, example file hash, and `query_id` set.
  - **One-slot rule:** diff the `slots` of the two configs. If more than one slot differs, or `judge`, `metrics`, `repeats`, `seed` differ, print which ones and exit with an error. This enforces the variant rule in `AGENTS.md`.
  - Primary metric: L3 `verdict_macro_f1` (per `04_variants.md`). Report delta with paired bootstrap 95% CI (Step 5). Print `ADOPT: yes` only if the CI excludes zero **and** the delta is positive, else `ADOPT: no`.
  - Also report deltas with CIs for the other L3 metrics and for failure-cause counts. These are informational and never decide adoption.
  - Writes `compare_<run_a>_vs_<run_b>.md` into `run_b`'s folder.
- `rageval --help` lists `run` and `compare`, plus any commands from tasks 1 and 2.

### Step 10: Contracts (`docs/CONTRACTS.md`)

Write the file from what you built, and only from it:

1. Schemas: every model and field from Step 1, as a table.
2. Slot table (Step 2) with registered names and each slot's params schema.
3. JSONL files: file name, one record model, one-line purpose.
4. Config schema and hash rule (Step 3).
5. Run folder layout (Step 8).
6. Registry rules (Step 2).
7. Compare rules (Step 9).

End the file with the line `Status: LOCKED at task 05.` Later tasks must not change this file unless their spec says so.

## Acceptance checklist

- [ ] Every item in Steps 1 to 10 is implemented in the files listed, and no other files were touched.
- [ ] Only metrics named in `docs/decisions/03_metrics.md` exist; none were added.
- [ ] Every slot needed by a variant in `docs/decisions/04_variants.md` exists in the registry.
- [ ] `split: test` is refused without `--allow-test`.
- [ ] A run with a bad slot name fails and lists valid names.
- [ ] Parse failures and judge failures are recorded, not raised.
- [ ] `compare` refuses runs that differ in more than one slot.
- [ ] No prices, model IDs, or library versions were invented.
- [ ] `docs/CONTRACTS.md` is written and marked LOCKED.
- [ ] `ruff check`, `ruff format --check`, and `mypy` pass.

## Verification (run by the user, not the agent)

Dry-run commands make no LLM calls, so they cost nothing; with tracing on they send traces to LangSmith (free tier), so use `--no-trace` to avoid that. The agent only runs ruff, format check, and mypy.

```powershell
uv run rageval --help
uv run rageval run --config configs/dryrun_l1.yaml --limit 5
uv run rageval run --config configs/dryrun_l2.yaml --limit 5
uv run rageval run --config configs/dryrun_l3.yaml --limit 5
uv run rageval run --config configs/dryrun_l3.yaml --limit 5 --seed 7
uv run rageval compare <l3_run_a> <l3_run_b>
uv run rageval run --config configs/dryrun_l3.yaml --split test
```

Expected:

1. `--help` shows `run` and `compare`.
2. Each `run` prints a run folder under `runs/` containing the files from Step 8 (`failures.jsonl` only for L3), and `metrics.json` has the headline metrics named in `03_metrics.md`.
3. The two L3 runs differ only in `seed`, so `compare` must refuse with a message naming `seed`. To see the success path, copy `dryrun_l3.yaml`, change exactly one slot name to another registered one, and run it.
4. The last command (test split) must print the refusal and exit non-zero.
5. `dryrun_l2.yaml` and `dryrun_l3.yaml` use `source: golden` with `golden_path: data/golden.jsonl` (change the path if the validated file lives elsewhere). `dryrun_l1.yaml` uses `source: scifact_claims`, `split: dev`.
6. Golden loader check: the number of examples the loader returns for `dev` plus `test` must equal the accepted main-pool count in the golden `stats` output (89 at the time of writing). If it differs, stop and report.

Optional paid check (only when the user says so): one real call to the judge with `judge: true` on a dry-run L2 config with `--limit 2`, to confirm the `DeepEvalBaseLLM` wrapper returns scores.

## Output

Harness code in `src/rageval/`, configs in `configs/`, and the locked `docs/CONTRACTS.md`.

## Commit

Commit once, when everything above passes, with message `task 05: evaluation harness`.

## Docs to update

Only `docs/STATUS.md`: set task 5 to `done` and point to `docs/CONTRACTS.md`. Do not edit `docs/DECISIONS.md`.

## STOP

Do not start task 6, 7 or 8. Do not write real baseline components. End with the final report format from `AGENTS.md`.
