# Task 09: Baseline pipeline assembly, L3 run, and freeze

Type: Execution, with a user approval gate. Depends on: tasks 7 and 8 (done). Read order: `AGENTS.md`, `docs/STATUS.md`, this file.

## Goal

Assemble the baseline pipeline from the components built in tasks 7 and 8, run the L3 end-to-end evaluation on the golden `dev` partition, and freeze the result as the reference every variant is compared against.

L3 answers: what does a real user get, and which component caused each failure? The generator now receives retrieved context instead of gold context, so the gap to the L2 result is the cost of retrieval.

This task writes no code. It adds one config, one findings section, and a git tag.

## Read first (source of truth, do not restate their content)

- `docs/decisions/03_metrics.md`: the L3 metric list. Use exactly the names it lists for L3. Add none.
- `docs/decisions/04_variants.md`: the baseline definition (everything a variant must match: golden dev set, prompts, generator, judge, seed, `repeats: 1`, K = 5) and the paired-comparison rule.
- `docs/CONTRACTS.md` (locked): slot protocols, the config schema, the JSONL fields, and how the number of documents passed to the generator is set.
- `configs/` from tasks 7 and 8: copy the slot names and params for the retriever slots and the generation slots from there. Do not invent names.
- `docs/findings/baseline.md`: the L1 and L2 sections already written.

## Prerequisites (the user confirms before starting; the agent only checks they hold)

1. Tasks 7 and 8 are marked `done` in `docs/STATUS.md`, and their sections exist in `docs/findings/baseline.md`.
2. The retriever returns k = 20 documents (task 7 decision), and the baseline generator context is the top 5 (`04_variants.md`, V4 baseline). `CONTRACTS.md` must say which config parameter makes that cut, because V4 will change it. If no such parameter exists, **stop and ask**. Do not edit the runner.
3. The Chroma index from task 7 exists under `data/`. If it is missing, the run may rebuild it once; do not rebuild it a second time.
4. `configs/pricing.yaml` has prices for both models. If empty, the run still works with `cost_usd: null`; do not invent prices.
5. Task 05b (harness amendment) is `done`, so the config field `judge_metrics` is supported, and `docs/decisions/03_metrics.md` has been updated so contextual relevancy is no longer an every-example L3 metric. If either is not true, stop and ask.

## Files you may touch

All paths are relative to the project root.

- `configs/l3_baseline.yaml` (new)
- `docs/findings/baseline.md` (Part B: add the `## Baseline config` section at the top, and append the `## L3 end to end (task 9)` section)
- `docs/STATUS.md`

If the harness cannot do something this task needs, **stop and ask**. Do not edit `runner.py`, `registry.py`, `slots.py`, `schemas.py`, `metrics/*`, `attribution.py`, any component module, any prompt, or `docs/DECISIONS.md` and `docs/CONTRACTS.md`.

## Part A: Assemble the config

Create `configs/l3_baseline.yaml`:

```yaml
name: l3_baseline
level: l3
source: golden
split: dev
golden_path: <same path as l2_baseline.yaml>
slots:
  chunker:           <as in the task 7 config>
  embedder:          <as in the task 7 config>
  retriever:         <as in the task 7 config, k: 20>
  reranker:          <passthrough, as in the task 7 config>
  context_formatter: <as in l2_baseline.yaml>
  prompt:            <as in l2_baseline.yaml>
  generator:         <as in l2_baseline.yaml>
context_k: 5           # use the parameter name and location CONTRACTS.md defines
metrics: [...]         # exactly the L3 metric names listed in 03_metrics.md
judge: true
judge_metrics: [faithfulness, answer_relevancy]   # contextual relevancy is not run on dev (spot-check on 8 dev examples only, task 14)
repeats: 1
seed: 42               # same seed as l2_baseline.yaml
trace: true
```

Rules:

- Every slot value is copied from the earlier configs. The only new values are `level: l3` and the context cut. If a copied value would have to change, stop and ask.
- The config must load through the config loader and build every slot through the registry without error. Confirm with the loader only, before any paid run.

### Tracing

Follow the shared-project rule from task 7: all levels log to the single project named by `LANGCHAIN_PROJECT`. For L3 the root span is `l3.query` (metadata: `query_id`, `split`, `config_hash`, `level`). Inner spans should show, in order: the retrieval spans from task 7 (`dense.embed_query`, `dense.vector_search`, `dense.aggregate_max`), then `format_context`, `generate`, `parse_output`, `metrics`. If any of these is missing in LangSmith, report it; do not edit components to add it.

## Verification (run by the user, not the agent)

The agent only runs ruff, format check and mypy if it wrote code (it should not have). Paid calls happen only in commands 2 and 3.

```powershell
# 1. Config loads and all slots build (no LLM call, no trace)
uv run rageval run --config configs/l3_baseline.yaml --limit 1 --no-trace

# 2. Judged smoke, 2 examples (checks the judge wrapper and the retrieval to generation wiring)
uv run rageval run --config configs/l3_baseline.yaml --limit 2

# 3. Full dev run, judge on
uv run rageval run --config configs/l3_baseline.yaml
```

Command 1 is allowed to make the single paid call only if the harness requires it; if it would, use `--limit 1` and say so in the report.

Expected from the full run:

1. Run folder has `config.yaml`, `env.json`, `retrieval.jsonl`, `generations.jsonl`, `scores.jsonl`, `failures.jsonl`, `metrics.json`, `latency.json`, `report.md`.
2. The example count equals the L2 baseline run's count, and the `query_id` set is identical. Variants are compared paired against this run, so a mismatch must be reported and not fixed.
3. Each generation's context contains exactly the top 5 retrieved doc IDs from `retrieval.jsonl`. Spot-check three.
4. `metrics.json` has the L3 metrics named in `03_metrics.md`, the confusion matrix with per-class counts, and the failure breakdown by cause. The failure counts sum to the number of examples that are not `none`.
5. `latency.json` has per-query tokens, wall-clock time, and cost (`"pricing": "missing"` only if `pricing.yaml` is empty).
6. In LangSmith there is one trace per example under the shared project, root `l3.query`.
7. Judged metrics (faithfulness, answer relevancy) have values, or `null` with a message in `judge_errors`. Contextual relevancy is absent from `metrics.json`; if it appears, the `judge_metrics` setting was not honored, so stop and report. If every judge call errored, stop and report.
8. Do not run `--split test`. It must stay refused.

## Part B: Findings (separate session, after the user has run command 3)

The user gives the agent the full-run folder path. The agent reads only `metrics.json`, `latency.json` and `report.md` from that folder, and edits `docs/findings/baseline.md` in two places:

```markdown
## Baseline config
Exact component per slot (copied from configs/l3_baseline.yaml), config file path, frozen git tag `baseline-v1`.
```

(placed under the `# Baseline` title, above the L1 section), and:

```markdown
## L3 end to end (task 9)
Run folder path, example count with per-class counts, key metrics (verdict macro-F1, verdict accuracy, citation precision/recall/validity, abstention, faithfulness, answer relevancy), failure breakdown by cause, latency p50 and cost per query, gap to L2, approval note.
```

- Numbers are copied from `metrics.json`, `latency.json` and `report.md`, not recomputed.
- Write the per-class count beside every percentage (one example moves a class score by about 4 points). State that the golden dev set is balanced, which differs from the natural class ratio.
- "Gap to L2" is the difference in verdict macro-F1 between this run and the L2 run recorded in the L2 section. Report the numbers only; do not explain the cause.
- "Main weaknesses" are limited to what the files show (the largest failure causes, a verdict class with low recall). No speculation and no suggested fixes; diagnosis is task 11.
- Leave the approval note as `Approval: pending`. Keep the section to about 20 lines. Do not edit other sections.

## Approval gate (the user decides)

The user reads the L3 section and the run's `report.md`, then replies in the session with either `approved` or the reason it is not.

- **Not approved:** the agent stops. Any change to the baseline (prompt, generator, retriever, context size) is a user decision made outside this task, followed by a new run of this task. The agent never tunes the baseline after seeing the numbers.
- **Approved:** go to Part C.

## Part C: Freeze (only after the user writes `approved`)

1. Set the approval note in the L3 section to `Approval: approved <date>`.
2. Report the full-run folder path. The L3 run folder is now the reference run for all variants: variants must run the same golden dev queries, the same seed, and the same judge.

The agent performs no git operations in this task. The user commits and creates the `baseline-v1` tag manually.

From this point the baseline config, prompts, golden file and component code that the baseline uses must not change. A fix to any of them is a new baseline and needs a new decision.

## Acceptance checklist

- [ ] `configs/l3_baseline.yaml` loads, and every slot value is copied from the task 7 and task 8 configs (only `level` and the context cut are new).
- [ ] The L3 metrics list matches `03_metrics.md` exactly.
- [ ] The full run's example count and `query_id` set match the L2 baseline run.
- [ ] Each generation's context matches the top 5 of its retrieval record.
- [ ] `docs/findings/baseline.md` has the `Baseline config` section and the L3 section, with numbers copied from the run files.
- [ ] The approval note says `approved` only after the user wrote `approved` in the session.
- [ ] No git commands were run by the agent.
- [ ] No code, prompt, component, or decision file was edited.

## Docs to update

Only `docs/STATUS.md`: set task 9 to `done` after the user writes `approved`, with pointers to the run folder and `docs/findings/baseline.md`. Before approval, set it to `awaiting approval`.

## STOP

Do not start task 10. Do not create variant configs. End with the final report format from `AGENTS.md`.
