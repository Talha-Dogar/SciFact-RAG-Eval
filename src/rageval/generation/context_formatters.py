"""Context formatter components for rageval."""

from pydantic import BaseModel

from rageval.registry import register
from rageval.schemas import RetrievedDoc
from rageval.tracing import traceable


class EmptyParams(BaseModel):
    """Empty parameters for id_tagged context formatter."""


@register("context_formatter", "id_tagged", params_schema=EmptyParams)
class IdTaggedContextFormatter:
    """Formats retrieved or gold documents with visible [doc_id: <doc_id>] tags."""

    @traceable(name="format_context")
    def format_context(self, docs: list[RetrievedDoc]) -> str:
        blocks: list[str] = []
        for doc in docs:
            blocks.append(f"[doc_id: {doc.doc_id}]\n{doc.text}")
        return "\n\n".join(blocks)
