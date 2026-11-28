# STACK.md

Locked stack and model choices. Rationale for data and process choices lives in `DECISIONS.md`.
Library versions are pinned in `pyproject.toml`.

## Orchestration and tracing
- Orchestration: LangChain (`langchain-core`, `langchain-openai`).
- Tracing: LangSmith, on only for runs a task spec names.

## Evaluation
- LLM-judged metrics: `deepeval` (not `ragas`).

## Models
- Generator: `DeepSeek-V4.1-Flash-1017` via `ChatOpenAI` with the DeepSeek `base_url`.
- Judge: `DeepSeek-V4-Pro-0813`, wrapped in `DeepEvalBaseLLM`.
- Base URL (OpenAI format): `https://api.deepseek.com`.
- Both model IDs are verified in the task 1 spike call.
