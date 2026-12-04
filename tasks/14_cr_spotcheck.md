# Task 14: Contextual relevancy spot-check on a fixed dev sample

Type: Execution, with a user step. Depends on: tasks 05b and 9 (baseline approved). Read order: `AGENTS.md`, `docs/STATUS.md`, this file.

## Goal

Measure `deepeval` contextual relevancy on 8 representative golden `dev` examples (2 per query type) using the frozen baseline pipeline. Contextual relevancy is a judged view of retrieval noise. It is not run on all dev examples because it makes the most judge calls per example; this spot-check replaces it.

This is a diagnostic on 8 examples, not a statistic. The report must say so. The baseline is run once for this check. The golden `test` partition is not touched.

## Read first

- `docs/decisions/03_metrics.md`: the contextual relevancy definition, and the note that it is a dev-sample spot-check.
- `docs/CONTRACTS.md`: the `judge_metrics` and `example_ids_file` fields added by task 05b.
- `configs/l3_baseline.yaml`: the frozen baseline.
- `docs/findings/baseline.md`: confirms the baseline is approved, and gives the baseline run folder (used to check that the contexts match).

## Prerequisites (the user confirms; the agent only checks they hold)

1. Task 05b is `done`.
2. `docs/DECISIONS.md` has the line stating that contextual relevancy runs only on this 8-example dev sample. If it is missing, stop and ask.
3. The user has written the sample file `configs/samples/dev_cr_sample.txt` (see below).
4. `.env` and `configs/pricing.yaml` are set as in task 9.

## The sample (the user's step)

The user picks 8 `query_id`s and writes them one per line to `configs/samples/dev_cr_sample.txt`: 2 per query type (`direct_factual`, `conversational`, `evidence_explanation`, `unanswerable`), all from the golden `dev` partition and all accepted main-pool examples. The user chooses them, so the agent needs no selection code. Representative means a spread of verdict classes within each type where the data allows.

The agent verifies, using read-only access to the golden file, that:

- All 8 IDs exist, are in the `dev` partition, and are accepted.
- Exactly 2 belong to each of the four query types.
- No two sampled IDs share a `source_claim_id`.

If any check fails, stop and report. Do not substitute IDs.

## Files you may touch

- `configs/l3_baseline_cr_spotcheck.yaml` (new)
- `docs/findings/14_cr_spotcheck.md` (new, Part B)
- `docs/STATUS.md`

Do not edit the baseline config, the sample file, any harness file, `docs/DECISIONS.md`, or `docs/findings/baseline.md`.

## Part A: Build the config

Copy `configs/l3_baseline.yaml` to `configs/l3_baseline_cr_spotcheck.yaml` and change only:

```yaml
name: l3_baseline_cr_spotcheck
example_ids_file: configs/samples/dev_cr_sample.txt
judge: true
judge_metrics: [contextual_relevancy]
```

The split stays `dev`. Every slot, `context_k`, `seed`, `repeats` and the generator are identical to the baseline. Print the diff and confirm it shows only these lines. Load the config through the loader without a paid call.

## Verification (run by the user, not the agent)

```powershell
# The spot-check run (8 generations plus 8 contextual relevancy judgments)
uv run rageval run --config configs/l3_baseline_cr_spotcheck.yaml
```

Expected:

1. The run folder has the usual L3 files, with exactly 8 examples in `query_id` order from the sample file.
2. `metrics.json` and `scores.jsonl` contain contextual relevancy and no other judged metric.
3. For each of the 8 examples, the retrieved doc IDs and the top 5 passed to the generator equal those in the baseline run's `retrieval.jsonl`. If they differ, stop and report.
4. `env.json` records the sample file path and hash.
5. Do not run `--split test`. It must stay refused.

## Part B: Findings (separate session, after the user has run the command)

The user gives the agent the run folder path. Write `docs/findings/14_cr_spotcheck.md` from `metrics.json`, `scores.jsonl` and `report.md` only, with numbers copied:

```markdown
# Contextual relevancy spot-check (dev sample)

## Setup
Run folder, config path, sample file path, 8 dev examples (2 per query type), baseline pipeline unchanged.

## Results
Contextual relevancy per example (query_id, query type, verdict class, score), mean per query type, overall mean.

## Caveat
8 of the dev examples; diagnostic only, not a statistic. The golden test partition was not used.
```

- Report each of the 8 scores individually, not only averages.
- No speculation about causes and no suggested changes. Keep it to about half a page.

## Acceptance checklist

- [ ] The sample file passes the three checks (8 dev IDs, 2 per query type, no shared `source_claim_id`).
- [ ] The config differs from `configs/l3_baseline.yaml` only in the four lines above.
- [ ] The run covers exactly the 8 sample examples and computes only contextual relevancy as a judged metric.
- [ ] Retrieved and context doc IDs match the baseline run for all 8 examples.
- [ ] The findings file has all three sections, with per-example scores copied from the run files.
- [ ] No harness, baseline, or decision file was touched. No git commands were run.

## Docs to update

Only `docs/STATUS.md`: task 14 `awaiting run` after Part A, `done` after Part B, with pointers to the run folder and the findings file.

## STOP

Do not rerun, expand the sample, or run any variant with contextual relevancy. End with the final report format from `AGENTS.md`.
