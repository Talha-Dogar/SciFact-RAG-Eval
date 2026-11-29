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
| 5 | Evaluation harness and component slots, lock `docs/CONTRACTS.md` | 3, 4 | no | todo | harness code and `docs/CONTRACTS.md` (expected) |
| 6 | Golden dataset creation and human validation | 2, 3 | yes | in progress (code complete, awaiting user runs) | `data/golden/golden.jsonl` |
| 7 | Baseline retriever and L1 eval | 2, 5 | no | todo | `docs/findings/baseline.md`, L1 section (expected) |
| 8 | Baseline generator and L2 eval with gold context | 5, 6 | no | todo | `docs/findings/baseline.md`, L2 section (expected) |
| 9 | Baseline pipeline assembly, L3 run, then freeze with tag `baseline-v1` | 7, 8 | yes | todo | `docs/findings/baseline.md`, L3 section (expected) |
| 10 | Variant runs, one row per variant, each changing one slot | 9 | no | todo | `docs/findings/10_V<n>.md` per variant (rows added after task 4) |
| 11 | Compare and analyze | 9, 10 | no | todo | `docs/findings/11_analysis.md` (expected) |
| 12 | Final report | all findings | no | todo | `docs/report.md` (expected) |
| 13 | NEI validation | 6 | no | todo | `data/golden/nei_check.jsonl` (expected) |

## Parallel work
- Task 6 can start as soon as task 3 is `approved`.
- Tasks 7 and 8 are independent of each other.
- Variants in task 10 can run in parallel against the frozen baseline.
