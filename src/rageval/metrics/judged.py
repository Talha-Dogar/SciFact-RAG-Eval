"""DeepEval LLM judge metrics integration.

Uses DeepSeek-V4-Pro-0813 wrapped in DeepEvalBaseLLM.
"""

from typing import Any

from deepeval.metrics import AnswerRelevancyMetric, ContextualRelevancyMetric, FaithfulnessMetric
from deepeval.models.base_model import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase
from langchain_openai import ChatOpenAI

from rageval.schemas import Example, GenerationRecord, RetrievedDoc
from rageval.settings import settings


class DeepSeekJudgeLLM(DeepEvalBaseLLM):
    """DeepEval LLM wrapper for DeepSeek judge model."""

    def __init__(self, model_name: str | None = None, base_url: str | None = None) -> None:
        self.model_name = model_name or settings.JUDGE_MODEL
        self.base_url = base_url or settings.DEEPSEEK_BASE_URL
        self.llm = ChatOpenAI(
            model=self.model_name,
            api_key=settings.DEEPSEEK_API_KEY,  # type: ignore[arg-type]
            base_url=self.base_url,
            temperature=0.0,
        )

    def load_model(self, *args: Any, **kwargs: Any) -> Any:
        return self.llm

    def generate(self, prompt: str) -> str:
        res = self.llm.invoke(prompt)
        return str(res.content)

    async def a_generate(self, prompt: str) -> str:
        res = await self.llm.ainvoke(prompt)
        return str(res.content)

    def get_model_name(self) -> str:
        return self.model_name


def make_geval(name: str, criteria: str) -> Any:
    """Generic hook for GEval criteria if needed."""
    from deepeval.metrics import GEval
    from deepeval.test_case import LLMTestCaseParams

    judge_llm = DeepSeekJudgeLLM()
    return GEval(
        name=name,
        criteria=criteria,
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
            LLMTestCaseParams.RETRIEVAL_CONTEXT,
        ],
        model=judge_llm,
    )


def compute_judged_metrics(
    example: Example,
    generation: GenerationRecord,
    context_docs: list[RetrievedDoc],
    level: str,
    judge_metrics: list[str] | None = None,
) -> tuple[dict[str, float | None], dict[str, str], dict[str, str]]:
    """Compute judged metrics (faithfulness, answer_relevancy, contextual_relevancy).

    Returns (scores, reasons, errors).
    """
    scores: dict[str, float | None] = {}
    reasons: dict[str, str] = {}
    errors: dict[str, str] = {}

    judge_llm = DeepSeekJudgeLLM()
    context_texts: list[Any] = [d.text for d in context_docs]
    actual_output = generation.parsed.answer if generation.parsed else generation.raw_output

    test_case = LLMTestCase(
        input=example.question,
        actual_output=actual_output,
        expected_output=example.reference_answer or "",
        retrieval_context=context_texts,
    )

    # 1. Faithfulness (L2, L3)
    if judge_metrics is None or "faithfulness" in judge_metrics:
        try:
            faith_metric = FaithfulnessMetric(
                model=judge_llm, verbose_mode=False, include_reason=False
            )
            faith_metric.measure(test_case)
            scores["faithfulness"] = faith_metric.score
            if faith_metric.reason:
                reasons["faithfulness"] = faith_metric.reason
        except (RuntimeError, ValueError, TypeError) as exc:
            scores["faithfulness"] = None
            errors["faithfulness"] = str(exc)

    # 2. Answer Relevancy (L2, L3)
    if judge_metrics is None or "answer_relevancy" in judge_metrics:
        try:
            ans_metric = AnswerRelevancyMetric(
                model=judge_llm, verbose_mode=False, include_reason=False
            )
            ans_metric.measure(test_case)
            scores["answer_relevancy"] = ans_metric.score
            if ans_metric.reason:
                reasons["answer_relevancy"] = ans_metric.reason
        except (RuntimeError, ValueError, TypeError) as exc:
            scores["answer_relevancy"] = None
            errors["answer_relevancy"] = str(exc)

    # 3. Contextual Relevancy (L3 only)
    if level == "l3" and (judge_metrics is None or "contextual_relevancy" in judge_metrics):
        try:
            ctx_metric = ContextualRelevancyMetric(
                model=judge_llm, verbose_mode=False, include_reason=False
            )
            ctx_metric.measure(test_case)
            scores["contextual_relevancy"] = ctx_metric.score
            if ctx_metric.reason:
                reasons["contextual_relevancy"] = ctx_metric.reason
        except (RuntimeError, ValueError, TypeError) as exc:
            scores["contextual_relevancy"] = None
            errors["contextual_relevancy"] = str(exc)

    return scores, reasons, errors
