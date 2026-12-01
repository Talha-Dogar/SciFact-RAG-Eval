"""Vector index builder for the dense retriever.

Builds a Chroma collection from corpus documents, persisted under
RAGEVAL_DATA_DIR in a folder whose name is derived from the hash of:
  - chunker registry name + params (JSON)
  - embedder registry name + params (JSON)
  - SHA-256 of the corpus file

This means changing any of those three things automatically produces a new
index folder; reusing the same combination skips the build entirely.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from rageval.dataset_analysis.sources import compute_file_sha256, load_corpus
from rageval.settings import settings
from rageval.tracing import traceable

logger = logging.getLogger(__name__)


def _index_folder_name(
    chunker_name: str,
    chunker_params: dict[str, Any],
    embedder_name: str,
    embedder_params: dict[str, Any],
    corpus_hash: str,
) -> str:
    """Deterministic folder name from pipeline identity + corpus hash."""
    descriptor = json.dumps(
        {
            "chunker": {"name": chunker_name, "params": chunker_params},
            "embedder": {"name": embedder_name, "params": embedder_params},
            "corpus_hash": corpus_hash,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(descriptor.encode()).hexdigest()[:16]
    return f"index_{chunker_name}_{embedder_name}_{digest}"


@traceable(name="index.build", run_type="chain")
def build_index(
    chunker: Any,
    embedder: Any,
    chunker_name: str,
    chunker_params: dict[str, Any],
    embedder_name: str,
    embedder_params: dict[str, Any],
) -> tuple[Any, str]:
    """Chunk and embed the full corpus; persist a Chroma collection.

    Returns (chroma_collection, persist_dir_path_str).
    The ``@traceable`` span records: chunker, embedder, corpus hash,
    chunk count.  It fires only when a new index is built; callers skip
    this function when the folder already exists.
    """
    from chromadb import PersistentClient

    data_dir = Path(settings.RAGEVAL_DATA_DIR)
    corpus_path = data_dir / "corpus.jsonl"
    if not corpus_path.exists():
        corpus_path = data_dir / "scifact_raw" / "data" / "corpus.jsonl"

    corpus_hash = compute_file_sha256(corpus_path)
    folder_name = _index_folder_name(
        chunker_name, chunker_params, embedder_name, embedder_params, corpus_hash
    )
    persist_dir = data_dir / "indexes" / folder_name

    # Already built — caller should have checked, but guard here too.
    if persist_dir.exists():
        logger.info("Index folder already exists, skipping build: %s", persist_dir)
        client = PersistentClient(path=str(persist_dir))
        col = client.get_or_create_collection("rageval")
        return col, str(persist_dir)

    logger.info("Building index at %s", persist_dir)
    persist_dir.mkdir(parents=True, exist_ok=True)

    docs = load_corpus()
    all_chunks: list[dict[str, str]] = []
    for doc in docs:
        all_chunks.extend(chunker.chunk(doc))

    chunk_ids = [c["chunk_id"] for c in all_chunks]
    chunk_texts = [c["text"] for c in all_chunks]
    # Metadata stored per chunk so we can recover doc_id during retrieval
    chunk_metas = [{"doc_id": c["doc_id"], "chunk_id": c["chunk_id"]} for c in all_chunks]

    # Embed in batches of 256 to avoid OOM on small machines
    batch_size = 256
    all_embeddings: list[list[float]] = []
    for i in range(0, len(chunk_texts), batch_size):
        batch = chunk_texts[i : i + batch_size]
        all_embeddings.extend(embedder.embed(batch))

    client = PersistentClient(path=str(persist_dir))
    col = client.get_or_create_collection(
        "rageval",
        metadata={"hnsw:space": "cosine"},
    )
    # Chroma upsert to be safe against partial writes
    col.upsert(
        ids=chunk_ids,
        embeddings=all_embeddings,  # type: ignore[arg-type]
        documents=chunk_texts,
        metadatas=chunk_metas,  # type: ignore[arg-type]
    )

    logger.info(
        "Index built: %d chunks from %d docs (chunker=%s, embedder=%s, corpus_hash=%s)",
        len(all_chunks),
        len(docs),
        chunker_name,
        embedder_name,
        corpus_hash[:8],
    )
    return col, str(persist_dir)


def get_or_build_index(
    chunker: Any,
    embedder: Any,
    chunker_name: str,
    chunker_params: dict[str, Any],
    embedder_name: str,
    embedder_params: dict[str, Any],
) -> tuple[Any, str]:
    """Return the Chroma collection, building it only if the folder is absent."""
    from chromadb import PersistentClient

    data_dir = Path(settings.RAGEVAL_DATA_DIR)
    corpus_path = data_dir / "corpus.jsonl"
    if not corpus_path.exists():
        corpus_path = data_dir / "scifact_raw" / "data" / "corpus.jsonl"

    corpus_hash = compute_file_sha256(corpus_path)
    folder_name = _index_folder_name(
        chunker_name, chunker_params, embedder_name, embedder_params, corpus_hash
    )
    persist_dir = data_dir / "indexes" / folder_name

    if persist_dir.exists():
        # Reuse existing index — no index.build span fired
        client = PersistentClient(path=str(persist_dir))
        col = client.get_or_create_collection("rageval")
        return col, str(persist_dir)

    # Build (and trace) the index
    return build_index(
        chunker=chunker,
        embedder=embedder,
        chunker_name=chunker_name,
        chunker_params=chunker_params,
        embedder_name=embedder_name,
        embedder_params=embedder_params,
    )
