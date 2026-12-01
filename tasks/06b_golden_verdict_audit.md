# Task 06b: Golden set verdict audit

Type: Execution. Depends on: tasks 1 and 2 (done), task 6 (done). Independent of task 5. Read order: `AGENTS.md`, `docs/STATUS.md`, this file.

## Goal

Add one read-only standalone script, `scripts/golden_audit.py`, that checks every accepted golden record for a wrong `expected_verdict` and prints the result in the terminal. It uses the generator model as an auditor. It writes no files and never edits the golden file.

Background: record `g001` had `expected_verdict: SUPPORT` while its `reference_answer` said the evidence contradicts the statement. The verdict was probably copied from the source claim while the question was reworded. This script finds other records like it so the user can review them by hand.

## Read first

- `docs/STACK.md`: generator model ID and DeepSeek `base_url` (take them from settings, no literals in code).
- `docs/DECISIONS.md`: the verdict definition (below) must already be in it. If it is not, stop and ask.
- `scripts/spike.py` (task 1): copy its pattern for loading settings, building `ChatOpenAI` for the generator model, and how it is run. If `spike.py` runs differently from the commands below, follow `spike.py`.
- `docs/STRUCTURE.md`: where data and prompt files live. If a path below conflicts, STRUCTURE.md wins.

**Verdict definition used by this audit** (relative to the question as asked):
SUPPORT = the evidence affirms the question's premise. CONTRADICT = the evidence refutes the question's premise. NOT_ENOUGH_INFO = the evidence does neither.

## Files you may touch

- `scripts/golden_audit.py` (new; lives in the `scripts/` folder next to `spike.py`, outside `src/`)
- `prompts/golden_audit_verdict_v1.txt` (new)
- `prompts/golden_audit_answer_v1.txt` (new)
- `docs/STATUS.md`

The script is not part of the `rageval` package and is not registered in `cli.py`. Use `argparse` for options (no Typer). It may import `rageval.settings` only; do not import any other `rageval` code or task 5 code (it may not exist yet). Read the JSONL and `corpus.jsonl` directly. If you need another file or a new dependency, stop and ask.

## Data rule exception

`AGENTS.md` says never to inspect the test split unless a spec says so. **This spec explicitly allows reading test-split golden records, for label auditing only.** Do not run any retriever, generator pipeline or metric on them, and do not use the results to tune anything.

## Steps

### Step 1: Load records

- Golden path: option `--golden-path`, default `data/golden.jsonl`. Corpus: `corpus.jsonl` in `RAGEVAL_DATA_DIR` (default `data/`).
- Keep only records with `pool == "main"` and `status == "accepted"`. Count and print how many were kept, and how many were skipped by pool or status.
- Option `--split dev|test|all` (default `all`). Option `--limit N` takes the first N kept records sorted by `query_id`. Option `--show-agree` also prints records that pass (default prints only flagged ones).

### Step 2: Two independent checks per record

Both calls use `ChatOpenAI` with the generator model, `temperature=0`, and tracing off (`LANGCHAIN_TRACING_V2=false`). Ask for JSON only: `{"verdict": "SUPPORT|CONTRADICT|NOT_ENOUGH_INFO", "reason": "<one sentence>"}`. Parse with plain `json.loads` after stripping code fences. A parse failure counts as `unparsed`; it never raises.

- **Check A, verdict from evidence** (`prompts/golden_audit_verdict_v1.txt`): input is the question, the title and abstract of each doc in `context_doc_ids` (abstract sentences numbered), and, when present, the `sentence_texts` from `gold_evidence` marked as the key evidence. Put the verdict definition above into the prompt. Ask for the verdict only from the given text, using no outside knowledge. Result is `verdict_a`.
- **Check B, verdict implied by the reference answer** (`prompts/golden_audit_answer_v1.txt`): input is the question and the `reference_answer` only (no documents). Ask which verdict the reference answer expresses under the same definition. Result is `verdict_b`.

Retry once on HTTP 429 or 5xx with a short backoff, then record the call as `unparsed`.

### Step 3: Flag

A record is flagged when `verdict_a != expected_verdict` or `verdict_b != expected_verdict` (unparsed counts as flagged). Record the flag type: `A`, `B`, `A+B` or `unparsed`.

`A+B` (both differ from the stored verdict) is the strongest sign of a wrong `expected_verdict`. `B` alone suggests the reference answer was written wrongly. `A` alone suggests the evidence or the question is ambiguous.

### Step 4: Terminal output (plain text or `rich` tables if `rich` is already in `pyproject.toml`; no files)

1. Header: golden path, model ID, counts kept and skipped, number of API calls made.
2. Flagged records table, sorted by flag type (`A+B` first), then `query_id`: `query_id`, `query_type`, `split`, `expected`, `verdict_a`, `verdict_b`, flag, and the one-sentence reason from check A. Then, under the table, for each flagged record print the question and the reference answer so the user can judge without opening the file.
3. Summary: total checked, agree-all count, flagged count by flag type, and flagged rate by `query_type`.
4. Confusion matrix, expected verdict (rows) against `verdict_a` (columns).
5. One closing line stating the limit: agreement with the generator model is weak evidence, since it is the same model family that drafted the set; flagged records need human review, and unflagged records are not proven correct.

Exit code is 0 even when records are flagged.

## Acceptance checklist

- [ ] The script is in `scripts/`, not in `src/`, and `cli.py` was not touched.
- [ ] Only accepted main-pool records are sent to the model.
- [ ] The script writes no files and never modifies `data/`.
- [ ] Model ID and base URL come from settings, not literals.
- [ ] Parse failures and failed calls are shown as `unparsed`, not raised.
- [ ] `ruff check`, `ruff format --check` and `mypy` pass for the new file (run ruff on `scripts/golden_audit.py`; run `mypy src` as usual).
- [ ] No tests were written (per `AGENTS.md`).

## Verification (run by the user)

```powershell
uv run scripts/golden_audit.py --limit 5
uv run scripts/golden_audit.py
```

Expected:
1. The `--limit 5` run (paid, about 10 calls) prints all four output sections without errors.
2. The full run (paid, about 2 calls per accepted record, so roughly 180) prints a kept count that matches the accepted main-pool count from the golden `stats` output (89 at the time of writing).
3. Record `g001` appears as flagged `B` or `A+B` if it has not been corrected yet.

## Output

The script only. Findings are not written by the agent. The user reviews the flagged records by hand, fixes the golden file, and adds one-line notes to `docs/DECISIONS.md`.

## Commit

Commit once when everything above passes, with message `task 06b: golden verdict audit`.

## Docs to update

Only `docs/STATUS.md`: add task 6b as `done` with a pointer to `scripts/golden_audit.py`.

## STOP

Do not edit the golden file, do not fix any record, and do not start another task. End with the final report format from `AGENTS.md`.
