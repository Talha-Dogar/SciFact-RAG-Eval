"""Deterministic evaluation metrics for L2 and L3.

Covers verdict accuracy, macro-F1, confusion matrix, abstention metrics,
and citation precision/recall/validity.
"""

from typing import Any

from rageval.schemas import Example, GenerationRecord, RetrievedDoc, Verdict

VERDICT_CLASSES = [Verdict.SUPPORT, Verdict.CONTRADICT, Verdict.NOT_ENOUGH_INFO]


def compute_example_deterministic_metrics(
    example: Example,
    generation: GenerationRecord,
    provided_context_docs: list[RetrievedDoc],
) -> dict[str, float | None]:
    """Compute per-example deterministic metrics."""
    metrics: dict[str, float | None] = {}

    parsed = generation.parsed
    predicted_verdict: Verdict | None = parsed.verdict if parsed else None
    expected_verdict = example.expected_verdict

    # Verdict match
    if predicted_verdict is not None and expected_verdict is not None:
        metrics["verdict_correct"] = 1.0 if predicted_verdict == expected_verdict else 0.0
    else:
        metrics["verdict_correct"] = 0.0

    # Abstention metrics (NEI check)
    is_expected_nei = expected_verdict == Verdict.NOT_ENOUGH_INFO
    is_predicted_nei = predicted_verdict == Verdict.NOT_ENOUGH_INFO

    if is_expected_nei:
        # Missed abstention: expected NEI, but answered SUPPORT or CONTRADICT
        metrics["missed_abstention"] = 1.0 if not is_predicted_nei else 0.0
        metrics["abstention_accuracy"] = 1.0 if is_predicted_nei else 0.0
    else:
        metrics["missed_abstention"] = None

    if not is_expected_nei:
        # False abstention: expected SUPPORT/CONTRADICT, but predicted NEI
        metrics["false_abstention"] = 1.0 if is_predicted_nei else 0.0
        metrics["abstention_accuracy"] = 1.0 if not is_predicted_nei else 0.0
    else:
        metrics["false_abstention"] = None

    # Citation metrics (doc level)
    cited_doc_ids = {c.doc_id for c in parsed.citations} if parsed else set()
    gold_doc_ids = {ev.document_id for ev in example.gold_evidence if ev.document_id.strip()}
    context_doc_ids = {d.doc_id for d in provided_context_docs}

    # Citation validity: cited doc was in context
    if cited_doc_ids:
        valid_citations = len(cited_doc_ids & context_doc_ids)
        metrics["citation_validity"] = valid_citations / len(cited_doc_ids)
    else:
        metrics["citation_validity"] = 1.0 if not gold_doc_ids else 0.0

    # Citation precision & recall vs gold doc ids
    if gold_doc_ids:
        if cited_doc_ids:
            metrics["citation_precision"] = len(cited_doc_ids & gold_doc_ids) / len(cited_doc_ids)
        else:
            metrics["citation_precision"] = 0.0
        metrics["citation_recall"] = len(cited_doc_ids & gold_doc_ids) / len(gold_doc_ids)
    else:
        # If no gold doc ids (NEI), citing anything is precision 0, citing nothing is precision 1
        metrics["citation_precision"] = 1.0 if not cited_doc_ids else 0.0
        metrics["citation_recall"] = 1.0 if not cited_doc_ids else 0.0

    return metrics


def compute_aggregate_deterministic_metrics(
    examples: list[Example],
    generations: list[GenerationRecord],
    per_example_metrics: list[dict[str, float | None]],
) -> dict[str, Any]:
    """Compute macro-F1, confusion matrix, abstention rates, and average citation metrics."""
    total = len(examples)
    if total == 0:
        return {}

    unparsed_count = sum(1 for g in generations if g.parsed is None)

    # Confusion matrix: expected rows x predicted cols
    # Classes: SUPPORT, CONTRADICT, NOT_ENOUGH_INFO
    class_indices = {v: i for i, v in enumerate(VERDICT_CLASSES)}
    matrix = [[0 for _ in range(3)] for _ in range(3)]

    # Per-class counts for precision, recall, F1
    tp = {v: 0 for v in VERDICT_CLASSES}
    fp = {v: 0 for v in VERDICT_CLASSES}
    fn = {v: 0 for v in VERDICT_CLASSES}
    support_count = {v: 0 for v in VERDICT_CLASSES}

    correct_verdicts = 0
    scored_verdict_count = 0

    missed_abstentions = 0
    expected_nei_count = 0
    false_abstentions = 0
    expected_non_nei_count = 0
    abstention_correct = 0

    validity_scores: list[float] = []
    precision_scores: list[float] = []
    recall_scores: list[float] = []

    for ex, gen, m in zip(examples, generations, per_example_metrics, strict=True):
        exp = ex.expected_verdict
        pred = gen.parsed.verdict if gen.parsed else None

        if exp in class_indices:
            support_count[exp] += 1
            scored_verdict_count += 1
            if pred in class_indices:
                matrix[class_indices[exp]][class_indices[pred]] += 1
                if pred == exp:
                    tp[exp] += 1
                    correct_verdicts += 1
                else:
                    fp[pred] += 1
                    fn[exp] += 1
            else:
                # Unparsed or invalid counts as wrong (false negative for expected class)
                fn[exp] += 1

        # Abstention aggregates
        if exp == Verdict.NOT_ENOUGH_INFO:
            expected_nei_count += 1
            if pred != Verdict.NOT_ENOUGH_INFO:
                missed_abstentions += 1
            else:
                abstention_correct += 1
        elif exp is not None:
            expected_non_nei_count += 1
            if pred == Verdict.NOT_ENOUGH_INFO:
                false_abstentions += 1
            else:
                abstention_correct += 1

        if m.get("citation_validity") is not None:
            validity_scores.append(m["citation_validity"])  # type: ignore[arg-type]
        if m.get("citation_precision") is not None:
            precision_scores.append(m["citation_precision"])  # type: ignore[arg-type]
        if m.get("citation_recall") is not None:
            recall_scores.append(m["citation_recall"])  # type: ignore[arg-type]

    # Accuracy
    verdict_accuracy = correct_verdicts / scored_verdict_count if scored_verdict_count > 0 else 0.0

    # Macro-F1
    f1_per_class: dict[str, float] = {}
    for v in VERDICT_CLASSES:
        p = tp[v] / (tp[v] + fp[v]) if (tp[v] + fp[v]) > 0 else 0.0
        r = tp[v] / (tp[v] + fn[v]) if (tp[v] + fn[v]) > 0 else 0.0
        f1 = (2 * p * r) / (p + r) if (p + r) > 0 else 0.0
        f1_per_class[v.value] = f1

    macro_f1 = sum(f1_per_class.values()) / len(VERDICT_CLASSES)

    # Abstention rates
    missed_rate = missed_abstentions / expected_nei_count if expected_nei_count > 0 else 0.0
    false_rate = false_abstentions / expected_non_nei_count if expected_non_nei_count > 0 else 0.0
    abstention_acc = abstention_correct / scored_verdict_count if scored_verdict_count > 0 else 0.0

    return {
        "verdict_accuracy": verdict_accuracy,
        "verdict_macro_f1": macro_f1,
        "verdict_f1_per_class": f1_per_class,
        "class_support": {v.value: support_count[v] for v in VERDICT_CLASSES},
        "confusion_matrix": {
            "classes": [v.value for v in VERDICT_CLASSES],
            "matrix": matrix,
        },
        "unparsed_count": unparsed_count,
        "missed_abstention_rate": missed_rate,
        "false_abstention_rate": false_rate,
        "abstention_accuracy": abstention_acc,
        "citation_validity": sum(validity_scores) / len(validity_scores)
        if validity_scores
        else 0.0,
        "citation_precision": sum(precision_scores) / len(precision_scores)
        if precision_scores
        else 0.0,
        "citation_recall": sum(recall_scores) / len(recall_scores) if recall_scores else 0.0,
    }
