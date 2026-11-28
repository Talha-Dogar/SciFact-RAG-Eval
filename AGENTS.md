# AGENTS.md

Rules for every session. Read order: this file, then `docs/STATUS.md`, then the task spec you were given.
All paths are relative to the project root. Link to other docs instead of restating facts.

## Environment
- OS is Windows. Shell is PowerShell. Chain commands with `;`, not `&&`. Quote paths.
- Python 3.12 is managed by `uv`. Never run bare `python` or `pip`. Use `uv run ...` and `uv add ...`.
- Secrets live in `.env`. Never print, log, or commit it. The template is `.env.example`.
- `data/` and `runs/` are gitignored. Never hand-edit files inside them.

## Stack and structure
- Read `docs/STACK.md` only when a task touches models, libraries, or tracing. Use only what it lists.
- Read `docs/STRUCTURE.md` only when creating or moving files. Put new files where it says.

## Commands (use exactly these)
- Install: `uv sync`
- Lint: `uv run ruff check src`
- Format check: `uv run ruff format --check src`
- Types: `uv run mypy src`
- CLI: `uv run rageval --help`
- If a command fails because the tool is not set up yet (before task 1 finishes), say so. Do not improvise a replacement.

## Verification rules
- This project has no unit tests and no test suite. Do not write, add, or run pytest or any test files.
- Each task spec names its own verification command (for example a CLI run with `--limit 5`). Run exactly that command and report its output.
- Paid LLM calls happen only when the spec says so. Use `--limit N` unless the spec calls for a full run. `repeats` is 1 unless the spec says otherwise.
- Set `LANGCHAIN_TRACING_V2=false` unless the spec names the run for tracing.

## Scope rules
- Touch only the files listed in your task spec. If you need another file, stop and ask.
- If the spec is ambiguous or contradicts another doc, stop and ask. Do not guess.
- Do not invent model IDs, library versions, metric names, file paths, or schema fields. Take them from `docs/STACK.md`, `docs/DECISIONS.md`, and `docs/CONTRACTS.md`.
- Do not change anything in `docs/DECISIONS.md` or a locked `docs/CONTRACTS.md` unless the task spec says to.
- Do not add dependencies, files, or features the spec does not list.

## Data rules
- Never run, tune on, or inspect the test split unless the task spec explicitly says so.
- Variants change exactly one component slot. Never bundle two changes in one variant.
- Dev and test examples must never share a `source_claim_id`.

## Git rules
- Commit only when the task spec says so, with message `task NN: <short summary>`. Never force-push, rewrite history, or delete branches or tags.

## Definition of done
A task is done only when all of these hold:
1. Every item in the spec's acceptance checklist is satisfied.
2. The spec's verification command ran and its output matches what the spec expects.
3. `ruff check`, `ruff format --check`, and `mypy` pass for any code you wrote.
4. Output files exist at the paths the spec names.
5. Findings are written to the file the spec names, and only that file.
6. `docs/STATUS.md` is updated: task state set to `done` and a pointer added to the output file or `runs/` folder.

## Final report format
End every session with exactly this:
- Files changed: list of file names, no paths.
- Commands run: each with pass or fail.
- Output pointers: files or `runs/` folders produced.
- Open questions: anything you stopped on, or `none`.
