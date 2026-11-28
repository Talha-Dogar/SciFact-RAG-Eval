"""Task 01 spike script testing generator and judge models."""

import os
import sys
from typing import Any

from deepeval.metrics import AnswerRelevancyMetric
from deepeval.models.base_model import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase
from langchain_openai import ChatOpenAI

from rageval.settings import settings

# Ensure tracing is off and telemetry is opted out
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "YES"


class DeepEvalChatOpenAIWrapper(DeepEvalBaseLLM):
    """DeepEvalBaseLLM wrapper around ChatOpenAI for the judge model."""

    def __init__(self, model_name: str, base_url: str, api_key: str):
        self.model_name = model_name
        self.base_url = base_url
        self.api_key = api_key
        super().__init__(model=model_name)

    def load_model(self, *args: Any, **kwargs: Any) -> ChatOpenAI:
        return ChatOpenAI(
            model=self.model_name,
            openai_api_base=self.base_url,
            openai_api_key=self.api_key,  # type: ignore[arg-type]
        )

    def generate(self, prompt: str, *args: Any, **kwargs: Any) -> str:
        chat_model = self.model
        schema = kwargs.get("schema")
        if schema is not None:
            try:
                structured_model = chat_model.with_structured_output(schema)
                res = structured_model.invoke(prompt)
                if hasattr(res, "model_dump_json"):
                    return str(res.model_dump_json())
                return str(res)
            except Exception:
                pass
        res = chat_model.invoke(prompt)
        return str(res.content)

    async def a_generate(self, prompt: str, *args: Any, **kwargs: Any) -> str:
        chat_model = self.model
        schema = kwargs.get("schema")
        if schema is not None:
            try:
                structured_model = chat_model.with_structured_output(schema)
                res = await structured_model.ainvoke(prompt)
                if hasattr(res, "model_dump_json"):
                    return str(res.model_dump_json())
                return str(res)
            except Exception:
                pass
        res = await chat_model.ainvoke(prompt)
        return str(res.content)

    def get_model_name(self, *args: Any, **kwargs: Any) -> str:
        return self.model_name


def main() -> None:
    try:
        # 1. Generator call
        generator = ChatOpenAI(
            model=settings.GENERATOR_MODEL,
            openai_api_base=settings.DEEPSEEK_BASE_URL,
            openai_api_key=settings.DEEPSEEK_API_KEY,  # type: ignore[arg-type]
        )
        gen_res = generator.invoke("Reply with the single word: ready")
        meta = getattr(gen_res, "response_metadata", {})
        model_id = meta.get("model_name") or meta.get("model") or settings.GENERATOR_MODEL
        usage = getattr(gen_res, "usage_metadata", None) or meta.get("token_usage", {})
        prompt_tokens = (
            usage.get("input_tokens")
            if "input_tokens" in usage
            else usage.get("prompt_tokens", 0)
        )
        completion_tokens = (
            usage.get("output_tokens")
            if "output_tokens" in usage
            else usage.get("completion_tokens", 0)
        )
        print(
            f"generator: OK model={model_id} prompt_tokens={prompt_tokens} completion_tokens={completion_tokens}"
        )

        # 2. Judge call through deepeval
        judge_wrapper = DeepEvalChatOpenAIWrapper(
            model_name=settings.JUDGE_MODEL,
            base_url=settings.DEEPSEEK_BASE_URL,
            api_key=settings.DEEPSEEK_API_KEY,
        )
        metric = AnswerRelevancyMetric(
            model=judge_wrapper,
            threshold=0.5,
            async_mode=False,
        )
        test_case = LLMTestCase(
            input="What does aspirin reduce?",
            actual_output="Aspirin reduces pain and inflammation.",
        )
        metric.measure(test_case)
        print(f"judge: OK model={judge_wrapper.get_model_name()} score={metric.score}")

        print("SPIKE OK")
    except Exception as e:
        print(f"Error during spike execution: {e}", file=sys.stderr)
        import traceback

        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
