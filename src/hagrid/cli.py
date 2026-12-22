"""Command-line interface for managing local Git repositories."""

import subprocess
from pathlib import Path
from typing import Annotated

import typer

from hagrid.config import repository_registry_path
from hagrid.registry import RepositoryRegistry
from hagrid.status import RepositoryStatus, RepositoryStatusError, inspect_repository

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
    repositories = _registry().repositories()
    if not repositories:
        typer.echo("No repositories are registered.")
        return

    for repository in repositories:
        typer.echo(repository)


@app.command()
def status() -> None:
    """Show working-tree and upstream status for registered repositories."""
    repositories = _registry().repositories()
    if not repositories:
        typer.echo("No repositories are registered.")
        return

    failed = False
    for repository in repositories:
        try:
            state = inspect_repository(repository)
        except RepositoryStatusError as error:
            typer.echo(f"Unable to inspect {repository}: {error}", err=True)
            failed = True
            continue

        working_tree = "clean" if state.clean else _change_summary(state)
        upstream = _upstream_summary(state)
        typer.echo(f"{repository}: {state.branch}; {working_tree}; {upstream}")

    if failed:
        raise typer.Exit(code=1)


def _change_summary(state: RepositoryStatus) -> str:
    changes = []
    if state.staged:
        changes.append(f"{state.staged} staged")
    if state.unstaged:
        changes.append(f"{state.unstaged} unstaged")
    if state.untracked:
        changes.append(f"{state.untracked} untracked")
    return ", ".join(changes)


def _upstream_summary(state: RepositoryStatus) -> str:
    if state.upstream is None:
        return "no upstream"
    if state.ahead == 0 and state.behind == 0:
        return f"up to date with {state.upstream}"
    return f"{state.upstream}: ahead {state.ahead}, behind {state.behind}"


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
