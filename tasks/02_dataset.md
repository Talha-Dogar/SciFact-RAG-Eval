# Task 02: Dataset load and check

Read order: `AGENTS.md`, `docs/STATUS.md`, then this file.
Depends on: task 01 (done). Output: `docs/findings/02_dataset.md`.

## Goal
Extract the manually downloaded SciFact archive and record verified facts about it: files, counts, split availability, label structure, integrity. Nothing else. No retrieval, no LLM calls, no golden examples.

## Source data
The user downloaded the dataset archive from the official SciFact GitHub repo (`.tar` or `.tar.gz`) and placed it under the data directory. There is no Hugging Face download and no `datasets` dependency. Expected files after extraction: `corpus.jsonl`, `claims_train.jsonl`, `claims_dev.jsonl`, `claims_test.jsonl`.
Expected field names (official dataset README): corpus has `doc_id`, `title`, `abstract` (a list of sentences); claims have `id`, `claim`, `evidence`, `cited_doc_ids`. If a file or field is missing, the command must exit with an error that lists the files or keys it actually found. Do not guess a mapping, and stop and ask.

## Files you may touch
- `src/rageval/data/__init__.py` (create, empty)
- `src/rageval/data/dataset_check.py` (create)
- `src/rageval/cli.py` (add one `data check` command; change nothing else)
- `docs/STATUS.md` (your own row only)

Add no dependency. Use only the standard library (`tarfile`, `json`, `statistics`, `pathlib`). If task 01 defined no data directory setting, stop and ask.
You do not write `docs/findings/02_dataset.md` by hand. The command generates it, so every number comes from the data.

## What to build
1. **Extract.** `uv run rageval data check --archive <path>` opens the archive with `tarfile` (auto-detect compression, extraction filter `data`) and extracts into `<data dir>/scifact_raw/`, overwriting existing files. If the archive nests the files in a subfolder, locate the four expected files anywhere under the extraction folder; if one is found more than once, stop with an error.
2. **Checks.** Compute exactly these facts:
   - **A. Inventory:** every extracted file with size, which expected files are present, and the key set of the first record of each `.jsonl`.
   - **B. Corpus:** document count; doc IDs unique (yes or no); sentences per abstract (min, median, max); count of empty abstracts.
   - **C. Claims per split (train, dev, test):** claim count; claim IDs unique; claims with non-empty evidence; claims with empty evidence; counts of each verdict label found in evidence; whether test labels are withheld (yes if no test claim has evidence).
   - **D. Relevance structure (train and dev only):** documents with evidence per claim that has evidence (min, median, max); number of claims whose evidence mixes SUPPORT and CONTRADICT labels.
   - **E. Integrity:** evidence doc IDs missing from the corpus (count); cited sentence indices outside the abstract length (count); claim IDs that appear in more than one split (count).
3. **Output.** Print a summary and write `docs/findings/02_dataset.md`, overwriting it. Layout: `# Dataset findings`, one `##` section per check A to E with short tables or lists of measured values, then an empty `## Open points` section for the user.

## Test split rule
This spec allows reading `claims_test.jsonl` for counts, key names, and label presence only. Never print, log, or save the text, IDs, or labels of individual test claims. Never use test data for anything else.

## Acceptance checklist
- [ ] No dependency added; no Hugging Face code.
- [ ] `rageval data check --help` shows the `--archive` option.
- [ ] A missing file or field produces a clear error that lists what was found.
- [ ] The findings file has sections A to E and an empty Open points section.
- [ ] No individual test claim appears in output or in the findings file.
- [ ] No unit tests, no other files changed.

## Verification
Agent runs, on its own code:
`uv run ruff check src; uv run ruff format --check src; uv run mypy src`

User runs (not the agent):
`uv sync; uv run rageval data check --archive "<path to archive>"`
Expected: exits 0, prints the summary, and `docs/findings/02_dataset.md` exists with sections A to E filled with numbers. No paid calls happen.

## STOP
After the checks pass, update your row in `docs/STATUS.md` as its rules say, send the final report, and stop. Do not start task 03. Do not commit; the user commits as `task 02: dataset check`.
