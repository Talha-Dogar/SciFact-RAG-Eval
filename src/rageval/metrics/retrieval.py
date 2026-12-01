"""Retrieval metrics for L1 and L3 (recall_at_k, mrr, ndcg_at_k)."""

import math

from rageval.schemas import Example, RetrievedDoc


def compute_retrieval_metrics(
    example: Example, docs: list[RetrievedDoc], k_values: tuple[int, ...] = (5, 20)
) -> tuple[dict[str, float | None], bool]:
    """Compute retrieval metrics for an example.

    Returns (metrics_dict, is_excluded).
    Examples with no gold evidence (NEI, unanswerable) are excluded.
    """
    gold_doc_ids = {ev.document_id for ev in example.gold_evidence if ev.document_id.strip()}

    if not gold_doc_ids:
        # Excluded from retrieval metrics
        res: dict[str, float | None] = {"mrr": None}
        for k in k_values:
            res[f"recall_at_{k}"] = None
            res[f"ndcg_at_{k}"] = None
        return res, True

    # Order docs by rank
    sorted_docs = sorted(docs, key=lambda d: d.rank)

    # MRR
    first_hit_rank: int | None = None
    for d in sorted_docs:
        if d.doc_id in gold_doc_ids:
            first_hit_rank = d.rank
            break

    mrr = 1.0 / first_hit_rank if first_hit_rank is not None else 0.0

    metrics: dict[str, float | None] = {"mrr": mrr}

    for k in k_values:
        top_k_doc_ids = {d.doc_id for d in sorted_docs[:k]}
        hits = len(top_k_doc_ids & gold_doc_ids)
        recall = hits / len(gold_doc_ids)
        metrics[f"recall_at_{k}"] = recall

        # Binary NDCG@k
        # DCG@k = sum_{i=1}^k (rel_i / log2(i + 1))
        dcg = 0.0
        for i, d in enumerate(sorted_docs[:k], start=1):
            if d.doc_id in gold_doc_ids:
                dcg += 1.0 / math.log2(i + 1)

        # IDCG@k: best possible ranking of binary relevance
        ideal_hits = min(k, len(gold_doc_ids))
        idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_hits + 1))
        ndcg = (dcg / idcg) if idcg > 0.0 else 0.0
        metrics[f"ndcg_at_{k}"] = ndcg

    return metrics, False
