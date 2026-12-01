# Task 08: Baseline generator and L2 evaluation (gold context)

Type: Execution. Depends on: tasks 5 and 6 (done). Independent of task 7. Read order: `AGENTS.md`, `docs/STATUS.md`, this file.

## Goal

Build the real baseline generation components (context formatter, prompt, generator) and register them in the slot registry. Then run the L2 evaluation on the golden `dev` partition, where the generator is given the gold context and nothing else. L2 isolates generation quality from retrieval quality.

The L2 run answers: given the right documents, does the generator pick the right verdict, abstain when it should, cite only what it was given, and stay faithful to the context?

This task changes no harness code. It adds components, one prompt file, one config, and one findings section.

## Read first (source of truth, do not restate their content)

- `docs/decisions/03_metrics.md`: the L2 metric list. Use exactly the metric names it lists for L2. Add none.
- `docs/CONTRACTS.md` (locked): `Example`, `RetrievedDoc`, `Citation`, `ParsedAnswer`, `GenerationRecord` and the `context_formatter`, `prompt`, `generator` slot protocols.
- `docs/DECISIONS.md`: the question-relative verdict definition and the abstention rule. The prompt wording in Step 2 must come from these. If the verdict definition is not there yet, **stop and ask**.
- `docs/STACK.md`: model IDs, base URL source, library choices. `docs/STRUCTURE.md`: folder layout. If a path below conflicts with STRUCTURE.md, STRUCTURE.md wins; stop and ask if unsure.
- `docs/findings/02_dataset.md` and the golden `stats` output: for expected counts.

## Prerequisites (the user confirms before starting; the agent only checks they hold)

1. Golden file fixes are done: `g001` and any other flagged verdicts corrected, and the accepted unanswerable count settled (14 vs 15). If the golden file still has unresolved flags in `docs/DECISIONS.md`, stop.
2. `docs/DECISIONS.md` contains the question-relative verdict definition.
3. `configs/pricing.yaml` has prices filled in for `DeepSeek-V4.1-Flash-1017` and `DeepSeek-V4-Pro-0813`. If empty, the run still works with `cost_usd: null`; do not invent prices.
4. `.env` has `DEEPSEEK_API_KEY` and `DEEPSEEK_BASE_URL`. `LANGCHAIN_PROJECT` is set to the shared project (see Step 6).

## Files you may touch

All paths are relative to the project root. They follow `docs/STRUCTURE.md`: generation code lives in `src/rageval/generation/`, prompts in `prompts/`, configs in `configs/`.

- `src/rageval/generation/context_formatters.py` (new)
- `src/rageval/generation/generators.py` (new, includes the output parser)
- `prompts/rag_grounded_v1.txt` (new)
- `configs/l2_baseline.yaml` (new)
- `docs/STRUCTURE.md` (only to replace the `generation/` "(planned)" entry with the two real module names)
- `docs/findings/baseline.md` (Part B only: append the L2 section)
- `docs/STATUS.md`

Task 5 fixed the exact module names and registration mechanism. If `docs/CONTRACTS.md` or the task 5 code names these modules differently, or if registering the new components requires editing an `__init__.py` or any other file not listed, **stop and ask**. Do not edit `runner.py`, `registry.py`, `slots.py`, `schemas.py`, `metrics/*`, or `docs/CONTRACTS.md`. If the harness cannot do something this task needs, stop and ask.

## Steps (Part A: build)

Run `uv run ruff check src`, `uv run ruff format --check src` and `uv run mypy src` after steps 3 and 5.

### Step 1: Context formatter (`context_formatters.py`)

Register slot `context_formatter`, name `id_tagged`. Params schema: empty model (no params).

- Input: `list[RetrievedDoc]` in the order given. Output: one string.
- One block per doc, separated by a blank line, in this shape:

```
[doc_id: <doc_id>]
<text>
```

- The `doc_id` must be visible exactly as stored, because the model cites by it and `citation_validity` checks it against the context.
- Do not truncate, reorder, deduplicate, or add scores or ranks. Use `RetrievedDoc.text` as given by the runner. If the text does not include the title, do not add one here; note it under Open questions.

### Step 2: Prompt (`prompts/rag_grounded_v1.txt`)

Registered through the existing `prompt` slot loader by file name `rag_grounded_v1`. Do not add a new prompt component.

Placeholders: `{context}` and `{question}` only. Any literal braces in the file must be doubled (`{{`, `}}`) so `str.format` works. The agent must render the template once with dummy values and confirm it does not raise.

Content, in this order:

1. Role: answer a scientific claim or question using only the provided documents.
2. Rule: use no outside knowledge. If the documents do not let you decide, answer `NOT_ENOUGH_INFO`.
3. Verdict definitions, **copied from `docs/DECISIONS.md`** (the question-relative definition). Do not paraphrase them.
4. Citation rule: cite only documents shown in the context, by the `doc_id` in brackets, with the supporting sentence copied from that document. A `NOT_ENOUGH_INFO` answer may have an empty citation list.
5. Output rule: return one JSON object and nothing else, with keys `verdict` (one of `SUPPORT`, `CONTRADICT`, `NOT_ENOUGH_INFO`), `answer` (a short natural-language answer), and `citations` (a list of objects with keys `doc_id` and `sentence`).
6. The context, then the question.

Keep it under about 40 lines. Do not add few-shot examples (a later variant may).

### Step 3: Generator and parser (`generators.py`)

Register slot `generator`, name `deepseek_chat`. Params schema (Pydantic): `temperature: float = 0.0`, `max_tokens: int = 1024`. No other params.

- LLM: LangChain `ChatOpenAI` pointed at the DeepSeek base URL. Model ID and base URL come from settings, never from literals.
- Call with the rendered prompt as a single human message. No tools, no JSON mode, no structured-output helper: the raw text must be captured first, then parsed.
- Fill `GenerationRecord`: `raw_output`, `parsed`, `parse_error`, `prompt_tokens`, `completion_tokens` (from the response usage metadata, `0` if absent), `latency_ms` (wall clock around the call), `cost_usd` (from `configs/pricing.yaml` via the harness helper; `null` if the price is missing), `model`. Leave `langsmith_run_id` to the runner.
- Retry once on transient HTTP errors (429, 5xx) with a short backoff, as the harness already specifies. After that, record the failure in `parse_error` (message starts with `llm_error:`), set `parsed = None`, and continue. Never raise out of the generator.

Parser rules (deterministic, no second LLM call, no repair prompts):

1. Strip whitespace. If the text is wrapped in a Markdown code fence, strip the fence.
2. `json.loads`. Any failure sets `parse_error = "invalid_json: <short reason>"`.
3. Validate against `ParsedAnswer`. A verdict outside the three enum values, a missing key, or a citation missing `doc_id` or `sentence` sets `parse_error = "schema: <short reason>"`.
4. On any failure `parsed = None`. Keep `raw_output` unchanged.

The parser is a plain function in the same file so it can be inspected on its own.

### Step 4: Tracing

Follow `tracing.py` and the tracing rules in the task 5 spec, with the shared-project change made in task 7: all levels log to the single project named by `LANGCHAIN_PROJECT`, not `rageval-<level>`. For L2:

- Root span name: `l2.query` (metadata: `query_id`, `split`, `config_hash`, `level`).
- Inner spans, in order: `format_context`, `generate`, `parse_output`. The `generate` span wraps the `ChatOpenAI` call and must carry token counts.
- `metrics` span at the end (judge calls appear inside it when `judge: true`).
- Use `@traceable` only where LangChain does not already create the run (the formatter and parser). Do not double-wrap the `ChatOpenAI` call.

If the runner already owns the root span and stage spans from task 5, reuse them and add only what is missing inside the components. Do not edit `runner.py`; if a span name cannot be set without editing it, stop and ask.

### Step 5: Config (`configs/l2_baseline.yaml`)

```yaml
name: l2_baseline
level: l2
source: golden
split: dev
golden_path: data/golden.jsonl      # use the path from dryrun_l2.yaml
slots:
  context_formatter: {name: id_tagged, params: {}}
  prompt:            {name: rag_grounded_v1, params: {}}
  generator:         {name: deepseek_chat, params: {temperature: 0.0, max_tokens: 1024}}
metrics: [...]    # exactly the L2 metric names listed in 03_metrics.md, no others
judge: true
repeats: 1
seed: 42
trace: true
```

Fill `metrics` from `03_metrics.md`. Judged metrics (faithfulness, answer relevancy) are controlled by `judge: true`, not by the `metrics` list, as in the task 5 spec. The config must validate with `rageval run --config configs/l2_baseline.yaml --help`-style loading; the agent can confirm by loading it through the config loader without running anything paid.

## Verification (run by the user, not the agent)

The agent only runs ruff, format check and mypy. Paid calls happen only in commands 2 and 3.

```powershell
# 1. Dry check: config loads, bad slot names are rejected (no LLM call, no trace)
uv run rageval run --config configs/l2_baseline.yaml --limit 1 --no-trace --metrics-only <any_existing_l2_run_folder>

# 2. Smoke, generator only, 5 examples (small cost)
#    Set judge: false in a temporary copy of the config, or override if the CLI allows it.
uv run rageval run --config configs/l2_baseline.yaml --limit 5

# 3. Judged smoke, 2 examples (checks the DeepEvalBaseLLM wrapper)
uv run rageval run --config configs/l2_baseline.yaml --limit 2

# 4. Full dev run, judge on
uv run rageval run --config configs/l2_baseline.yaml
```

Expected:

1. Run folder contains `config.yaml`, `generations.jsonl`, `scores.jsonl`, `metrics.json`, `latency.json`, `report.md`. No `retrieval.jsonl` and no `failures.jsonl` at L2.
2. `generations.jsonl` has one record per example, each with `raw_output` and either `parsed` or `parse_error`. Spot-check three records: the `[doc_id: ...]` ids in the context match `context_doc_ids` from the example.
3. The example count equals the number of accepted main-pool `dev` examples the loader returns (from the golden `stats` output). If it differs, stop and report.
4. `metrics.json` has the L2 metrics named in `03_metrics.md` and the confusion matrix, with per-class counts. A generation with a parse error counts as an incorrect verdict; there is no separate format metric.
5. `latency.json` shows `"pricing": "missing"` only if `pricing.yaml` is empty.
6. In LangSmith, one trace per example under the shared project, root `l2.query`, with child spans `format_context`, `generate`, `parse_output`, `metrics`.
7. Judged run: `scores.jsonl` has faithfulness and answer relevancy values, or `null` with a message in `judge_errors`. A run where every judge call errored is a failure of the wrapper: stop and report.
8. Do not run `--split test`. It must stay refused.

## Part B: Findings (separate session, after the user has run command 4)

The user gives the agent the full-run folder path. In that session, the agent reads only `metrics.json`, `latency.json` and `report.md` from that folder and appends a section to `docs/findings/baseline.md`:

```markdown
## L2 generation (task 8)
Run folder path, example count with per-class counts, key metrics (verdict macro-F1, verdict accuracy, citation precision/recall/validity, abstention, faithfulness, answer relevancy), total cost, main weaknesses.
```

- Numbers are copied from `metrics.json`, not recomputed.
- Write the per-class count beside every percentage (with about 25 examples per class, one example moves a class score by about 4 points).
- State that the golden dev set is balanced across SUPPORT, CONTRADICT and NEI, which differs from the natural class ratio.
- "Main weaknesses" are limited to what the files show (for example: low abstention on unanswerable examples, or a verdict class with low recall in the confusion matrix). No speculation about causes.
- Keep it under about 15 lines. Do not edit any other section of `baseline.md`.

## Acceptance checklist

- [ ] `id_tagged`, `rag_grounded_v1` and `deepseek_chat` are registered and build through the registry with validated params.
- [ ] The prompt renders without error, and its verdict definitions are copied from `docs/DECISIONS.md`.
- [ ] The parser records `invalid_json` and `schema` failures and never raises. A generator error is recorded as `llm_error:` and never raises.
- [ ] Model ID and base URL come from settings; no literals, no invented prices.
- [ ] The config's `metrics` list matches `03_metrics.md` for L2 exactly.
- [ ] No harness files, `CONTRACTS.md`, or `DECISIONS.md` were edited.
- [ ] `ruff check`, `ruff format --check` and `mypy` pass.
- [ ] Part B only: the L2 section exists in `docs/findings/baseline.md`, copied from the run's own files.

## Commit

Commit once, after the user's full run in Part B, with message `task 08: baseline generator and L2 eval`. Do not tag. The `baseline-v1` tag belongs to task 9.

## Docs to update

Only `docs/STATUS.md`: set task 8 to `done` and point to the run folder and `docs/findings/baseline.md`. Do not edit `docs/DECISIONS.md`.

## STOP

Do not start task 9. Do not change the prompt or generator after seeing the L2 numbers; changes belong to variants at L3. End with the final report format from `AGENTS.md`.
