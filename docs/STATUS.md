# STATUS

Progress board. Read it at the start of every session. Task specs live in `tasks/`. Full detail for any task lives in its output file, not here.

## Rules
- Start a task only when every task it depends on is `done`, or `approved` if that task has a gate.
- Gated tasks (3, 4, 6, 9) finish as `done`. Only the user changes them to `approved`. Never set `approved` yourself.
- When you finish a task, change only your own row: set State to `done` and replace the Output pointer with the actual path of the file or `runs/` folder.
- If you stop on a question, set State to `blocked` and describe the question in your final report.
- Do not edit any other row, the task order, or the dependencies.

## States
`todo` → `in_progress` → `done` → `approved` (gated tasks only). `blocked` can replace any state.

## Board
| # | Task | Depends on | Gate | State | Output pointer |
|---|---|---|---|---|---|
| 1 | Environment setup, with one DeepSeek / `deepeval` spike call | none | no | done | none (commands verified by the user) |
| 2 | Dataset load and check | 1 | no | done | `docs/findings/02_dataset.md` |
| 3 | Metrics list and golden-set requirements | 2 | yes | done | `docs/decisions/03_metrics.md` (expected) |
| 4 | Variant plan: candidates, one slot changed each, success criteria, variant cap | 3 | yes | todo | `docs/decisions/04_variants.md` (expected) |
| 5 | Evaluation harness and component slots, lock `docs/CONTRACTS.md` | 3, 4 | no | done | `docs/CONTRACTS.md` |
| 6 | Golden dataset creation and human validation | 2, 3 | yes | done | `dataset_analysis/golden/golden.jsonl` |
| 7 | Baseline retriever and L1 eval | 2, 5 | no | done | `docs/findings/baseline.md`, L1 section (expected) |
| 8 | Baseline generator and L2 eval with gold context | 5, 6 | no | done | `docs/findings/baseline.md`, L2 section (expected) |
| 9 | Baseline pipeline assembly, L3 run, then freeze with tag `baseline-v1` | 7, 8 | yes | approved | `docs/findings/baseline.md`, L3 section (expected) |
| 10 | Variant runs, one row per variant, each changing one slot (V3, V5) | 9 | no | done | `docs/findings/10_V3.md` (`runs/20261201-233119_l3_V3_10d87aa6`), `docs/findings/10_V5.md` (`runs/20261202-120227_l3_V5_cf94156e`) |
| 11 | Compare and analyze | 9, 10 | no | done | `docs/findings/11_analysis.md` |
| 12 | Final report | all findings | no | done | `docs/report.md` |
| 13 | NEI validation | 6 | no | done | `data/golden/nei_check.jsonl` |
| 14 | Contextual relevancy spot-check | 9 | no | done | `docs/findings/14_cr_spotcheck.md` |

## Parallel work
- Task 6 can start as soon as task 3 is `approved`.
- Tasks 7 and 8 are independent of each other.
- Variants in task 10 can run in parallel against the frozen baseline.
