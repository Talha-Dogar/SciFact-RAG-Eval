"""Metrics registry and level mapping."""

from rageval.metrics.deterministic import (
    compute_aggregate_deterministic_metrics,
    compute_example_deterministic_metrics,
)
from rageval.metrics.judged import compute_judged_metrics
from rageval.metrics.retrieval import compute_retrieval_metrics
from rageval.metrics.stats import paired_bootstrap, paired_bootstrap_macro_f1

# Valid metric names per level
LEVEL_METRICS: dict[str, set[str]] = {
    "l1": {
        "recall_at_5",
        "recall_at_20",
        "recall_at_k",
        "mrr",
        "ndcg_at_5",
        "ndcg_at_20",
        "ndcg_at_k",
    },
    "l2": {
        "verdict_accuracy",
        "verdict_macro_f1",
        "missed_abstention",
        "false_abstention",
        "abstention_accuracy",
        "citation_precision",
        "citation_recall",
        "citation_validity",
        "faithfulness",
        "answer_relevancy",
    },
    "l3": {
        "recall_at_5",
        "recall_at_20",
        "recall_at_k",
        "mrr",
        "verdict_accuracy",
        "verdict_macro_f1",
        "missed_abstention",
        "false_abstention",
        "abstention_accuracy",
        "citation_precision",
        "citation_recall",
        "citation_validity",
        "faithfulness",
        "answer_relevancy",
        "contextual_relevancy",
    },
}


def validate_metric_names(level: str, metrics: list[str]) -> None:
    """Validate that requested metrics belong to the level."""
    valid = LEVEL_METRICS.get(level, set())
    invalid = set(metrics) - valid
    if invalid:
        raise ValueError(
            f"Invalid metrics for level '{level}': {sorted(invalid)}. Valid metrics are: {sorted(valid)}"
        )


__all__ = [
    "LEVEL_METRICS",
    "compute_aggregate_deterministic_metrics",
    "compute_example_deterministic_metrics",
    "compute_judged_metrics",
    "compute_retrieval_metrics",
    "paired_bootstrap",
    "paired_bootstrap_macro_f1",
    "validate_metric_names",
]
