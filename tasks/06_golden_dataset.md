# Task 06: Golden dataset creation and human validation

Type: Execution (agent writes the code) + human (user runs the commands and validates by hand)
Depends on: tasks 2 and 3 (done)
Read order: `AGENTS.md`, `docs/STATUS.md`, this spec. Then read only what this spec names: `docs/decisions/03_metrics.md` (golden-set requirements), `docs/findings/02_dataset.md`, `docs/STRUCTURE.md`, `docs/STACK.md`.
If `03_metrics.md`, `STRUCTURE.md`,contradicts this spec, stop and ask.

## Goal
Build the tooling that creates a 90-example golden set from SciFact train and dev claims, and let the user validate every example by hand.
The LLM writes only the `question` and `reference_answer`. Every label field is copied from the dataset, never generated.
The `unanswerable` examples get a separate corpus check in task 13. That check is not part of this task.

## Targets

| Query type | Count | Verdict mix |
|---|---:|---|
| `direct_factual` | 25 | 13 SUPPORT / 12 CONTRADICT |
| `conversational` | 25 | 12 SUPPORT / 13 CONTRADICT |
| `evidence_explanation` | 25 | 13 SUPPORT / 12 CONTRADICT |
| `unanswerable` | 15 | all NOT_ENOUGH_INFO |
| **Main pool total** | **90** | |

Reserve pool (drafted at the same time, used only to replace rejected examples): 2 per (answerable type, verdict) cell = 12, plus 5 `unanswerable` = 17.
Total drafts: 107. Golden dev/test split: about one third dev, two thirds test (about 30 / 60).

## Files you may touch
- New: `src/rageval/data/golden.py`
- New prompts (Python modules): `prompts/golden_direct_v1.py`, `prompts/golden_conversational_v1.py`, `prompts/golden_explanation_v1.py`, `prompts/golden_unanswerable_v1.py`
- `prompts/__init__.py` only if it is missing and `golden.py` cannot import the prompt modules without it. If `docs/STRUCTURE.md` places prompts elsewhere, stop and ask.
- Edit: `src/rageval/cli.py` (register the `golden` command group only), `docs/STATUS.md`
- Reuse the dataset loader from task 2 by importing it. Do not edit it. If a function you need does not exist, implement it inside `golden.py`.
- Any other file: stop and ask.

Paths used below (if `docs/STRUCTURE.md` names different locations, stop and ask):
- Golden file: `data/golden/golden.jsonl`
- Smoke file: `data/golden/golden_smoke.jsonl`

## Data rules
- Source claims come from `claims_train.jsonl` and `claims_dev.jsonl` only. Never open `claims_test.jsonl`.
- In this task, "dev" and "test" mean the golden dev/test split we create, not SciFact's `claims_test.jsonl`.
- One claim yields at most one example. A claim is never reused across examples or pools.
- Dev and test never share a `source_claim_id`.
- LLM: `DeepSeek-V4.1-Flash-1017` via `ChatOpenAI` with the DeepSeek `base_url` (see `docs/STACK.md`). Tracing off. One call per draft, plus one retry on invalid output.

## Golden file schema
One JSON object per line. If `docs/CONTRACTS.md` already defines a golden schema, use it exactly and stop and ask about any difference.

| Field | Type | Source |
|---|---|---|
| `query_id` | str, `g001`, `g002`, ... | generated in order |
| `source_claim_id` | str | dataset |
| `question` | str | LLM, then human edit |
| `reference_answer` | str | LLM, then human edit |
| `expected_verdict` | `SUPPORT` / `CONTRADICT` / `NOT_ENOUGH_INFO` | dataset (evidence label; empty evidence = NOT_ENOUGH_INFO) |
| `gold_evidence` | list of `{document_id, sentences, sentence_texts}` | dataset + corpus (empty list for NOT_ENOUGH_INFO) |
| `context_doc_ids` | list of str | answerable: the gold evidence doc IDs. unanswerable: the claim's `cited_doc_ids`. Used as the L2 gold context. |
| `query_type` | `direct_factual` / `conversational` / `evidence_explanation` / `unanswerable` | sampling cell |
| `split` | `dev` / `test` / null | set by `golden split` |
| `pool` | `main` / `reserve` | sampling |
| `status` | `draft` / `accepted` / `edited` / `rejected` | `golden validate` |
| `validation_note` | str or null | `golden validate` |
| `nei_check` | null / `passed` / `failed` | always null here; set by task 13 (unanswerable only) |

## Sampling rules
- Pool A (answerable): claims with non-empty evidence, evidence in at most 3 documents, all cited sentence indices valid. The verdict is the evidence label. No claim mixes SUPPORT and CONTRADICT, so no extra handling is needed.
- Pool B (unanswerable): claims with empty evidence and non-empty `cited_doc_ids`.
- Seed 42 by default (`--seed` overrides). Sample without replacement, per cell.
- If a draft fails twice (invalid JSON or an empty field), skip it and take the next unused claim from the same cell. Report every skip.

## Draft requirements (put these into the four prompt modules)
Each module defines one module-level string constant `PROMPT`, imported by `golden.py`. Placeholders are `{claim}` and, for answerable types, `{evidence}`. Literal braces in the JSON example are escaped as `{{` and `}}`.
All prompts: input is the claim text, plus the evidence sentence texts for answerable types. Output is JSON only: `{"question": "...", "reference_answer": "..."}`.
- The question is self-contained. It never says "the claim", "the abstract" or "the document", and never reveals the verdict.
- The reference answer uses only the given evidence sentences, with no outside knowledge. For CONTRADICT it says the evidence contradicts the statement; for SUPPORT it says the evidence supports it.

Per type:
- `direct_factual`: one-sentence yes/no style question. Reference answer is 1 to 2 sentences.
- `conversational`: informal, lay wording in first person (for example "I read that ..."), at most 2 sentences, not a copy of the claim wording. Reference answer is 1 to 3 sentences.
- `evidence_explanation`: asks what the research shows or why. Reference answer is 3 to 5 sentences describing the evidence and its conclusion.
- `unanswerable`: the model sees only the claim text (no documents). The question is a direct yes/no style question. The reference answer states that the provided evidence does not contain enough information to confirm or refute it. It must not state or hint that the claim is true or false.

## Commands to implement
All under `uv run rageval golden`.

1. `generate [--seed N] [--limit N] [--force]`
   - Full run writes 107 drafts (90 main + 17 reserve) to `data/golden/golden.jsonl`, all `status=draft`, `split=null`. Refuse to run if the file exists unless `--force` is given (protects validated work).
   - `--limit N` (smoke) writes N examples, one per query type first, to `golden_smoke.jsonl` and never touches `golden.jsonl`.
2. `split [--seed N]`
   - Assign `split` to `main` examples only: about one third dev, stratified per (query_type, expected_verdict) cell. Print the counts. Reserve examples stay null until promoted.
3. `validate`
   - Interactive, in the terminal, over `main` examples with `status=draft`. For each, show: query type, verdict, question, reference answer, and the gold evidence sentences (or, for `unanswerable`, the source claim text and a note that corpus verification happens in task 13).
   - Keys: `a` accept, `e` edit question and/or reference answer then accept (status `edited`), `r` reject (a reason is required), `q` quit. Optional one-line note on `a` and `e`. Save to the file after every decision so quitting loses nothing.
   - On reject: promote one reserve example with the same `query_type` and `expected_verdict`. Set it to `pool=main` and copy the rejected example's `split`. Add it to the review queue. If no reserve is left, print which cell is short and stop.
   - Expose the promotion as a function in `golden.py`: `promote_reserve(examples, rejected) -> example | None`. Task 13 imports it.
4. `stats`
   - Print: counts by pool, status, query_type, expected_verdict, split; the type x verdict x split table; the number of unique `source_claim_id`s; `nei_check` counts for `unanswerable` (null/passed/failed).
   - Print PASS or FAIL for each check: main pool counts equal the targets, no `source_claim_id` repeats, no `source_claim_id` appears in both splits, every `gold_evidence` doc ID exists in the corpus.

## Acceptance checklist
- [ ] The four prompt modules exist, each with a `PROMPT` constant, and follow the draft requirements.
- [ ] `generate`, `split`, `validate`, `stats` run and show help via `uv run rageval golden --help`.
- [ ] Label fields (`expected_verdict`, `gold_evidence`, `context_doc_ids`, `source_claim_id`) are never taken from LLM output.
- [ ] `claims_test.jsonl` is never read.
- [ ] `generate` without `--force` refuses to overwrite an existing `golden.jsonl`.
- [ ] `--limit` never writes to `golden.jsonl`.
- [ ] `promote_reserve` is importable from `rageval.data.golden`.
- [ ] `ruff check src`, `ruff format --check src` and `mypy src` pass.
- [ ] No tests were written.

## Verification (the user runs these, not the agent)
1. `uv run rageval golden generate --limit 4`
   Expect: `golden_smoke.jsonl` with 4 lines, one per query type, all schema fields present. `golden.jsonl` is not created.
2. `uv run rageval golden generate`
   Expect: 107 drafts (90 main, 17 reserve), a report of any skipped drafts, about 107 Flash calls.
3. `uv run rageval golden split`
   Expect: about 30 dev / 60 test, stratified.
4. `uv run rageval golden validate`
   Expect: you review all 90 main examples, with rejected ones replaced from the reserve.
5. `uv run rageval golden stats`
   Expect: all checks PASS, 90 main examples matching the target table.

## After verification (the user does this)
- Add one-line validation notes to `docs/DECISIONS.md` by hand. The agent never edits `DECISIONS.md`.
- Run task 13 next. Tasks 8 and 9 wait for task 13 to finish.

## Agent finish steps
- Run `ruff check src`, `ruff format --check src`, `mypy src` and fix failures.
- Update `docs/STATUS.md`: task 06 state `in progress (code complete, awaiting user runs)`, pointer `data/golden/golden.jsonl`. The user sets it to `done` after verification and validation.
- Commit with message `task 06: golden dataset generation, split and validation tooling`.
- End with the final report format from `AGENTS.md`.
