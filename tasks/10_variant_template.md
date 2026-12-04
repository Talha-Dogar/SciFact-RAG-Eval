# Task 10: Variant run template (one instance per variant, V1 to V5)

Type: Execution. Depends on: task 9 (baseline approved by the user). Read order: `AGENTS.md`, `docs/STATUS.md`, this file, then the instance block for the variant you were given.

This file is written once. For each variant the user starts one session and names the variant ID (for example "do V2"). The agent works only from the generic sections plus that variant's instance block at the bottom.

## Goal

Run one variant of the frozen baseline on the golden dev set, compare it to the baseline run on the same queries, and record the result and the adopt decision exactly as defined in `docs/decisions/04_variants.md`.

A variant changes exactly one component slot. The result is a finding, not a tuning loop: an inconclusive or negative result is a valid outcome.

## Read first (source of truth, do not restate their content)

- `docs/decisions/04_variants.md`: variant definitions, primary metric, guardrails, the adopt rule, and the small-sample caveat.
- `docs/decisions/03_metrics.md`: metric definitions.
- `docs/findings/baseline.md`: the baseline config, the L3 run folder path (the reference run), and the baseline numbers.
- `docs/CONTRACTS.md` (locked): slot protocols, config schema, registry rules, the `compare` command.
- `configs/l3_baseline.yaml`: the baseline config every variant is diffed against.

## Prerequisites (the user confirms; the agent only checks they hold)

1. Task 9 is `done` in `docs/STATUS.md` and the L3 section of `docs/findings/baseline.md` says `Approval: approved`.
2. The baseline code, prompts, golden file and `configs/l3_baseline.yaml` and `configs/l3_baseline_cr_spotcheck.yaml`  are unchanged since approval.
3. The baseline L3 run folder path is recorded in `docs/findings/baseline.md` and the folder exists under `runs/`.
4. `.env` and `configs/pricing.yaml` are set as in task 9.

If any of these does not hold, stop and ask.

## Rules

- One variant per session. Change exactly one slot (and only the params that slot needs). Every other value equals `configs/l3_baseline.yaml`: golden dev set, prompts, generator, judge, seed, `repeats: 1`, context size.
- The variant config is a copy of `configs/l3_baseline.yaml` with the one slot changed. Show the config diff in the findings file. If the diff contains anything else, fix it before the run.
- Run the same golden dev queries as the baseline. The `query_id` set must be identical, because the comparison is paired.
- One full run per variant. A run that fails for an infrastructure reason (network error, rate limit, crash) may be repeated with the identical config. Never change params, prompts, or code to improve a result after seeing it.
- Never run, tune on, or inspect the test split. Do not add variants, bundle variants, or run `V-combo`; those need a new decision after task 11.
- Do not edit `configs/l3_baseline.yaml`, `docs/findings/baseline.md`, `docs/DECISIONS.md`, `docs/CONTRACTS.md`, or harness files (`runner.py`, `registry.py`, `slots.py`, `schemas.py`, `metrics/*`, `attribution.py`). If the harness cannot do something this task needs, stop and ask.
- Do not rebuild or overwrite the baseline index or any baseline run folder. If the variant needs its own index (a different embedder), it must be written to a separate location; if the harness would overwrite the baseline index, stop and ask.
- No git operations. The user commits manually.

## Files you may touch

All paths are relative to the project root. The instance block lists the exact files for the variant. Always allowed:

- `configs/l3_<variant_id>.yaml` (new), for example `configs/l3_V2.yaml`
- `docs/findings/10_<variant_id>.md` (new)
- `docs/STATUS.md`
- `docs/STRUCTURE.md`, only if the variant adds a new module that the structure file does not yet list

Registering a new component may need a change to a registration file that is not listed; if so, stop and ask.

## Part A: Build the variant

1. Read the instance block. If it needs a new component, write it as one module registered under the slot named in the block, with a params schema, following the pattern of the existing components. If it needs no new component, skip to step 3.
2. Run `uv run ruff check src`, `uv run ruff format --check src`, `uv run mypy src`. They must pass for the code you wrote.
3. Create `configs/l3_<variant_id>.yaml` as a copy of `configs/l3_baseline.yaml` with `name` changed and only the instance block's slot changed. Load it through the config loader and build every slot through the registry without a paid call.
4. Print the diff between the two configs and confirm it shows only the intended change.

## Verification (run by the user, not the agent)

```powershell
# 1. Config loads and all slots build (no LLM call, no trace)
uv run rageval run --config configs/l3_<variant_id>.yaml --limit 1 --no-trace

# 2. Judged smoke, 2 examples
uv run rageval run --config configs/l3_<variant_id>.yaml --limit 2

# 3. Full dev run, judge on
uv run rageval run --config configs/l3_<variant_id>.yaml

# 4. Paired comparison against the baseline run (command and flags as defined in CONTRACTS.md)
uv run rageval compare <baseline_run_folder> <variant_run_folder>
```

Expected:

1. The full run folder has the same files as the baseline L3 run.
2. The example count and the `query_id` set equal the baseline run's. If they differ, stop and report; do not fix.
3. For command 4: the paired delta in verdict macro-F1 with a 95% CI from a paired bootstrap using 10,000 resamples of queries with replacement and a fixed seed, as specified in `04_variants.md`. If `compare` uses a different number of resamples, a different seed policy, or a different metric, stop and ask. Do not compute the CI by hand.
4. The compare output also shows secondary metrics, the guardrail metrics, and the failure-cause counts for both runs.
5. Do not run `--split test`. It must stay refused.

## Part B: Findings (separate session, after the user has run commands 3 and 4)

The user gives the agent the variant run folder path and the compare output. Write `docs/findings/10_<variant_id>.md` using only the run files and the compare output. Numbers are copied, not recomputed. Contents, in this order (the list is the one fixed in `04_variants.md`):

```markdown
# <variant_id>: <slot> change

## Single change
Slot, baseline value, variant value, hypothesis (copied from 04_variants.md).

## Config diff
The diff against configs/l3_baseline.yaml.

## Primary metric
L3 verdict macro-F1: baseline, variant, delta, 95% CI (paired bootstrap). Example count with per-class counts.

## Secondary metrics
deepeval faithfulness, citation precision, citation recall, citation validity, abstention (baseline vs variant). Reported, not decisive.

## Guardrails
For each of the three guardrails in 04_variants.md: baseline, variant, change, pass or breach.

## Failure causes vs baseline
Count per cause, baseline vs variant, and the shift the hypothesis expected (copied from 04_variants.md).

## Latency and cost
p50 latency and cost per query, baseline vs variant.

## Decision
Adopted, Rejected, or Inconclusive, with the rule step that decided it.
```

Rules for this file:

- The decision is applied mechanically from the adopt rule in `04_variants.md`: **Adopted** if delta > 0, the CI excludes zero, and no guardrail is breached. **Rejected** if delta < 0 with the CI excluding zero, or a guardrail is breached. **Inconclusive** if the CI includes zero ("no reliable difference"). Do not loosen the rule.
- Write the per-class count beside every percentage (one example moves a class score by about 4 points). State that the golden dev set is small, so wide CIs are expected, and that an inconclusive result is a valid finding.
- Guardrail wording in `04_variants.md` says "abstention accuracy", while `03_metrics.md` lists false and missed abstention rates. If `metrics.json` has no metric by the guardrail's name, stop and ask which metric or combination to use. Do not invent one.
- No speculation about causes, no suggested fixes, no comparison across variants. Cross-variant diagnosis is task 11.
- Keep it to about one page.

## Acceptance checklist

- [ ] The variant config differs from `configs/l3_baseline.yaml` in exactly one slot (plus that slot's params).
- [ ] Any new component is registered, validated by its params schema, and passes ruff, format check and mypy.
- [ ] The run's example count and `query_id` set match the baseline run.
- [ ] The compare output was produced by `rageval compare` and matches the bootstrap definition in `04_variants.md`.
- [ ] `docs/findings/10_<variant_id>.md` has every section above, with numbers copied from the run files and compare output.
- [ ] The decision follows the adopt rule with no loosening.
- [ ] No baseline file, harness file, decision file, or test split was touched. No git commands were run.

## Docs to update

Only `docs/STATUS.md`: set the task 10 line for this variant to `awaiting run` after Part A, and to `done` after Part B, with pointers to the variant run folder and the findings file. If several variant sessions run in parallel, update only your own variant's line to avoid overwriting others.

## STOP

Do not start another variant. Do not start task 11. End with the final report format from `AGENTS.md`.

---

# Instance blocks

Paste the block for the chosen variant to the agent together with this file. All variants use `configs/l3_<id>.yaml` and `docs/findings/10_<id>.md`. Module names below are proposals; confirm them against `docs/STRUCTURE.md` and the task 7 module names, and stop and ask if they differ.

## V1: Retrieval method

- Slot: `retriever`.
- Baseline: dense (`bge-small-en-v1.5`, Chroma, `max` aggregation, k = 20).
- Variant: hybrid dense + BM25 with RRF fusion, k = 20 returned, same `max` chunk-to-doc aggregation for the dense part.
- Expected shift (from `04_variants.md`): fewer `retrieval_miss`.
- New component: `src/rageval/retrieval/hybrid.py`, registered under slot `retriever` as `hybrid_rrf`. It must reuse the baseline embedder and index; it adds only a BM25 index and the fusion step. RRF constant and BM25 library come from `docs/STACK.md` and `docs/DECISIONS.md`; if either is missing, stop and ask. Do not tune them.
- Config change: `retriever` only. `context_k` stays 5.

## V2: Reranker

- Slot: `reranker`.
- Baseline: `passthrough`.
- Variant: `cross-encoder/ms-marco-MiniLM-L-6-v2`, top 20 to top 5.
- Expected shift: fewer `ranking_loss`.
- New component: `src/rageval/retrieval/rerankers.py`, registered under slot `reranker` as `cross_encoder`, params `model_name` and `top_n` (5). Local model, no API calls. The retriever still returns 20.
- Config change: `reranker` only. `context_k` stays 5.

## V3: Embedding model

- Slot: `embedder`.
- Baseline: `BAAI/bge-small-en-v1.5`.
- Variant: `SmartComponents/bge-micro-v2`.
- Expected shift: more `retrieval_miss`.
- New component: none if the embedder slot already takes a model name param; otherwise add a registration in the existing embedder module. This variant needs its own Chroma index, built by the harness's `index.build` into a path that does not overwrite the baseline index.
- Config change: `embedder` only.

## V4: Top-K to generator

- Slot: `context_k` (the parameter that `CONTRACTS.md` defines for the number of documents passed to the generator).
- Baseline: 5.
- Variant: 3.
- Expected shift: fewer `unsupported_answer`, possibly more `retrieval_miss`.
- New component: none. Config only.
- Config change: `context_k: 3`. If `CONTRACTS.md` defines no such parameter, stop and ask.

## V5: Prompt

- Slot: `prompt`.
- Baseline: `rag_grounded_v1`.
- Variant: `rag_grounded_v2` (stricter abstention and citation rules).
- Expected shift: fewer `missed_abstention` and `citation_error`.
- New file: `prompts/rag_grounded_v2.txt`. The user supplies or approves the wording of the stricter rules before the run. Keep the placeholders (`{context}`, `{question}`), the output JSON schema, and the verdict definitions identical to v1; change only the abstention and citation rules. Render the template once with dummy values to confirm it does not raise.
- Config change: `prompt` only.
