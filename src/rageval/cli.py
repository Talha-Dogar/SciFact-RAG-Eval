"""Command line interface for rageval."""

from pathlib import Path
from typing import Annotated

import typer

from rageval import __version__
from rageval.dataset_analysis.dataset_check import check_dataset
from rageval.dataset_analysis.golden import (
    GOLDEN_PATH,
    generate_drafts,
    show_stats,
    split_golden,
    validate_interactive,
)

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


if __name__ == "__main__":
    app()
