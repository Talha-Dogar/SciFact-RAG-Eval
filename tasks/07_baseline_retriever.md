# Task 07: Baseline retriever and L1 eval

Type: Execution. Depends on: tasks 2 and 5 (done). Read order: `AGENTS.md`, `docs/STATUS.md`, this file.

## Goal
Implement the baseline retriever slots (`chunker`, `embedder`, `retriever`, `reranker`) as real registered components, run the L1 eval on the dev split through the task 5 harness, and record the headline numbers in `docs/findings/baseline.md`. Each query's retrieval path must be readable in LangSmith with clear run names.

This task builds no generator, prompt or formatter, and makes no LLM calls. Embeddings and reranking are local.

## Read first (source of truth, do not restate their content)
- `docs/CONTRACTS.md` (locked at task 5): schemas, slot protocols, config schema, run folder layout. Use its names exactly: `RetrievedDoc` (`doc_id`, `score`, `rank` 1-based, `text`), `RetrievalRecord`, `ScoreRecord`, `GoldEvidence.document_id`. Do not use or add `matched_chunk_ids` or any field not listed there.
- `docs/decisions/03_metrics.md`: the L1 metrics and K values. `docs/decisions/04_variants.md`: which slots variants change. `docs/DECISIONS.md`, `docs/STACK.md`, `docs/STRUCTURE.md`.
- The golden file's own `stats` output: the count of accepted main-pool examples in the `dev` partition, and how many of them have empty `gold_evidence` (unanswerable). Those counts are the expected scored and excluded numbers for this task. Do not take counts from `docs/findings/02_dataset.md`; that file describes the raw SciFact claims, which L1 does not use.
- The existing `components/dryrun.py`: copy how it registers components and how the registry finds them. Do not change that mechanism.

## Scope
- L1 only. `source: golden`, `split: dev`: the `dev` partition of the golden set. The loader (task 5 Step 4) keeps only `pool == "main"` and `status == "accepted"` records and then filters by `split`. Relevant documents are the `GoldEvidence.document_id` values. Examples with no gold evidence (unanswerable) are excluded from L1 metrics by the harness and reported as an excluded count. The `scifact_claims` loader is not used in this task.
- Slots required at L1: `chunker`, `embedder`, `retriever`, `reranker`. Any other slot in the config is an error.
- Never run, tune on, or inspect the test split.

## Baseline slot choices
Neither `docs/DECISIONS.md` nor `docs/STACK.md` names an embedder or a `k`, so this spec fixes them. Use exactly the values below and do not substitute others. The user records them in `docs/DECISIONS.md`; you do not edit that file.

| Slot | Registry name | Behaviour |
|---|---|---|
| chunker | `whole_doc` | One chunk per document (title plus abstract). Chunk id `<doc_id>::0`. Keeps `doc_id`. |
| embedder | `bge_small` | `BAAI/bge-small-en-v1.5` through `langchain-huggingface` `HuggingFaceEmbeddings`, normalized embeddings. |
| retriever | `dense` | Chroma (`langchain-chroma`), `k = 10`, top-`k` chunks, then chunk-to-document aggregation by `max` score inside the retriever. |
| reranker | `passthrough` | Registered in task 5. Do not re-register or edit it. |

Hybrid, BM25, sliding-window chunking, other embedders and cross-encoder reranking are task 10 variants. Do not build them.

## Files you may touch
Paths come from `docs/STRUCTURE.md`; if a path here conflicts with it, STRUCTURE.md wins, and if unsure, stop and ask.
- New component files under `src/rageval/components/` for the chunker, embedder, retriever and the index builder.
- `configs/l1_baseline.yaml` (new).
- `runner.py` and `tracing.py`: only to set the shared LangSmith project name and the per-level root span name, as the Tracing section says. No other changes.
- `docs/findings/baseline.md`, `docs/STATUS.md`.

Do not touch `schemas.py`, `slots.py`, `registry.py`, `config.py`, `metrics/*`, `dataset_analysis/*`, `docs/CONTRACTS.md` or `docs/DECISIONS.md`. If the work needs any of them, or a dependency missing from `pyproject.toml` (`chromadb`, `langchain-chroma`, `langchain-huggingface`, `sentence-transformers`), stop and ask. Do not run `uv add`.

## Steps
Run `uv run ruff check src`, `uv run ruff format --check src` and `uv run mypy src` after steps 4 and 8.

1. **Check the chunk type.** `slots.py` says the chunker returns "a list of chunks, each keeping `doc_id`". Find the chunk type in `slots.py` or `schemas.py`. If none exists, stop and ask. Do not invent a schema.

2. **Chunker `whole_doc`.** Register with `@register`. It exposes `params_schema` (an empty model is fine).

3. **Embedder `bge_small`.** Register it. `params_schema` holds the model name and normalize flag. Load the model once per process. Apply a query prefix only if the model card requires one, and put that decision in a one-line comment.

4. **Index builder (internal to `dense`).** Build lazily on first use, inside the retriever, not in the runner. Embed all 5183 corpus documents into a Chroma store persisted under `RAGEVAL_DATA_DIR` in a folder named by the hash of (chunker name and params, embedder name and params, corpus file hash). Reuse the folder when it exists. Never write inside `runs/`.

5. **Retriever `dense`.** Register it, matching the retriever protocol in `slots.py` (query and `k` in, ranked `RetrievedDoc` list out). `params_schema` has `k` (the config key used in `dryrun_l1.yaml`). Aggregate chunks to documents by `max` chunk score. Convert Chroma distance to a similarity so a higher score is better, and note the conversion in a comment. Rank is 1-based. `slots.py` defines only isolated protocols (`retrieve(query, k)` for the retriever, `embed(texts)` for the embedder), so the wiring between the retriever, its embedder, its chunker and the vector index lives entirely inside the `dense` implementation. Do not add wiring to `slots.py`, `registry.py` or the runner. Read how `components/dryrun.py` and the runner build slot instances. If the runner hands the built chunker and embedder to the retriever, use them. If it does not, have `dense` build them itself through the registry from its own `params_schema` (the chunker and embedder registry names and params), and then the retriever's params are the single source of truth for the index. In that case verify at construction that those names match the config's `chunker` and `embedder` slots, and raise a clear error on a mismatch so the config hash cannot describe a different pipeline than the one that ran. If neither option works without editing a locked file, stop and ask.

6. **Config.** Write `configs/l1_baseline.yaml` in the schema from task 5 Step 3: `level: l1`, `source: golden`, `golden_path` (the same path `configs/dryrun_l2.yaml` uses), `split: dev`, slots as in the table above, `metrics` as named in `03_metrics.md` for L1, `judge: false`, `repeats: 1`, `seed: 42`, `trace: true`. The baseline `k` is 10 (retrieval depth for L1). The Recall@K cutoffs come from `docs/decisions/03_metrics.md`; if its largest K is above 10, stop and ask.

7. **Tracing.** Follow the section below.

8. **Findings.** After the run, create `docs/findings/baseline.md` with the heading `# Baseline` if it does not exist, then append the `## L1 retrieval (task 7)` section: run folder path, the L1 headline metrics from `metrics.json`, scored versus excluded counts (from the golden `stats` and `metrics.json`), and main weaknesses. Weaknesses must come from the run's own output (for example, query ids with zero recall), not from guesses. Do not write the "Baseline config" section; task 9 owns it.

## Tracing (LangSmith)
Tracing is on by default for L1 and the runner enables it through `eval_trace_scope`. Do not use the `LANGCHAIN_TRACING_V2` environment variable.

**One project for all levels.** L1, L2 and L3 runs go to the same LangSmith project, taken from the `LANGCHAIN_PROJECT` setting in `settings.py`. Only run names tell the levels apart. This replaces the per-level project name `rageval-<level>` in `tasks/05_eval_harness.md` Step 7. Change `runner.py` or `tracing.py` so the project name comes from settings and not from `rageval-<level>`. If `docs/CONTRACTS.md` states the project name, or settings has no project field, stop and ask. Tasks 8 and 9 inherit this change.

**Ownership.** The runner already creates, per example, a root span with `query_id`, `split`, `config_hash`, `level` as metadata, and child spans `retrieve`, `rerank` and `metrics`. Do not create a second root or duplicate those stage spans inside components. Task 7 adds only the inner spans below, using `traceable` from `tracing.py`.

**Naming rule.** Run names are static strings. Per-query values live in metadata and tags, never in the name.

| Run name | Where | `run_type` | Records |
|---|---|---|---|
| `<level>.query` | runner root (`l1.query` here; `l2.query`, `l3.query` later) | chain | metadata `query_id`, `split`, `config_hash`, `level`; tag `level:l1` |
| `retrieve` | runner stage (exists) | chain | contains the three spans below |
| `dense.embed_query` | `@traceable` in the retriever | `embedding` | embedder name, latency; `HuggingFaceEmbeddings` is not auto-traced |
| `dense.vector_search` | `@traceable` in the retriever | `retriever` | `k`, returned chunk ids and scores; Chroma called outside a LangChain runnable is not auto-traced |
| `dense.aggregate_max` | `@traceable` in the retriever | `chain` | chunk count in, doc count out |
| `rerank` | runner stage (exists) | chain | no inner span for `passthrough` |
| `metrics` | runner stage (exists) | chain | exists |
| `index.build` | `@traceable` on the index builder | `chain` | chunker, embedder, corpus hash, chunk count; fires once per index folder |

If a span would be captured twice (automatically and by a decorator), keep one.

**Tracing audit (do first).** Read `runner.py` and `tracing.py` and find the project name and the root span name. Set the project name as above and the root span name to `<level>.query`, so the three levels stay distinguishable in one project. Change nothing else there, and list both edits in the report.

**Do not trace** model loading, config parsing or file I/O. Never put `.env` values or full abstract texts into span inputs; use doc ids and short titles. Save `langsmith_run_id` only through `ScoreRecord.langsmith_run_id`, which the runner already fills.

## Verification
The user runs these. The agent runs only the three lint and type commands.

```powershell
uv run rageval run --config configs/l1_baseline.yaml --limit 5
uv run rageval run --config configs/l1_baseline.yaml
uv run rageval run --config configs/l1_baseline.yaml --limit 5 --no-trace
```
(`split` comes from the config. Task 5 Step 8 lists no `--split` option, although its verification block uses one; if the CLI rejects it, rely on the config.)

Expected:
1. The first run prints a run folder under `runs/` with the L1 files from `CONTRACTS.md` (`retrieval.jsonl`, `scores.jsonl`, `metrics.json`, `latency.json`, `report.md`, `config.yaml`), with no `failures.jsonl`. No LLM call was made.
2. In the LangSmith project named by `LANGCHAIN_PROJECT`: five `l1.query` traces, each with the tree in the table (root, `retrieve` with the three `dense.*` children, `rerank`, `metrics`), and `index.build` once.
3. A second run reuses the index (no `index.build`).
4. The full run scores every accepted main-pool golden `dev` example that has gold evidence, and `metrics.json` reports the unanswerable ones as excluded. Both counts must match the golden `stats` output. If they differ, stop and report.
5. The `--no-trace` run sends nothing to LangSmith.
6. Unknown slot names fail with the valid names listed (harness behavior; do not change it).

## Acceptance checklist
- [ ] `whole_doc`, `bge_small` and `dense` are registered and expose `params_schema`; `l1_baseline.yaml` validates.
- [ ] Only the field names from `CONTRACTS.md` are used; no schema or slot changed.
- [ ] Chunk-to-document `max` aggregation implemented; `doc_id` preserved end to end.
- [ ] Index persisted under `RAGEVAL_DATA_DIR` and reused on a second run.
- [ ] Inner spans exist with the exact names above; no duplicate stage spans; ids only in metadata.
- [ ] No test split access, no test files, no new dependencies.
- [ ] `baseline.md` L1 section written; `STATUS.md` updated.
- [ ] `ruff check`, `ruff format --check` and `mypy` pass.

## Commit
Commit once, when everything above passes, with message `task 07: baseline retriever and L1 eval`.

## Docs to update
`docs/findings/baseline.md` (L1 section only) and `docs/STATUS.md` (task 7 `done`, pointer to the run folder). Do not edit `docs/DECISIONS.md`.

## STOP
Do not start task 8 or 9 and do not freeze the baseline. End with the final report format from `AGENTS.md`.
