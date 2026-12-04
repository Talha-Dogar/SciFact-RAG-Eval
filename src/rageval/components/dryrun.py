"""Dry-run stand-in components for harness verification without LLM cost."""

import hashlib
import json
import random
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from rageval.registry import register
from rageval.schemas import (
    Citation,
    CorpusDocument,
    GenerationRecord,
    ParsedAnswer,
    RetrievedDoc,
    Verdict,
)


class DryrunChunkerParams(BaseModel):
    chunk_size: int = 500


@register("chunker", "dryrun", params_schema=DryrunChunkerParams)
class DryrunChunker:
    """Deterministic dry-run chunker."""

    def __init__(self, chunk_size: int = 500) -> None:
        self.chunk_size = chunk_size

    def chunk(self, doc: CorpusDocument) -> list[dict[str, str]]:
        return [{"doc_id": doc.doc_id, "text": doc.abstract[: self.chunk_size]}]


class DryrunEmbedderParams(BaseModel):
    dim: int = 64


@register("embedder", "dryrun", params_schema=DryrunEmbedderParams)
class DryrunEmbedder:
    """Deterministic dry-run embedder."""

    def __init__(self, dim: int = 64) -> None:
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        # Hash each text deterministically to vector
        vectors = []
        for text in texts:
            seed = int(hashlib.md5(text.encode()).hexdigest()[:8], 16)
            rng = random.Random(seed)
            vectors.append([rng.uniform(-1.0, 1.0) for _ in range(self.dim)])
        return vectors


class DryrunRetrieverParams(BaseModel):
    k: int = 5


@register("retriever", "dryrun", params_schema=DryrunRetrieverParams)
class DryrunRetriever:
    """Deterministic dry-run retriever."""

    def __init__(self, k: int = 5) -> None:
        self.k = k

    def retrieve(self, query: str, k: int | None = None) -> list[RetrievedDoc]:
        effective_k = k or self.k
        seed = int(hashlib.md5(query.encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)

        # Produce effective_k deterministic pseudo-docs
        docs: list[RetrievedDoc] = []
        for rank in range(1, effective_k + 1):
            doc_id = str(rng.randint(1000, 9999))
            score = 1.0 / rank
            docs.append(
                RetrievedDoc(
                    doc_id=doc_id,
                    score=score,
                    rank=rank,
                    text=f"Abstract text for doc {doc_id} answering query: {query[:30]}",
                )
            )
        return docs


class PassthroughRerankerParams(BaseModel):
    pass


@register("reranker", "passthrough", params_schema=PassthroughRerankerParams)
class PassthroughReranker:
    """Identity / passthrough reranker."""

    def rerank(self, query: str, docs: list[RetrievedDoc]) -> list[RetrievedDoc]:
        return docs


class DryrunRerankerParams(BaseModel):
    pass


@register("reranker", "dryrun", params_schema=DryrunRerankerParams)
class DryrunReranker:
    """Deterministic dry-run reranker."""

    def rerank(self, query: str, docs: list[RetrievedDoc]) -> list[RetrievedDoc]:
        return docs


class DryrunContextFormatterParams(BaseModel):
    pass


@register("context_formatter", "dryrun", params_schema=DryrunContextFormatterParams)
class DryrunContextFormatter:
    """Deterministic dry-run context formatter."""

    def format_context(self, docs: list[RetrievedDoc]) -> str:
        parts = []
        for d in docs:
            parts.append(f"Document [{d.doc_id}]: {d.text}")
        return "\n\n".join(parts)


class PromptParams(BaseModel):
    prompt_file: str | None = None


class BasePromptLoader:
    """Prompt loader providing text and SHA-256 from a file."""

    def __init__(self, name: str, default_path: str, prompt_file: str | None = None) -> None:
        self.name = name
        self.path = Path(prompt_file) if prompt_file else Path(default_path)

    def get_prompt_text(self) -> str:
        if self.path.exists():
            if self.path.suffix == ".py":
                scope: dict[str, Any] = {}
                code = self.path.read_text(encoding="utf-8")
                exec(code, scope)  # noqa: S102
                return str(scope.get("PROMPT_TEXT", code))
            return self.path.read_text(encoding="utf-8")
        return "Context: {context}\nQuestion: {question}"

    def get_prompt_hash(self) -> str:
        if self.path.exists():
            return hashlib.sha256(self.path.read_bytes()).hexdigest()
        text = self.get_prompt_text()
        return hashlib.sha256(text.encode()).hexdigest()


@register("prompt", "rag_dryrun_v1", params_schema=PromptParams)
class DryrunPrompt(BasePromptLoader):
    """Prompt loader for rag_dryrun_v1."""

    def __init__(self, prompt_file: str | None = None) -> None:
        super().__init__("rag_dryrun_v1", "prompts/rag_dryrun_v1.py", prompt_file)


@register("prompt", "rag_grounded_v1", params_schema=PromptParams)
class RagGroundedV1Prompt(BasePromptLoader):
    """Prompt loader for rag_grounded_v1."""

    def __init__(self, prompt_file: str | None = None) -> None:
        super().__init__("rag_grounded_v1", "prompts/rag_grounded_v1.txt", prompt_file)


@register("prompt", "rag_grounded_v2", params_schema=PromptParams)
class RagGroundedV2Prompt(BasePromptLoader):
    """Prompt loader for rag_grounded_v2."""

    def __init__(self, prompt_file: str | None = None) -> None:
        super().__init__("rag_grounded_v2", "prompts/rag_grounded_v2.py", prompt_file)


class DryrunGeneratorParams(BaseModel):
    pass


@register("generator", "dryrun", params_schema=DryrunGeneratorParams)
class DryrunGenerator:
    """Deterministic dry-run generator making no LLM calls."""

    def generate(
        self,
        prompt_template: str,
        context: str,
        question: str,
        query_id: str,
        repeat_idx: int = 0,
    ) -> GenerationRecord:
        # Generate deterministic verdict from query_id and repeat_idx
        seed = int(hashlib.md5(f"{query_id}_{repeat_idx}".encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)

        verdicts = [Verdict.SUPPORT, Verdict.CONTRADICT, Verdict.NOT_ENOUGH_INFO]
        chosen_verdict = rng.choice(verdicts)

        # Parse first doc_id from context if available
        first_doc_id = "0"
        if "Document [" in context:
            try:
                first_doc_id = context.split("Document [")[1].split("]")[0]
            except (IndexError, ValueError):
                first_doc_id = "0"

        citations = [Citation(doc_id=first_doc_id, sentence=f"Sentence from doc {first_doc_id}")]

        parsed = ParsedAnswer(
            verdict=chosen_verdict,
            answer=f"Dryrun answer determining {chosen_verdict.value} for query {query_id}.",
            citations=citations,
        )

        raw_output = json.dumps(
            {
                "verdict": parsed.verdict.value,
                "answer": parsed.answer,
                "citations": [{"doc_id": c.doc_id, "sentence": c.sentence} for c in citations],
            }
        )

        return GenerationRecord(
            query_id=query_id,
            repeat_idx=repeat_idx,
            raw_output=raw_output,
            parsed=parsed,
            parse_error=None,
            prompt_tokens=100,
            completion_tokens=50,
            latency_ms=10.0,
            cost_usd=None,
            model="dryrun-model",
            langsmith_run_id=None,
        )
