"""Command line interface for rageval."""

import typer

from rageval import __version__

app = typer.Typer(help="SciFact RAG Evaluation CLI")


@app.callback()
def main() -> None:
    """SciFact RAG Evaluation CLI."""


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


if __name__ == "__main__":
    app()
