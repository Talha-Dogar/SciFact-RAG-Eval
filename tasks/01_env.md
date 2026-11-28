# Task 01: Environment setup

Type: execution. Depends on: none. Gate: no.
Before you start, read `AGENTS.md`, `docs/STATUS.md`, `docs/SPEC.md`, and `docs/DECISIONS.md`.

## Goal
Create a working Python project with the exact commands in `AGENTS.md`, plus a spike script that proves the generator model and the judge model both respond. You build everything. The user runs the verification.

## Prerequisites (the user does these, not you)
- `uv` is installed and Python 3.12 is available through it.
- A `.env` file exists at the project root with a valid `DEEPSEEK_API_KEY`. If it is missing, STOP and report. Never create or fill `.env` yourself.

## Files you may create or edit
- `pyproject.toml`, `uv.lock` (generated)
- `.gitignore`, `.env.example`
- `src/rageval/__init__.py`, `src/rageval/settings.py`, `src/rageval/cli.py`
- `scripts/spike.py`
- `docs/STATUS.md` (your own row only)

Create no other files.

## Steps
1. If `.git` does not exist, run `git init`.
2. Create `pyproject.toml`:
   - Package name `rageval`, `src` layout, Python `>=3.12`.
   - Console script `rageval = rageval.cli:app`.
   - Runtime dependencies, nothing else: `langchain-core`, `langchain-openai`, `langsmith`, `deepeval`, `typer`, `pydantic`, `pydantic-settings`, `pyyaml`.
   - Dev dependencies: `ruff`, `mypy`.
   - `[tool.ruff]` line length 100. `[tool.mypy]` with `ignore_missing_imports = true`.
   - Do not add retrieval, embedding, vector store, or dataset libraries. Later tasks add them.
3. Run `uv sync`. Pin the versions it resolves in `pyproject.toml` as exact versions (`==`), then run `uv sync` again so `uv.lock` matches.
4. Create `.gitignore` with: `data/`, `runs/`, `.venv/`, `.env`, `.deepeval/`, `__pycache__/`, `.mypy_cache/`, `.ruff_cache/`.
5. Create `.env.example` with these keys and values: `DEEPSEEK_API_KEY` (empty), `DEEPSEEK_BASE_URL` (set to `https://api.deepseek.com`), `LANGCHAIN_TRACING_V2` (set to `false`), `LANGCHAIN_API_KEY` (empty), `LANGCHAIN_PROJECT` (empty), `RAGEVAL_DATA_DIR` (empty), `RAGEVAL_RUNS_DIR` (empty), and `DEEPEVAL_TELEMETRY_OPT_OUT` (set to `YES`).
6. Create `src/rageval/settings.py`: a `pydantic-settings` class that loads the keys from step 5 plus `GENERATOR_MODEL` and `JUDGE_MODEL` from `.env`. The defaults for the two model fields are the IDs in the Stack section of `AGENTS.md`. `DEEPSEEK_BASE_URL` defaults to `https://api.deepseek.com`. `RAGEVAL_DATA_DIR` defaults to `data`, `RAGEVAL_RUNS_DIR` defaults to `runs`.
7. Create `src/rageval/cli.py`: a Typer app named `app` with one command, `version`, that prints the package version. Create `src/rageval/__init__.py` exposing `__version__`.
8. Create `scripts/spike.py` as described below. Write it, but do not run it.
9. Run `uv run ruff check src`, `uv run ruff format --check src`, and `uv run mypy src`. Fix anything they report.

## Spike: `scripts/spike.py`
The script reads settings and makes exactly two live calls with tracing off. Define everything it needs inside the script. Do not put the judge wrapper under `src/`.
1. Generator call: `ChatOpenAI` with `GENERATOR_MODEL`, `DEEPSEEK_BASE_URL`, and the API key. Send the prompt `Reply with the single word: ready`. Print the model ID from the response, prompt tokens, and completion tokens.
2. Judge call through `deepeval`:
   - Write a `DeepEvalBaseLLM` subclass wrapping `ChatOpenAI` with `JUDGE_MODEL`. Implement `load_model`, `generate`, `a_generate`, and `get_model_name`.
   - Build `AnswerRelevancyMetric(model=<wrapper>, threshold=0.5, async_mode=False)`.
   - Measure it on one hard-coded `LLMTestCase` (input: `What does aspirin reduce?`, actual output: `Aspirin reduces pain and inflammation.`). Print the score.
3. Exit with a non-zero code and print the full error if either call fails.

## Verification (the user runs these, in this order. Do not run them yourself.)
1. `uv sync` exits 0.
2. `uv run ruff check src` passes.
3. `uv run ruff format --check src` passes.
4. `uv run mypy src` passes.
5. `uv run rageval --help` lists the `version` command, and `uv run rageval version` prints a version string.
6. `uv run python scripts/spike.py` prints these three lines, with real values in place of the placeholders:
   - `generator: OK model=<id> prompt_tokens=<n> completion_tokens=<n>`
   - `judge: OK model=<id> score=<float>`
   - `SPIKE OK`
7. `git status` shows no `.env`, `data/`, or `runs/` entries.

If step 6 fails, the user sends the full error to the agent. The agent fixes the script and never substitutes another model ID.

## Acceptance checklist (agent)
- [ ] Every file in the files list exists and nothing else was created.
- [ ] Dependencies are exactly the list in step 2 of Steps, with exact pinned versions.
- [ ] No retrieval, embedding, vector store, or dataset library is installed.
- [ ] `.env` is not tracked by git.
- [ ] `ruff check`, `ruff format --check`, and `mypy` pass.

## Finish
1. Do not commit. The user commits `task 01: environment setup` after the Verification section passes.
2. Update your row in `docs/STATUS.md`: State `done`, Output pointer `none (commands verified by the user)`.
3. In your final report, list the resolved version of each runtime dependency and the Verification commands above for the user to run.

STOP after this. Do not start task 02.
