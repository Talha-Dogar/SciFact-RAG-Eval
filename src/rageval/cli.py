"""Command line interface for rageval."""

import json
from pathlib import Path
from typing import Annotated

import typer
import yaml

from rageval import __version__
from rageval.config import load_config
from rageval.dataset_analysis.dataset_check import check_dataset
from rageval.dataset_analysis.golden import (
    GOLDEN_PATH,
    generate_drafts,
    show_stats,
    split_golden,
    validate_interactive,
)
from rageval.dataset_analysis.nei_check import run_nei_check
from rageval.metrics.stats import paired_bootstrap_macro_f1
from rageval.runner import run_evaluation
from rageval.schemas import Verdict

app = typer.Typer(help="SciFact RAG Evaluation CLI")
data_app = typer.Typer(help="Dataset management commands")
golden_app = typer.Typer(help="Golden dataset creation and management commands")
app.add_typer(data_app, name="data")
app.add_typer(golden_app, name="golden")


@app.callback()
def main() -> None:
    """SciFact RAG Evaluation CLI."""


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command()
def run(
    config: Annotated[
        Path,
        typer.Option(
            "--config",
            help="Path to evaluation YAML configuration file",
        ),
    ],
    limit: Annotated[
        int | None,
        typer.Option(
            "--limit",
            help="Limit number of evaluated examples",
        ),
    ] = None,
    repeats: Annotated[
        int | None,
        typer.Option(
            "--repeats",
            help="Override number of evaluation repeats",
        ),
    ] = None,
    seed: Annotated[
        int | None,
        typer.Option(
            "--seed",
            help="Override evaluation seed",
        ),
    ] = None,
    split: Annotated[
        str | None,
        typer.Option(
            "--split",
            help="Override config split (train, dev, test)",
        ),
    ] = None,
    no_trace: Annotated[
        bool,
        typer.Option(
            "--no-trace",
            help="Disable LangSmith tracing",
        ),
    ] = False,
    allow_test: Annotated[
        bool,
        typer.Option(
            "--allow-test",
            help="Explicit permission required to run on test split",
        ),
    ] = False,
    metrics_only: Annotated[
        str | None,
        typer.Option(
            "--metrics-only",
            help="Path to run folder to recompute scores.jsonl without generation",
        ),
    ] = None,
    reuse: Annotated[
        str | None,
        typer.Option(
            "--reuse",
            help="Reuse stage output, e.g. retrieval=<run_folder>",
        ),
    ] = None,
) -> None:
    """Run evaluation for Level 1, Level 2, or Level 3."""
    eval_cfg = load_config(config)
    if split is not None:
        eval_cfg.split = split  # type: ignore[assignment]

    effective_allow_test = allow_test or (
        eval_cfg.allow_test and eval_cfg.example_ids_file is not None
    )
    if eval_cfg.split == "test" and not effective_allow_test:
        typer.echo(
            "Refusal: Access to 'test' split is forbidden without --allow-test. "
            "Never evaluate, tune on, or inspect the test split without explicit permission.",
            err=True,
        )
        raise typer.Exit(code=1)

    reuse_retrieval_dir = None
    if reuse:
        if reuse.startswith("retrieval="):
            reuse_retrieval_dir = reuse.split("=", 1)[1]
        else:
            typer.echo(f"Unknown reuse option: {reuse}", err=True)
            raise typer.Exit(code=1)

    try:
        run_folder = run_evaluation(
            config=eval_cfg,
            limit=limit,
            repeats=repeats,
            seed=seed,
            no_trace=no_trace,
            allow_test=allow_test,
            metrics_only=metrics_only,
            reuse_retrieval=reuse_retrieval_dir,
        )
        typer.echo(str(run_folder))
    except Exception as exc:
        typer.echo(f"Run error: {exc}", err=True)
        raise typer.Exit(code=1) from exc


@app.command()
def compare(
    run_a: Annotated[
        Path,
        typer.Argument(
            help="Baseline run folder (L3)",
        ),
    ],
    run_b: Annotated[
        Path,
        typer.Argument(
            help="Variant run folder (L3)",
        ),
    ],
) -> None:
    """Compare baseline run_a vs variant run_b enforcing variant rules and compute paired bootstrap."""
    config_a_path = run_a / "config.yaml"
    config_b_path = run_b / "config.yaml"

    if not config_a_path.exists() or not config_b_path.exists():
        typer.echo("Error: Both run folders must contain config.yaml", err=True)
        raise typer.Exit(code=1)

    with config_a_path.open("r", encoding="utf-8") as f:
        cfg_a = yaml.safe_load(f)
    with config_b_path.open("r", encoding="utf-8") as f:
        cfg_b = yaml.safe_load(f)

    # 1. L3 only
    if cfg_a.get("level") != "l3" or cfg_b.get("level") != "l3":
        typer.echo(
            f"Error: compare is L3 only. Got level={cfg_a.get('level')} and {cfg_b.get('level')}",
            err=True,
        )
        raise typer.Exit(code=1)

    # 2. Check split
    if cfg_a.get("split") != cfg_b.get("split"):
        typer.echo(
            f"Error: Runs must have identical split. Got {cfg_a.get('split')} vs {cfg_b.get('split')}",
            err=True,
        )
        raise typer.Exit(code=1)

    # Check identical parameters: judge, metrics, repeats, seed
    param_mismatches = []
    for param_name in ["judge", "metrics", "repeats", "seed"]:
        if cfg_a.get(param_name) != cfg_b.get(param_name):
            param_mismatches.append(
                f"{param_name} ({cfg_a.get(param_name)} vs {cfg_b.get(param_name)})"
            )

    if param_mismatches:
        typer.echo(
            f"Error: Runs must have identical parameters. Differences found in: {', '.join(param_mismatches)}",
            err=True,
        )
        raise typer.Exit(code=1)

    # 3. Check one-slot rule: diff slots
    slots_a = cfg_a.get("slots", {})
    slots_b = cfg_b.get("slots", {})
    all_slot_keys = set(slots_a.keys()) | set(slots_b.keys())
    slot_diffs = []
    for k in sorted(all_slot_keys):
        if slots_a.get(k) != slots_b.get(k):
            slot_diffs.append(k)

    # If embedder changed, ignore mirrored retriever.params.embedder_params differences
    if "embedder" in slot_diffs and "retriever" in slot_diffs:
        ret_a = {**slots_a.get("retriever", {}), "params": {k: v for k, v in slots_a.get("retriever", {}).get("params", {}).items() if k != "embedder_params"}}
        ret_b = {**slots_b.get("retriever", {}), "params": {k: v for k, v in slots_b.get("retriever", {}).get("params", {}).items() if k != "embedder_params"}}
        if ret_a == ret_b:
            slot_diffs.remove("retriever")

    if len(slot_diffs) > 1:
        typer.echo(
            f"Error: One-slot rule violated. Found differences in {len(slot_diffs)} slots: {slot_diffs}. "
            "Variants must change exactly one component slot.",
            err=True,
        )
        raise typer.Exit(code=1)

    # 4. Check query_id sets
    scores_a_file = run_a / "scores.jsonl"
    scores_b_file = run_b / "scores.jsonl"

    if not scores_a_file.exists() or not scores_b_file.exists():
        typer.echo("Error: Both run folders must contain scores.jsonl", err=True)
        raise typer.Exit(code=1)

    scores_a_map: dict[str, dict] = {}
    with scores_a_file.open("r", encoding="utf-8") as f:
        for line in f:
            item = json.loads(line)
            scores_a_map[item["query_id"]] = item

    scores_b_map: dict[str, dict] = {}
    with scores_b_file.open("r", encoding="utf-8") as f:
        for line in f:
            item = json.loads(line)
            scores_b_map[item["query_id"]] = item

    if set(scores_a_map.keys()) != set(scores_b_map.keys()):
        typer.echo(
            f"Error: Evaluated query_id sets differ between {run_a.name} and {run_b.name}",
            err=True,
        )
        raise typer.Exit(code=1)

    # Load generations for macro-F1 paired bootstrap
    gen_a_map: dict[str, Verdict | None] = {}
    gen_b_map: dict[str, Verdict | None] = {}

    with (run_a / "generations.jsonl").open("r", encoding="utf-8") as f:
        for line in f:
            item = json.loads(line)
            parsed = item.get("parsed")
            gen_a_map[item["query_id"]] = (
                Verdict(parsed["verdict"]) if parsed and parsed.get("verdict") else None
            )

    with (run_b / "generations.jsonl").open("r", encoding="utf-8") as f:
        for line in f:
            item = json.loads(line)
            parsed = item.get("parsed")
            gen_b_map[item["query_id"]] = (
                Verdict(parsed["verdict"]) if parsed and parsed.get("verdict") else None
            )

    # Load metrics.json to get expected classes or check gold
    with (run_a / "metrics.json").open("r", encoding="utf-8") as f:
        meta_a = json.load(f)
    with (run_b / "metrics.json").open("r", encoding="utf-8") as f:
        meta_b = json.load(f)

    # Read expected verdicts from golden source or examples
    from rageval.dataset_analysis.sources import load_examples

    examples = load_examples(
        source=cfg_a["source"],
        split=cfg_a["split"],
        golden_path=cfg_a.get("golden_path", "data/golden/golden.jsonl"),
        limit=len(scores_a_map),
        allow_test=(cfg_a["split"] == "test"),
    )
    ex_verdict_map = {ex.query_id: ex.expected_verdict for ex in examples}

    query_order = sorted(scores_a_map.keys())
    exp_list = [ex_verdict_map.get(qid) for qid in query_order]
    preds_a = [gen_a_map.get(qid) for qid in query_order]
    preds_b = [gen_b_map.get(qid) for qid in query_order]

    # Primary metric: verdict_macro_f1
    delta_f1, ci_low_f1, ci_high_f1 = paired_bootstrap_macro_f1(
        expected=exp_list,
        pred_a=preds_a,
        pred_b=preds_b,
        n_resamples=10000,
        seed=42,
    )

    # Adopt decision
    # Adopted: delta > 0, CI excludes zero (ci_low > 0), and no guardrail breached
    adopted = delta_f1 > 0.0 and ci_low_f1 > 0.0

    report_lines = [
        f"# Comparison: {run_a.name} (baseline) vs {run_b.name} (variant)",
        "",
        "## Configuration Diff",
        f"- Changed slot: `{slot_diffs[0] if slot_diffs else 'None (identical)'}`",
        f"- Baseline ({run_a.name}): `{slots_a.get(slot_diffs[0]) if slot_diffs else 'N/A'}`",
        f"- Variant ({run_b.name}): `{slots_b.get(slot_diffs[0]) if slot_diffs else 'N/A'}`",
        "",
        "## Primary Metric (Verdict Macro-F1)",
        f"- Delta: `{delta_f1:+.4f}`",
        f"- 95% Bootstrap CI: `[{ci_low_f1:+.4f}, {ci_high_f1:+.4f}]`",
        f"- **ADOPT**: {'yes' if adopted else 'no'}",
        "",
        "## Secondary Metrics Delta",
        "| Metric | Baseline | Variant | Delta |",
        "|---|---|---|---|",
    ]

    head_a = meta_a.get("headline_metrics", {})
    head_b = meta_b.get("headline_metrics", {})
    all_metrics = set(head_a.keys()) | set(head_b.keys())
    for m in sorted(all_metrics):
        if m in ("confusion_matrix", "verdict_f1_per_class", "class_support"):
            continue
        val_a = head_a.get(m)
        val_b = head_b.get(m)
        if isinstance(val_a, (int, float)) and isinstance(val_b, (int, float)):
            diff = val_b - val_a
            report_lines.append(f"| `{m}` | {val_a:.4f} | {val_b:.4f} | {diff:+.4f} |")

    # Failure cause comparison
    fail_a = meta_a.get("failure_breakdown", {})
    fail_b = meta_b.get("failure_breakdown", {})
    all_causes = set(fail_a.keys()) | set(fail_b.keys())
    if all_causes:
        report_lines.extend(
            [
                "",
                "## Failure Breakdown Comparison",
                "| Cause | Baseline Count | Variant Count | Delta |",
                "|---|---|---|---|",
            ]
        )
        for c in sorted(all_causes):
            ca = fail_a.get(c, 0)
            cb = fail_b.get(c, 0)
            report_lines.append(f"| `{c}` | {ca} | {cb} | {cb - ca:+d} |")

    comparison_report_path = run_b / f"compare_{run_a.name}_vs_{run_b.name}.md"
    comparison_report_path.write_text("\n".join(report_lines), encoding="utf-8")

    # Print summary to stdout
    typer.echo(f"Comparison completed: {comparison_report_path}")
    typer.echo(
        f"Verdict Macro-F1 Delta: {delta_f1:+.4f} (95% CI: [{ci_low_f1:+.4f}, {ci_high_f1:+.4f}])"
    )
    typer.echo(f"ADOPT: {'yes' if adopted else 'no'}")


@data_app.command(name="check")
def data_check(
    archive: Annotated[
        str,
        typer.Option(
            "--archive",
            help="Path to the SciFact dataset archive (.tar or .tar.gz)",
        ),
    ],
) -> None:
    """Extract SciFact dataset archive and run integrity checks."""
    check_dataset(archive)


@golden_app.command(name="generate")
def golden_generate(
    seed: Annotated[
        int,
        typer.Option(
            "--seed",
            help="Random seed for sampling",
        ),
    ] = 42,
    limit: Annotated[
        int | None,
        typer.Option(
            "--limit",
            help="Limit number of generated drafts (smoke mode)",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Force overwrite existing golden.jsonl",
        ),
    ] = False,
) -> None:
    """Generate golden dataset drafts."""
    generate_drafts(seed=seed, limit=limit, force=force)


@golden_app.command(name="split")
def golden_split(
    seed: Annotated[
        int,
        typer.Option(
            "--seed",
            help="Random seed for split stratification",
        ),
    ] = 42,
    path: Annotated[
        Path,
        typer.Option(
            "--path",
            help="Path to golden.jsonl",
        ),
    ] = GOLDEN_PATH,
) -> None:
    """Assign stratified dev/test splits to main golden set examples."""
    split_golden(seed=seed, path=path)


@golden_app.command(name="validate")
def golden_validate(
    path: Annotated[
        Path,
        typer.Option(
            "--path",
            help="Path to golden.jsonl",
        ),
    ] = GOLDEN_PATH,
) -> None:
    """Interactively review and validate main draft examples."""
    validate_interactive(path=path)


@golden_app.command(name="stats")
def golden_stats(
    path: Annotated[
        Path,
        typer.Option(
            "--path",
            help="Path to golden.jsonl",
        ),
    ] = GOLDEN_PATH,
) -> None:
    """Print golden dataset statistics and run integrity checks."""
    success = show_stats(path=path)
    if not success:
        raise typer.Exit(code=1)


@golden_app.command(name="nei-check")
def golden_nei_check(
    limit: Annotated[
        int | None,
        typer.Option(
            "--limit",
            help="Limit number of unanswerable examples to check (smoke mode)",
        ),
    ] = None,
    n_docs: Annotated[
        int,
        typer.Option(
            "--n-docs",
            help="Number of documents to provide to evaluators",
        ),
    ] = 7,
    seed: Annotated[
        int,
        typer.Option(
            "--seed",
            help="Random seed for shuffling",
        ),
    ] = 42,
    path: Annotated[
        Path,
        typer.Option(
            "--path",
            help="Path to golden.jsonl",
        ),
    ] = GOLDEN_PATH,
) -> None:
    """NEI verification of unanswerable golden examples."""
    run_nei_check(golden_path=path, limit=limit, n_docs=n_docs, seed=seed)


if __name__ == "__main__":
    app()
