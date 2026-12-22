"""Command-line interface for managing local Git repositories."""

import subprocess
from pathlib import Path
from typing import Annotated

import typer

from hagrid.config import repository_registry_path
from hagrid.registry import RepositoryRegistry

app = typer.Typer(
    add_completion=False,
    help="Keep track of your local Git repositories.",
    no_args_is_help=True,
)


def _registry() -> RepositoryRegistry:
    return RepositoryRegistry(repository_registry_path())


def _repository_root(folder: Path) -> Path | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(folder), "rev-parse", "--show-toplevel"],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return None

    if result.returncode != 0:
        return None
    return Path(result.stdout.strip()).resolve()


@app.command()
def add(
    folder: Annotated[
        Path,
        typer.Argument(
            exists=True,
            file_okay=False,
            dir_okay=True,
            readable=True,
            resolve_path=True,
            metavar="PATH",
        ),
    ],
) -> None:
    """Register a local Git repository."""
    repository = _repository_root(folder)
    if repository is None:
        typer.echo(f"Not a Git repository: {folder}", err=True)
        raise typer.Exit(code=1)

    if not _registry().add(repository):
        typer.echo(f"Repository already registered: {repository}", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"Registered repository: {repository}")


@app.command("list")
def list_repositories() -> None:
    """List registered repositories."""
    repositories = _registry().list()
    if not repositories:
        typer.echo("No repositories are registered.")
        return

    for repository in repositories:
        typer.echo(repository)


@app.command()
def remove(
    folder: Annotated[Path, typer.Argument(metavar="PATH", resolve_path=True)],
) -> None:
    """Remove a repository from Hagrid's registry."""
    repository = folder.resolve()
    if not _registry().remove(repository):
        typer.echo(f"Repository is not registered: {repository}", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"Removed repository: {repository}")


if __name__ == "__main__":
    app()
