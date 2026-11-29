# STRUCTURE.md

Where files live. Only a task spec may change this file. Create a file elsewhere only if the spec names the path.
Entries marked (planned) do not exist yet; task 05 fixes the exact module names and updates this file.

```text
AGENTS.md                      rules loaded every session
.env / .env.example            secrets (never committed) / template
pyproject.toml, uv.lock        dependencies, pinned
configs/                       (planned) YAML run configs, one per experiment
prompts/                       (planned) versioned prompt templates, hashed into runs
scripts/
  spike.py                     task 01 one-off DeepSeek / deepeval check
docs/
  SPEC.md, DECISIONS.md        goal and levels; locked choices with reasons
  STACK.md, STRUCTURE.md       models and libraries; this file
  CONTRACTS.md                 (planned, task 05) schemas, interfaces, JSONL fields, config schema
  STATUS.md                    task board
  decisions/                   approved decision files (tasks 03, 04)
  findings/                    measured facts (02_dataset.md, baseline.md, 10_V<n>.md, 11_analysis.md)
  report.md                    final report (task 12)
tasks/                         one spec per task, written just in time
src/rageval/
  settings.py, cli.py          settings (paths, keys); Typer CLI root
  dataset_analysis/                        dataset_check.py now; golden-set code later (task 06)
  indexing/, retrieval/        (planned) chunking, embeddings, index; retrievers and rerankers
  generation/                  (planned) generator chain, prompts, output parser
  metrics/                     (planned) L1, deterministic, deepeval-judged metrics
  runner / report / attribution  (planned) staged runs, compare, L3 failure causes
data/                          gitignored: raw archive, extracted SciFact, indexes, golden file
runs/                          gitignored: one folder per run (JSONL stages, metrics.json, report.md)
```

## Rules
- No `tests/` folder and no demo app (see `docs/DECISIONS.md`).
- `data/` and `runs/` are shared and never duplicated. Never hand-edit files inside them.
- Each component slot (retriever, reranker, generator, and so on) is one module chosen by config, so a variant changes one slot only.
