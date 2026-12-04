# Task 11: Compare and analyze

Type: Analysis (no code, no paid calls). Depends on: tasks 9, 10 (V3 and V5 done, per decision D11) and 14. Read order: `AGENTS.md`, `docs/STATUS.md`, this file.

## Goal

Turn the baseline and the two variant findings (V3 and V5) into one cross-variant comparison and a diagnosis of where the pipeline loses, so the user can decide what to do next (a combined run, a final test run, or neither).

The agent reports and organizes. The user decides. This task creates no new measurements.

## Read first (only these)

- `docs/findings/baseline.md`: baseline config, L1, L2 and L3 sections, failure breakdown, gap to L2.
- `docs/findings/10_V3.md` and `docs/findings/10_V5.md`: one per variant run under D11, each with its decision.
- `docs/findings/14_cr_spotcheck.md`: the contextual relevancy spot-check.
- `docs/decisions/04_variants.md`: hypotheses, guardrails, and the adopt rule.
- `docs/decisions/03_metrics.md`: metric definitions.
- The run folders named in those findings: `metrics.json`, `latency.json`, `report.md` and `failures.jsonl`.

If `10_V3.md` or `10_V5.md` is missing, stop and ask. Do not analyze a partial set. V1, V2 and V4 were not run (D11); list them once, in the summary table note, as not run, and do not analyze them.

## Rules

- No new runs, no paid LLM calls, no code, no config changes, no edits to any existing findings or decision file. Do not touch the test split or the golden `test` partition.
- Copy numbers from the findings files and run files. Do not recompute metrics, CIs, or adopt decisions. The decisions in the `10_V<n>.md` files stand exactly as written.
- Keep observations and interpretations apart. An observation is a number or a count that a file shows. An interpretation is a reason for it. Label every interpretation "Interpretation (not tested)" and say what evidence in the files supports it. Do not present an interpretation as a finding.
- Citing examples is allowed. Use `failures.jsonl` and `scores.jsonl` to name specific `query_id`s that illustrate a failure cause, and say how many other examples show the same pattern.
- Do not rank variants by any metric other than the primary one (L3 verdict macro-F1) and the decision from the adopt rule. Secondary metrics are shown, not decisive.
- Do not loosen, reinterpret, or add statistical tests. An inconclusive result stays inconclusive.
- No git operations. The user commits manually.

## Files you may touch

- `docs/findings/11_analysis.md` (new)
- `docs/STATUS.md`

## Output: `docs/findings/11_analysis.md`

About two pages, in this order:

```markdown
# Cross-variant analysis

## Summary table
One row per variant run (V3 and V5): slot changed, macro-F1 delta, 95% CI, guardrail status, decision (Adopted / Rejected / Inconclusive), p50 latency and cost per query vs baseline. Baseline row first, with its own macro-F1 and example count with per-class counts.

## Where the baseline loses
Observations only: baseline L3 failure breakdown by cause (counts), the L1 recall numbers, the L2 vs L3 macro-F1 gap, abstention and citation results. State which cause dominates and how many of the failing examples it covers.

## Hypotheses vs results
For each variant: the hypothesis and expected failure-cause shift (copied from 04_variants.md), the observed shift in failure-cause counts, and whether the observed shift matches the expectation (matched / not matched / no change), regardless of the adopt decision.

## Per-class effects
Where the files show it: which verdict classes changed for each variant, with the per-class count beside each percentage.

## Contextual relevancy spot-check
The 8 per-example scores from the spot-check, and what they show about retrieval noise next to the baseline failure causes. Observations first, then any interpretation, labelled.

## Interpretation (not tested)
Labelled paragraphs, each tied to the evidence for it. Allowed: why a variant plausibly did or did not help, which failure cause is the largest remaining opportunity.

## Caveats
Small dev set (counts, one example moves a class score by about 4 points), two variants each compared once at 95% (some false positives or negatives are expected); V3 is a sensitivity test with a weaker model, so a negative result is the expected outcome, not a failure, judge model differs from the generator, repeats = 1 (no run-to-run variance measured), golden set is balanced and differs from the natural class ratio.

## Options for the user
A numbered list of choices the findings support, each with the files that justify it. Options may include: a single `V-combo` confirmation run combining only adopted variants (allowed by 04_variants.md after this task, labelled as confirmation, not a new hypothesis); a final run on the held-out golden `test` partition (needs its own decision and spec); stopping here. If no variant was adopted, say so and list the options that remain. Do not recommend one option as the answer.
```

## Verification

No commands. The user reads the file and checks that:

1. The summary table's numbers match the `10_V<n>.md` files.
2. Every interpretation is labelled and tied to evidence.
3. No new metric, test, or run appears.

## Acceptance checklist

- [ ] Both variant findings (V3, V5) and the spot-check were read, and the table has one row per variant plus the baseline.
- [ ] Every number is copied from a findings or run file, and adopt decisions are unchanged.
- [ ] Observations and interpretations are separated, and interpretations are labelled.
- [ ] The "Options for the user" section lists choices without picking one.
- [ ] No file other than `docs/findings/11_analysis.md` and `docs/STATUS.md` changed. No code, runs, or git commands.

## Approval gate (the user decides)

The user reads `11_analysis.md` and replies `approved` or lists corrections. A `V-combo` run or a final test run is a separate task that needs its own decision and spec. Task 12 starts only after `approved`.

## Docs to update

Only `docs/STATUS.md`: task 11 `awaiting approval`, then `done` after the user writes `approved`, with a pointer to the findings file.

## STOP

Do not start task 12, a `V-combo` run, or any other run. End with the final report format from `AGENTS.md`.
