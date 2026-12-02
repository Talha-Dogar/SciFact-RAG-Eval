# Task 05b: Harness amendment (per-metric judge selection and example ID lists)

Type: Execution. Depends on: task 5 (done and locked). Must be done before tasks 9, 10 and 14. Read order: `AGENTS.md`, `docs/STATUS.md`, this file.

## Goal

Add two small, backward-compatible features to the evaluation harness:

1. Choose which `deepeval` judged metrics run, instead of the single `judge: true` switch.
2. Run only the examples named in a file of `query_id`s, instead of the first N.

Reason (one line for `docs/DECISIONS.md`, written by the user): contextual relevancy is the biggest judge-call consumer, so it is dropped from the full dev run and spot-checked on a small fixed dev sample.

Existing configs (tasks 7 and 8) must behave exactly as before.

## Read first

- `docs/CONTRACTS.md` (locked): config schema, JSONL fields, CLI. This task is authorized to amend it, and only as listed below.
- `docs/STRUCTURE.md` and the task 5 code: find the actual module names for the config schema, the runner, and the CLI.
- `docs/decisions/03_metrics.md`: the judged metric names, and the change the user made (contextual relevancy becomes a spot-check on a fixed dev sample, task 14).

## Files you may touch

At the start, list the exact files you plan to edit (config schema module, runner module, CLI module, the metrics module that dispatches judged metrics) and **stop and ask for confirmation if more than those four are needed**.

- `docs/CONTRACTS.md` (amend only the sections named below)
- `docs/STRUCTURE.md` (only if a module is added)
- `docs/STATUS.md`

No test files, no new dependencies, no change to metric definitions or to any prompt, component, or golden file.

## Change 1: `judge_metrics`

- New optional config field `judge_metrics: list[str]`. Allowed values are exactly the judged metric names registered by the harness (faithfulness, answer relevancy, contextual relevancy), validated at config load. An unknown name is a config error that names the allowed values.
- Meaning: only the listed judged metrics run. Metrics not listed are not computed, not logged, and absent from `metrics.json` and `scores.jsonl` (no `null` placeholders).
- Default when the field is absent: every judged metric that applies to the level, as today. `judge: false` still disables all judged metrics, and `judge_metrics` is then ignored.
- `judge_metrics` is part of the config hash.
- A metric that does not apply to the level (for example contextual relevancy at L2) in `judge_metrics` is a config error.

## Change 2: example ID list

- New optional config field `example_ids_file: str`, a path to a text file with one `query_id` per line (blank lines and lines starting with `#` ignored).
- CLI: no new flag is required; the config field is enough. If a CLI flag already exists for `--limit`, the two are mutually exclusive: using both is an error.
- Behavior: run exactly the listed examples, in the order listed. Every ID must exist in the loaded split and must be an accepted main-pool example; otherwise stop with an error that lists the unknown IDs. Do not silently skip any.
- The file's path and SHA-256 are recorded in `env.json`, and the field is part of the config hash.

## Test partition guard

The harness refuses the golden `test` partition today. Keep that refusal, with one narrow exception: the partition may run only when the config sets both `example_ids_file` and `allow_test: true`. Without both, the refusal stays unchanged, and `--limit` alone must never run it. Both fields are recorded in the config hash. Report this design in the final report, so the user can approve or change it before any task runs the test partition (none is planned yet).

## Verification (run by the user; no paid LLM call is needed)

```powershell
# 1. Existing configs still load and hash as before
uv run rageval run --config configs/l2_baseline.yaml --limit 1 --no-trace

# 2. Bad judge_metrics value is rejected (use a temporary copy of a config with judge_metrics: [nonsense])
uv run rageval run --config <temp config> --limit 1 --no-trace

# 3. ID file is honored (use a temporary 2-line ID file with dev IDs, judge off)
uv run rageval run --config <temp config with example_ids_file> --no-trace

# 4. Test partition is still refused without both fields
uv run rageval run --config <temp config with split: test and only --limit> --no-trace
```

Expected: (1) runs as before with an unchanged config hash; (2) a clear config error listing allowed names; (3) exactly the two listed examples run, in order; (4) refused with the existing message. If command 3 or 1 would make a paid call, set `judge: false` in the temporary config. Remove the temporary files afterwards.

## Acceptance checklist

- [ ] Configs from tasks 7 and 8 load and run unchanged, with identical config hashes.
- [ ] `judge_metrics` is validated, listed metrics only are computed, others are absent from outputs.
- [ ] `example_ids_file` runs exactly the listed IDs in order, and rejects unknown IDs.
- [ ] The test partition runs only with both `example_ids_file` and `allow_test: true`.
- [ ] `docs/CONTRACTS.md` documents the three new config fields, nothing else changed.
- [ ] `ruff check`, `ruff format --check` and `mypy` pass.
- [ ] No git commands were run. The user commits manually.

## Docs to update

`docs/STATUS.md` (task 05b `done`, pointer to the amended `CONTRACTS.md` sections). Do not edit `docs/DECISIONS.md`.

## STOP

Do not start task 9. End with the final report format from `AGENTS.md`, and list the test-guard design under Open questions for the user to approve.
