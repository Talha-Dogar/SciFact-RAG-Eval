"""Attribution of failures at Level 3.

Evaluates in order; first match wins:
1. generation produced no parseable output (format_error)
2. no gold doc in retrieved top-k (retrieval_miss) or gold doc present but ranked below context cutoff (ranking_loss)
3. expected verdict is NEI or unanswerable but model answered SUPPORT/CONTRADICT (missed_abstention);
   reverse case (false_abstention)
4. a cited doc was not in context (citation_error)
5. verdict wrong although gold was in context (generation_error)
6. none
"""

from rageval.schemas import (
    Example,
    FailureCause,
    FailureRecord,
    GenerationRecord,
    RetrievedDoc,
    Verdict,
)


def attribute_failure(
    example: Example,
    generation: GenerationRecord,
    retrieved_docs: list[RetrievedDoc],
    context_cutoff: int = 5,
) -> FailureRecord:
    """Classify the primary cause of an L3 failure."""
    # 1. Generation produced no parseable output
    if generation.parsed is None:
        return FailureRecord(query_id=example.query_id, cause=FailureCause.format_error)

    parsed = generation.parsed
    pred_verdict = parsed.verdict
    exp_verdict = example.expected_verdict

    gold_doc_ids = {ev.document_id for ev in example.gold_evidence if ev.document_id.strip()}
    retrieved_ids = [d.doc_id for d in retrieved_docs]
    context_ids = set(retrieved_ids[:context_cutoff])

    # Check if verdict was correct
    verdict_correct = (pred_verdict == exp_verdict) if exp_verdict is not None else False

    # 2. Retrieval miss or ranking loss (only applicable when gold docs exist)
    if gold_doc_ids:
        # Was any gold doc in top-k context?
        gold_in_context = bool(gold_doc_ids & context_ids)
        if not gold_in_context:
            # Check if any gold doc was in full retrieved list
            gold_in_retrieved = any(gid in retrieved_ids for gid in gold_doc_ids)
            if not gold_in_retrieved:
                return FailureRecord(query_id=example.query_id, cause=FailureCause.retrieval_miss)
            else:
                return FailureRecord(query_id=example.query_id, cause=FailureCause.ranking_loss)

    # 3. Abstention errors
    is_expected_nei = exp_verdict == Verdict.NOT_ENOUGH_INFO
    is_pred_nei = pred_verdict == Verdict.NOT_ENOUGH_INFO

    if is_expected_nei and not is_pred_nei:
        return FailureRecord(query_id=example.query_id, cause=FailureCause.missed_abstention)
    if not is_expected_nei and is_pred_nei:
        return FailureRecord(query_id=example.query_id, cause=FailureCause.false_abstention)

    # 4. Citation error: a cited doc was not in context
    cited_ids = {c.doc_id for c in parsed.citations}
    if cited_ids and not cited_ids.issubset(context_ids):
        return FailureRecord(query_id=example.query_id, cause=FailureCause.citation_error)

    # 5. Generation error: verdict wrong although gold was in context
    if not verdict_correct:
        return FailureRecord(query_id=example.query_id, cause=FailureCause.generation_error)

    # 6. No failure
    return FailureRecord(query_id=example.query_id, cause=FailureCause.none)
