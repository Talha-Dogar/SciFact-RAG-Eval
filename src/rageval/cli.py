"""Command line interface for rageval."""

import typer

from rageval import __version__
from rageval.dataset_analysis.dataset_check import check_dataset

app = typer.Typer(help="SciFact RAG Evaluation CLI")
data_app = typer.Typer(help="Dataset management commands")
app.add_typer(data_app, name="data")


@app.callback()
def main() -> None:
    """SciFact RAG Evaluation CLI."""


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@data_app.command(name="check")
def data_check(
    archive: str = typer.Option(
        ...,
        "--archive",
        help="Path to the SciFact dataset archive (.tar or .tar.gz)",
    ),
) -> None:
    """Extract SciFact dataset archive and run integrity checks."""
    check_dataset(archive)


if __name__ == "__main__":
    app()
