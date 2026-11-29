# Task 13: NEI verification of unanswerable golden examples

Type: Execution (agent writes the code) + human (user runs the commands)
Depends on: task 6 (code complete, golden file generated, split, and human-validated)
Blocks: tasks 8 and 9 (they need the final golden set)
Read order: `AGENTS.md`, `docs/STATUS.md`, this spec. Then read only what this spec names: `docs/STACK.md`, `docs/STRUCTURE.md`, `tasks/06_golden_dataset.md` (schema section).
If any doc contradicts this spec, stop and ask.

## Goal
Check that every `unanswerable` golden example really is not answerable from the corpus. SciFact only checked the claim's cited abstracts, so another document in the corpus could still resolve the claim.
Two LLM evaluators judge each example against 7 corpus documents. Examples flagged NOT_ENOUGH_INFO by both evaluators are kept. All others are dropped and replaced from the reserve.

## Files you may touch
- New: `src/rageval/data/nei_check.py`
- New prompts (Python modules): `prompts/nei_check_a_v1.py`, `prompts/nei_check_b_v1.py`. Each defines one module-level string constant `PROMPT` with `{question}` and `{documents}` placeholders. Literal braces in the JSON example are escaped as `{{` and `}}`.
- `prompts/__init__.py` already exists from task 6 if it was needed. Do not create it here.
- Edit: `src/rageval/cli.py` (add the `nei-check` command to the existing `golden` group only), `docs/STATUS.md`
- Import `promote_reserve` and the golden file read/write helpers from `rageval.dataset_analysis.golden`. Do not edit `golden.py`. If a needed helper is not importable, stop and ask.
- If `rank_bm25` is not installed, stop and ask. Do not add dependencies.
- Any other file: stop and ask.

Paths (if `docs/STRUCTURE.md` names different locations, stop and ask):
- Golden file: `data/golden/golden.jsonl`
- Check log: `data/golden/nei_check.jsonl`
- Smoke log: `data/golden/nei_check_smoke.jsonl`

## Data rules
- Documents come from `corpus.jsonl`. Source claim text and `cited_doc_ids` come from `claims_train.jsonl` and `claims_dev.jsonl` via `source_claim_id`. Never open `claims_test.jsonl`.
- Judge model: `deepseek-v4-pro` via `ChatOpenAI` with the DeepSeek `base_url` (see `docs/STACK.md`). Temperature 0. Tracing off. `repeats` is 1.
- Both evaluators use the same model with different prompts. No other model IDs.

## Which examples are checked
`query_type=unanswerable`, `pool=main`, `status` in (`accepted`, `edited`), `nei_check` null. The command is safe to re-run: examples already `passed` or `failed` are skipped.

## Steps per example
1. **Build the 7-document set.** Start with the example's `context_doc_ids` (the claim's cited documents, at most 7). Fill the remaining slots with the top BM25 hits over the whole corpus, skipping duplicates. BM25 runs over title + abstract (all sentences joined). The query is the source claim text. Tokenize by lowercasing and splitting on non-alphanumeric characters. Shuffle the final 7 with a fixed seed so cited documents are not always first. The evaluators are never told which documents were cited.
2. **Run evaluator A (neutral).** Input: the example's `question` and the 7 documents (doc ID, title, abstract sentences). Question to the model: can the question be answered with a yes or no direction from these documents?
3. **Run evaluator B (adversarial).** Same input. The prompt instructs the model to look for any sentence that supports or contradicts the statement behind the question. It may answer NOT_ENOUGH_INFO only if it finds none.
4. **Both evaluators return JSON only:** `{"label": "ANSWERABLE" | "NOT_ENOUGH_INFO", "resolving_doc_ids": [...], "reason": "..."}`. On invalid JSON, retry once. If it is still invalid, leave `nei_check` null for that example, report it as an error, and continue (a re-run picks it up).
5. **Decide.**
   - Both labels are `NOT_ENOUGH_INFO`: set `nei_check=passed`.
   - Anything else, including disagreement: set `nei_check=failed`, `status=rejected`, and `validation_note` to `nei_check failed: A=<label>, B=<label>`.
6. **Replace failed examples.** For each failed example, call `promote_reserve`. The promoted example inherits the failed example's `split` (this is handled inside `promote_reserve`). Print how many were promoted and how many are missing if the reserve ran out.
7. **Log.** Append one line per evaluated example to `nei_check.jsonl` with: `query_id`, `source_claim_id`, `doc_ids` (the 7 used), `eval_a`, `eval_b` (each `{label, resolving_doc_ids, reason}`), `decision`, `model`, `timestamp`.

After the run, print a table: `query_id`, A label, B label, decision, and the resolving doc IDs when either evaluator said ANSWERABLE. Then print the next action: if any examples were promoted, tell the user to run `uv run rageval golden validate` for the promoted examples and then re-run `nei-check`.

## Command to implement
`uv run rageval golden nei-check [--limit N] [--n-docs 7] [--seed N]`
- `--limit N` (smoke): check N examples, write only to `nei_check_smoke.jsonl`, and never modify `golden.jsonl` or `nei_check.jsonl`.
- `--n-docs` defaults to 7. `--seed` defaults to 42.

## Acceptance checklist
- [ ] The two prompt modules exist, each with a `PROMPT` constant. Evaluator A is neutral; evaluator B is adversarial. Neither sees which documents were cited.
- [ ] Each example is judged against 7 unique documents, with cited documents included.
- [ ] Keep rule: both evaluators say NOT_ENOUGH_INFO. Any other outcome drops the example.
- [ ] Failed examples are replaced via `promote_reserve`, and the replacement inherits the split.
- [ ] `--limit` never modifies `golden.jsonl`.
- [ ] Re-running skips already-checked examples.
- [ ] `claims_test.jsonl` is never read.
- [ ] `golden.py` is unchanged.
- [ ] `ruff check src`, `ruff format --check src` and `mypy src` pass.
- [ ] No tests were written.

## Verification (the user runs these, not the agent)
1. `uv run rageval golden nei-check --limit 2`
   Expect: 2 lines in `nei_check_smoke.jsonl`, each with 7 doc IDs and both evaluator outputs. `golden.jsonl` is unchanged.
2. `uv run rageval golden nei-check`
   Expect: a results table for all 15 main unanswerable examples, about 30 Pro calls, and a promotion count if any failed.
3. If examples were promoted: `uv run rageval golden validate`, then `uv run rageval golden nei-check` again. Repeat until nothing is left unchecked.
4. `uv run rageval golden stats`
   Expect: 15 `unanswerable` main examples, all `nei_check=passed`, and all checks PASS (the dev/test split counts are unchanged).

## After verification (the user does this)
- Review the results table and `nei_check.jsonl`. Override a decision only if an evaluator was clearly wrong.
- Add a one-line note to `docs/DECISIONS.md` by hand with the number of examples dropped by the check. The agent never edits `DECISIONS.md`. Provide line for user to add manually
- Add task 13 to the task list. Tasks 8 and 9 now depend on it.

## Agent finish steps
- Run `ruff check src`, `ruff format --check src`, `mypy src` and fix failures.
- Update `docs/STATUS.md`: if there is no row for task 13, add one. Set its state to `in progress (code complete, awaiting user runs)`, pointer `data/golden/nei_check.jsonl`. The user sets it to `done` after verification.
- Commit with message `task 13: NEI verification of unanswerable examples`.
- End with the final report format from `AGENTS.md`.
