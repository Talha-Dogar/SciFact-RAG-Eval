"""Whole-document chunker and BGE-small embedder for the baseline pipeline."""

from __future__ import annotations

from pydantic import BaseModel

from rageval.registry import register
from rageval.schemas import CorpusDocument

# ---------------------------------------------------------------------------
# Chunker: whole_doc
# ---------------------------------------------------------------------------


class WholeDocChunkerParams(BaseModel):
    pass  # no tunable parameters for single-chunk-per-doc strategy


@register("chunker", "whole_doc", params_schema=WholeDocChunkerParams)
class WholeDocChunker:
    """One chunk per document: title + abstract as a single text block.

    Chunk id format: ``<doc_id>::<position>``  where position is the
    zero-based index of the chunk within the document.  For whole_doc there
    is always exactly one chunk so position is always 0 (``<doc_id>::0``).
    Using the positional scheme rather than hard-coding ``::0`` means that
    task-10 sliding-window variants can follow the same convention without
    producing duplicate Chroma ids.
    """

    params_schema = WholeDocChunkerParams

    def __init__(self) -> None:
        pass

    def chunk(self, doc: CorpusDocument) -> list[dict[str, str]]:
        text = f"{doc.title}\n{doc.abstract}" if doc.title else doc.abstract
        # position = 0, the only chunk produced for this document
        chunk_id = f"{doc.doc_id}::0"
        return [{"doc_id": doc.doc_id, "chunk_id": chunk_id, "text": text}]


# ---------------------------------------------------------------------------
# Embedder: bge_small
# ---------------------------------------------------------------------------


class BgeSmallEmbedderParams(BaseModel):
    model_name: str = "BAAI/bge-small-en-v1.5"
    normalize_embeddings: bool = True


@register("embedder", "bge_small", params_schema=BgeSmallEmbedderParams)
class BgeSmallEmbedder:
    """HuggingFaceEmbeddings wrapper for BAAI/bge-small-en-v1.5.

    The bge-small model card does NOT require a query prefix for
    symmetric (retrieval) tasks when embeddings are L2-normalised, so
    no prefix is applied here.
    """

    params_schema = BgeSmallEmbedderParams

    def __init__(
        self,
        model_name: str = "BAAI/bge-small-en-v1.5",
        normalize_embeddings: bool = True,
    ) -> None:
        # Import deferred so the module loads even before the dep is installed;
        # the actual model is loaded once per process here.
        from langchain_huggingface import HuggingFaceEmbeddings

        self._hf = HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": normalize_embeddings},
        )
        self.model_name = model_name

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._hf.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._hf.embed_query(text)
