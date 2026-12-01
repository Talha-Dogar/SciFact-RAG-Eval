"""Generator and output parser components for rageval."""

import json
import logging
import time
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from rageval.registry import register
from rageval.schemas import Citation, GenerationRecord, ParsedAnswer, Verdict
from rageval.settings import settings
from rageval.tracing import traceable

logger = logging.getLogger(__name__)


class DeepSeekChatParams(BaseModel):
    """Parameters for deepseek_chat generator."""

    temperature: float = 0.0
    max_tokens: int = 1024


@traceable(name="parse_output")
def parse_generation_output(raw_text: str) -> tuple[ParsedAnswer | None, str | None]:
    """Parse raw LLM output into ParsedAnswer or return an error string.

    Rules:
    1. Strip whitespace. If wrapped in markdown code fence, strip fence.
    2. json.loads. Any failure -> parse_error = 'invalid_json: <short reason>'.
    3. Validate against ParsedAnswer (verdict enum, required keys, citation keys).
       Any failure -> parse_error = 'schema: <short reason>'.
    4. On failure, parsed = None, raw_output kept unchanged.
    """
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    try:
        data = json.loads(cleaned)
    except Exception as exc:  # noqa: BLE001
        return None, f"invalid_json: {exc}"

    if not isinstance(data, dict):
        return None, "schema: expected JSON object"

    try:
        # Validate verdict
        raw_verdict = data.get("verdict")
        if raw_verdict not in [v.value for v in Verdict]:
            return None, f"schema: invalid verdict '{raw_verdict}'"

        raw_answer = data.get("answer")
        if not isinstance(raw_answer, str):
            return None, "schema: missing or invalid 'answer' field"

        raw_citations = data.get("citations")
        if not isinstance(raw_citations, list):
            return None, "schema: missing or invalid 'citations' list"

        citations: list[Citation] = []
        for i, item in enumerate(raw_citations):
            if not isinstance(item, dict):
                return None, f"schema: citation at index {i} is not an object"
            doc_id = item.get("doc_id")
            sentence = item.get("sentence")
            if doc_id is None or sentence is None:
                return None, f"schema: citation at index {i} missing doc_id or sentence"
            citations.append(Citation(doc_id=str(doc_id), sentence=str(sentence)))

        parsed = ParsedAnswer(
            verdict=Verdict(raw_verdict),
            answer=raw_answer,
            citations=citations,
        )
        return parsed, None
    except (ValidationError, Exception) as exc:  # noqa: BLE001
        return None, f"schema: {exc}"


@register("generator", "deepseek_chat", params_schema=DeepSeekChatParams)
class DeepSeekChatGenerator:
    """Baseline generator calling DeepSeek Chat via LangChain ChatOpenAI."""

    def __init__(self, temperature: float = 0.0, max_tokens: int = 1024) -> None:
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.model = settings.GENERATOR_MODEL
        self.base_url = settings.DEEPSEEK_BASE_URL
        self.api_key = settings.DEEPSEEK_API_KEY
        self.llm = ChatOpenAI(
            model=self.model,
            base_url=self.base_url,
            api_key=self.api_key,  # type: ignore[arg-type]
            temperature=self.temperature,
            max_tokens=self.max_tokens,  # type: ignore[call-arg]
        )

    def _call_llm_with_retry(self, prompt: str) -> Any:
        try:
            return self.llm.invoke([HumanMessage(content=prompt)])
        except Exception as first_err:  # noqa: BLE001
            logger.warning("First LLM call failed (%s); retrying once after backoff...", first_err)
            time.sleep(1.0)
            return self.llm.invoke([HumanMessage(content=prompt)])

    @traceable(name="generation.llm_call", run_type="llm")
    def generate(
        self,
        prompt_template: str,
        context: str,
        question: str,
        query_id: str,
        repeat_idx: int = 0,
    ) -> GenerationRecord:
        prompt_text = prompt_template.format(context=context, question=question)

        raw_output = ""
        prompt_tokens = 0
        completion_tokens = 0
        parse_error: str | None = None
        parsed: ParsedAnswer | None = None

        t0 = time.perf_counter()
        try:
            response = self._call_llm_with_retry(prompt_text)
            raw_output = str(response.content) if response and response.content else ""
            usage = getattr(response, "usage_metadata", None) or {}
            prompt_tokens = usage.get("input_tokens", 0) or 0
            completion_tokens = usage.get("output_tokens", 0) or 0
        except Exception as exc:  # noqa: BLE001
            logger.error("LLM generation failed after retry: %s", exc)
            parse_error = f"llm_error: {exc}"

        latency_ms = (time.perf_counter() - t0) * 1000.0

        if parse_error is None:
            parsed, parse_error = parse_generation_output(raw_output)

        return GenerationRecord(
            query_id=query_id,
            repeat_idx=repeat_idx,
            raw_output=raw_output,
            parsed=parsed,
            parse_error=parse_error,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            cost_usd=None,
            model=self.model,
            langsmith_run_id=None,
        )
