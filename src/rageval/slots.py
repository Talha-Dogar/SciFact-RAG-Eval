"""Component slot protocols for rageval.

Slots are the only component interfaces that a variant may change.
"""

from typing import Protocol, runtime_checkable

from rageval.schemas import CorpusDocument, GenerationRecord, RetrievedDoc


@runtime_checkable
class ChunkerProtocol(Protocol):
    """Chunks a CorpusDocument into smaller chunk objects or texts preserving doc_id."""

    def chunk(self, doc: CorpusDocument) -> list[dict[str, str]]: ...


@runtime_checkable
class EmbedderProtocol(Protocol):
    """Embeds a list of texts into vector representations."""

    def embed(self, texts: list[str]) -> list[list[float]]: ...


@runtime_checkable
class RetrieverProtocol(Protocol):
    """Retrieves top-k documents for a query.

    Chunk-to-doc aggregation by max score lives inside the retriever.
    """

    def retrieve(self, query: str, k: int) -> list[RetrievedDoc]: ...


@runtime_checkable
class RerankerProtocol(Protocol):
    """Reranks retrieved candidate documents."""

    def rerank(self, query: str, docs: list[RetrievedDoc]) -> list[RetrievedDoc]: ...


@runtime_checkable
class ContextFormatterProtocol(Protocol):
    """Formats retrieved or gold documents into a context string with doc_ids visible."""

    def format_context(self, docs: list[RetrievedDoc]) -> str: ...


@runtime_checkable
class PromptProtocol(Protocol):
    """Provides prompt template and metadata."""

    name: str

    def get_prompt_text(self) -> str: ...

    def get_prompt_hash(self) -> str: ...


@runtime_checkable
class GeneratorProtocol(Protocol):
    """Generates structured response from prompt, context, and question."""

    def generate(
        self,
        prompt_template: str,
        context: str,
        question: str,
        query_id: str,
        repeat_idx: int = 0,
    ) -> GenerationRecord: ...
