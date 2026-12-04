# Task 12: Final report

Type: Synthesis (no code, no paid calls). Depends on: all findings, with task 11 approved. Read order: `AGENTS.md`, `docs/STATUS.md`, this file.

## Goal

Write one self-contained report of the project: what was built, how it was evaluated, what the baseline and each variant achieved, and what the limits of the results are. A reader who has not seen the repository should be able to understand the results and trust their scope.

The report summarizes. It adds no new measurements, runs, or analysis beyond what the findings files already contain.

## Read first (only these)

- `docs/SPEC.md`: goal, the three evaluation levels, the dataset, non-goals.
- `docs/DECISIONS.md`: locked choices and the golden set validation notes.
- `docs/decisions/03_metrics.md` and `docs/decisions/04_variants.md`.
- `docs/findings/02_dataset.md`, `baseline.md`, `10_V3.md`, `10_V5.md`, `11_analysis.md`, `14_cr_spotcheck.md`.
- If a `docs/findings/13_*` file exists (a final test run or `V-combo`), read it and include it. If none exists, do not mention a test run beyond stating that the held-out partition was not used.
- The golden file's `stats` output and the `env.json` of the baseline run folder, for counts, versions and commit references.

If `docs/findings/11_analysis.md` is not marked approved in `docs/STATUS.md`, or any findings file above is missing, stop and ask.

## Rules

- Every number is copied from a findings file, run file, or `stats` output, and carries its source in the form `(source: findings/baseline.md)`. Do not recompute, round differently, or restate a number from memory.
- If a figure the report needs does not exist in the files, write "not measured". Do not estimate it.
- Keep the findings' labels: observations stay observations, and interpretations stay labelled "Interpretation (not tested)". Adopt decisions are copied from the `10_V<n>.md` files unchanged.
- Report inconclusive and negative results with the same prominence as positive ones.
- Do not run commands that call a model. Do not change any config, code, prompt, finding, or decision file. Do not touch the test split or the golden `test` partition.
- Link to other documents instead of restating long details. Do not copy whole findings sections.
- No git operations. The user commits manually.

## Files you may touch

- `docs/report.md` (new)
- `docs/STATUS.md`

## Output: `docs/report.md`

About three to four pages, in this order:

```markdown
# SciFact RAG evaluation: final report

## 1. Purpose and scope
What the system does (claim in, verdict plus citations out), the three levels (L1, L2, L3), and what the project is for (practising RAG evaluation). Non-goals from SPEC.md.

## 2. Dataset and golden set
SciFact corpus size, claim splits and label availability (the unlabeled test file is unused), the golden set: how it was built (LLM-drafted, human-validated, built from dev claims), counts per class and per query type from the stats output, the balanced class design and how it differs from the natural ratio, unanswerable validation, the dev / test partition by source_claim_id.

## 3. Metrics
The metrics per level in one table (names and one-line meaning, from 03_metrics.md), the tiers (deterministic vs LLM-judged with deepeval), the judge and generator models, and what is excluded and why. State that contextual relevancy was a spot-check on 8 dev examples.

## 4. Baseline
The exact baseline configuration per slot (from baseline.md), then the L1, L2 and L3 headline results, each with the example count and per-class counts. L3 failure breakdown by cause. The L2 to L3 gap.

## 5. Variants
One row per variant run (V3 and V5, per decision D11: single change, macro-F1 delta, 95% CI, guardrails, decision), then one short paragraph on the overall pattern, using only what 10_V<n>.md and 11_analysis.md state. State that V1, V2 and V4 were defined in 04_variants.md but not run, and why (D11).

## 6. Analysis
The main points of 11_analysis.md in about half a page: where the baseline loses, hypotheses vs results, the spot-check, and the labelled interpretations. Point to 11_analysis.md for detail.

## 7. Limitations
Small dev set and what one example moves; two variants each compared once, with V3 a sensitivity test using a weaker model; repeats = 1 (no run-to-run variance); LLM-drafted golden questions; judge differs from generator; balanced classes differ from the natural ratio; the golden test partition was not used (or how it was used, if a task 13 file exists); anything else the findings flag.

## 8. Conclusion and next steps
What the evidence supports (including "no reliable difference" where that was the result). Next steps are limited to the options listed in 11_analysis.md.

## 9. Reproducibility
The baseline tag `baseline-v1`, the config file per run, the run folder per run, the library and model versions and dataset hash from env.json, and the commands used (copied from the task specs).
```

## Verification

No commands. The user reads the report and checks that:

1. Every number has a source and matches it.
2. Inconclusive and negative variant results are reported plainly.
3. The limitations section covers everything the findings and the analysis flag.
4. The report reads without the repository open.

## Acceptance checklist

- [ ] All nine sections exist, in the order above.
- [ ] Every number is copied from a named source file, and missing figures say "not measured".
- [ ] Adopt decisions and interpretation labels are unchanged from the findings.
- [ ] No new run, metric, claim about a cause, or recommendation beyond 11_analysis.md.
- [ ] Only `docs/report.md` and `docs/STATUS.md` changed. No git commands were run.

## Approval gate (the user decides)

The user reads `docs/report.md` and replies `approved` or lists corrections. The agent applies corrections to the report only.

## Docs to update

Only `docs/STATUS.md`: task 12 `awaiting approval`, then `done` after the user writes `approved`, with a pointer to `docs/report.md`.

## STOP

Do not write `README.md` or start any other task. End with the final report format from `AGENTS.md`.
