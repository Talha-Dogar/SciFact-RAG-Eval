"""Report generation for individual runs and comparative analysis."""

from pathlib import Path
from typing import Any

from rageval.config import EvalConfig


def generate_run_report(
    run_dir: Path,
    config: EvalConfig,
    metrics_data: dict[str, Any],
    latency_data: dict[str, Any],
) -> None:
    """Generate report.md for an evaluation run."""
    report_path = run_dir / "report.md"
    level = config.level.value
    headline = metrics_data.get("headline_metrics", {})
    breakdown = metrics_data.get("failure_breakdown", {})

    lines: list[str] = [
        f"# Evaluation Run Report: {config.name}",
        "",
        "## Configuration Summary",
        f"- **Level**: `{level}`",
        f"- **Source**: `{config.source}`",
        f"- **Split**: `{config.split}`",
        f"- **Examples Evaluated**: `{metrics_data.get('n_examples', 0)}`",
        f"- **Excluded from Retrieval Metrics**: `{metrics_data.get('excluded_retrieval_count', 0)}`",
        f"- **Judge LLM**: `{'Enabled' if config.judge else 'Disabled'}`",
        f"- **Repeats**: `{config.repeats}` | **Seed**: `{config.seed}`",
        "",
        "## Headline Metrics",
    ]

    if level in ("l1", "l3"):
        lines.extend(
            [
                "### Retrieval",
                f"- **Recall@5**: {headline.get('recall_at_5', 'N/A')}",
                f"- **Recall@20**: {headline.get('recall_at_20', 'N/A')}",
                f"- **MRR**: {headline.get('mrr', 'N/A')}",
                f"- **NDCG@5**: {headline.get('ndcg_at_5', 'N/A')}",
                f"- **NDCG@20**: {headline.get('ndcg_at_20', 'N/A')}",
                "",
            ]
        )

    if level in ("l2", "l3"):
        lines.extend(
            [
                "### Verification & Citations",
                f"- **Verdict Accuracy**: {headline.get('verdict_accuracy', 'N/A')}",
                f"- **Verdict Macro-F1**: {headline.get('verdict_macro_f1', 'N/A')}",
                f"- **Abstention Accuracy**: {headline.get('abstention_accuracy', 'N/A')}",
                f"- **Missed Abstention Rate**: {headline.get('missed_abstention_rate', 'N/A')}",
                f"- **False Abstention Rate**: {headline.get('false_abstention_rate', 'N/A')}",
                f"- **Citation Validity**: {headline.get('citation_validity', 'N/A')}",
                f"- **Citation Precision**: {headline.get('citation_precision', 'N/A')}",
                f"- **Citation Recall**: {headline.get('citation_recall', 'N/A')}",
                f"- **Unparsed Outputs**: {headline.get('unparsed_count', 0)}",
                "",
            ]
        )

        # Confusion matrix
        cm = headline.get("confusion_matrix")
        if cm:
            classes = cm.get("classes", [])
            matrix = cm.get("matrix", [])
            lines.extend(
                [
                    "### Confusion Matrix (Expected rows x Predicted columns)",
                    f"| Expected \\ Predicted | {' | '.join(classes)} |",
                    f"|---|{'---|' * len(classes)}",
                ]
            )
            for cls_name, row in zip(classes, matrix, strict=True):
                row_str = " | ".join(str(val) for val in row)
                lines.append(f"| **{cls_name}** | {row_str} |")
            lines.append("")

    if level == "l3" and breakdown:
        lines.extend(
            [
                "## Failure Cause Breakdown (L3)",
                "| Failure Cause | Count |",
                "|---|---|",
            ]
        )
        for cause, count in sorted(breakdown.items(), key=lambda x: -x[1]):
            lines.append(f"| `{cause}` | {count} |")
        lines.append("")

    lines.extend(
        [
            "## Latency and Cost",
            f"- **Pricing**: `{latency_data.get('pricing')}`",
            f"- **Retrieval Latency (ms)**: p50={latency_data.get('retrieval_latency_ms', {}).get('p50', 0):.1f}, p95={latency_data.get('retrieval_latency_ms', {}).get('p95', 0):.1f}",
            f"- **Generation Latency (ms)**: p50={latency_data.get('generation_latency_ms', {}).get('p50', 0):.1f}, p95={latency_data.get('generation_latency_ms', {}).get('p95', 0):.1f}",
            f"- **Total Tokens**: {latency_data.get('total_prompt_tokens', 0) + latency_data.get('total_completion_tokens', 0)} (prompt={latency_data.get('total_prompt_tokens', 0)}, completion={latency_data.get('total_completion_tokens', 0)})",
            f"- **Total Cost (USD)**: {latency_data.get('total_cost_usd', 'N/A')}",
            "",
        ]
    )

    report_path.write_text("\n".join(lines), encoding="utf-8")
