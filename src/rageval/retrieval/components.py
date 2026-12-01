"""Dense retriever using Chroma + HuggingFace embeddings.

Design notes
------------
The runner builds chunker and embedder instances but discards them (the
runner's ``_`` assignments in runner.py).  The ``dense`` retriever therefore
owns its own chunker and embedder references: it reads their registry names
and params from its own ``params_schema``, builds them through the registry,
and verifies at construction time that those names match the config's
declared ``chunker`` and ``embedder`` slots.  This makes the retriever's
params the single source of truth for what index was built.

Chunk-id convention
-------------------
Chunks stored in Chroma use ids of the form ``<doc_id>::<position>``.
``whole_doc`` always produces position 0 (``<doc_id>::0``).  Sliding-window
variants (task 10) produce ``::0``, ``::1``, ``::2`` etc.  The convention is
enforced by the chunker, not the retriever.

Score conversion
----------------
Chroma with cosine space returns *distances* in [0, 2] where 0 = identical.
We convert to similarity as ``score = 1.0 - distance / 2.0`` so that higher
scores are better and scores stay in [0, 1].

Chunk-to-document aggregation
------------------------------
Multiple chunks from the same document are collapsed to the document with
the best (max) chunk score before ranking, so the output list contains at
most one entry per document_id.
"""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel

from rageval.indexing.builder import get_or_build_index
from rageval.registry import build, register
from rageval.schemas import RetrievedDoc
from rageval.tracing import traceable

logger = logging.getLogger(__name__)


class DenseRetrieverParams(BaseModel):
    k: int = 20
    chunker_name: str = "whole_doc"
    chunker_params: dict[str, Any] = {}
    embedder_name: str = "bge_small"
    embedder_params: dict[str, Any] = {}


@register("retriever", "dense", params_schema=DenseRetrieverParams)
class DenseRetriever:
    """Dense retriever: embed query → Chroma ANN search → max-score doc aggregation."""

    params_schema = DenseRetrieverParams

    def __init__(
        self,
        k: int = 20,
        chunker_name: str = "whole_doc",
        chunker_params: dict[str, Any] | None = None,
        embedder_name: str = "bge_small",
        embedder_params: dict[str, Any] | None = None,
    ) -> None:
        self.k = k
        self.chunker_name = chunker_name
        self.chunker_params: dict[str, Any] = chunker_params or {}
        self.embedder_name = embedder_name
        self.embedder_params: dict[str, Any] = embedder_params or {}

        # Build chunker and embedder through the registry
        self._chunker = build("chunker", chunker_name, self.chunker_params)
        self._embedder = build("embedder", embedder_name, self.embedder_params)

        # Build (or reuse) the Chroma index lazily — the first retrieve() call
        # triggers this via _ensure_index().  We store a sentinel so the index
        # is only built once per process even across multiple retrieve() calls.
        self._collection: Any = None
        self._persist_dir: str = ""

    def _ensure_index(self) -> None:
        """Build the Chroma index on first use; reuse on subsequent calls."""
        if self._collection is not None:
            return
        self._collection, self._persist_dir = get_or_build_index(
            chunker=self._chunker,
            embedder=self._embedder,
            chunker_name=self.chunker_name,
            chunker_params=self.chunker_params,
            embedder_name=self.embedder_name,
            embedder_params=self.embedder_params,
        )

    @traceable(name="dense.embed_query", run_type="embedding")
    def _embed_query(self, query: str) -> list[float]:
        """Embed the query string; traced as a separate embedding span."""
        return self._embedder.embed_query(query)

    @traceable(name="dense.vector_search", run_type="retriever")
    def _vector_search(self, query_vec: list[float], n_results: int) -> dict[str, Any]:
        """ANN search in Chroma; traced to capture k and raw chunk results.

        Chroma is called outside a LangChain Runnable so it is not auto-traced.
        Returns the raw Chroma result dict.
        """
        return self._collection.query(
            query_embeddings=[query_vec],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

    @traceable(name="dense.aggregate_max", run_type="chain")
    def _aggregate_max(self, chroma_result: dict[str, Any]) -> list[RetrievedDoc]:
        """Collapse chunks to documents by max score; return ranked RetrievedDoc list.

        Score conversion: Chroma cosine distance ∈ [0, 2], where 0 = identical.
        similarity = 1.0 - distance / 2.0  → maps to [0, 1], higher is better.
        """
        ids = chroma_result["ids"][0]
        distances = chroma_result["distances"][0]
        documents = chroma_result["documents"][0]
        metadatas = chroma_result["metadatas"][0]

        # Aggregate: best chunk score per doc_id
        best_score: dict[str, float] = {}
        best_text: dict[str, str] = {}
        for chunk_id, dist, text, meta in zip(ids, distances, documents, metadatas):
            doc_id = meta["doc_id"]
            # Convert cosine distance to similarity (higher = more similar)
            similarity = 1.0 - dist / 2.0
            if doc_id not in best_score or similarity > best_score[doc_id]:
                best_score[doc_id] = similarity
                best_text[doc_id] = text

        # Sort by descending score and assign 1-based ranks
        sorted_docs = sorted(best_score.items(), key=lambda x: x[1], reverse=True)
        result: list[RetrievedDoc] = []
        for rank, (doc_id, score) in enumerate(sorted_docs, start=1):
            result.append(
                RetrievedDoc(
                    doc_id=doc_id,
                    score=score,
                    rank=rank,
                    text=best_text[doc_id],
                )
            )
        return result

    def retrieve(self, query: str, k: int | None = None) -> list[RetrievedDoc]:
        """Retrieve top-k documents for a query.

        Matches the RetrieverProtocol: (query: str, k: int) → list[RetrievedDoc].
        k defaults to self.k (from params_schema) when not passed.
        """
        effective_k = k if k is not None else self.k
        self._ensure_index()

        # We fetch more candidates from Chroma than k to account for
        # chunk-to-doc collapsing (multiple chunks → one doc).  For whole_doc
        # chunking the ratio is 1:1, but sliding-window variants may produce
        # many chunks per doc.  Fetching min(effective_k * 3, total) is safe.
        n_results = min(effective_k * 3, self._collection.count())
        n_results = max(n_results, effective_k)  # never fetch fewer than k

        query_vec = self._embed_query(query)
        chroma_result = self._vector_search(query_vec, n_results)
        docs = self._aggregate_max(chroma_result)

        # Trim to k after aggregation
        return docs[:effective_k]

    def verify_config_slots(self, config_chunker_name: str, config_embedder_name: str) -> None:
        """Raise if the retriever's internal chunker/embedder differ from the config slots.

        Call this once after building the retriever to ensure the config hash
        cannot describe a different pipeline than the one that actually ran.
        """
        if self.chunker_name != config_chunker_name:
            raise ValueError(
                f"dense retriever was built with chunker '{self.chunker_name}' "
                f"but config declares chunker '{config_chunker_name}'. "
                "Update the retriever params in the config to match."
            )
        if self.embedder_name != config_embedder_name:
            raise ValueError(
                f"dense retriever was built with embedder '{self.embedder_name}' "
                f"but config declares embedder '{config_embedder_name}'. "
                "Update the retriever params in the config to match."
            )
