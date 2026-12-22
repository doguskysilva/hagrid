"""Command-line interface for managing local Git repositories."""

import subprocess
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer

from hagrid import __version__
from hagrid.backup import (
    BackupAction,
    BackupResult,
    RepositoryBackupError,
    backup_repository,
)
from hagrid.config import repository_registry_path
from hagrid.registry import RegistryFormatError, RepositoryRegistry
from hagrid.status import RepositoryStatus, RepositoryStatusError, inspect_repository
from hagrid.sync import RepositorySyncError, SyncAction, SyncResult, sync_repository

app = typer.Typer(
    add_completion=False,
    help="Keep track of your local Git repositories.",
    no_args_is_help=True,
)


def _version_callback(value: bool | None) -> bool | None:
    if value:
        typer.echo(f"Hagrid {__version__}")
        raise typer.Exit()
    return value


@app.callback()
def _main(
    version: Annotated[
        bool | None,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show the installed Hagrid version.",
        ),
    ] = None,
) -> None:
    """Manage the local repositories registered with Hagrid."""
    del version


def _registry() -> RepositoryRegistry:
    return RepositoryRegistry(repository_registry_path())


def _registry_call[T](operation: Callable[[], T]) -> T:
    try:
        return operation()
    except RegistryFormatError as error:
        typer.echo(f"Repository registry is invalid: {error}", err=True)
        raise typer.Exit(code=1) from error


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

    registered = _registry_call(lambda: _registry().add(repository))
    if not registered:
        typer.echo(f"Repository already registered: {repository}", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"Registered repository: {repository}")


@app.command("list")
def list_repositories() -> None:
    """List registered repositories."""
    repositories = _registry_call(lambda: _registry().repositories())
    if not repositories:
        typer.echo("No repositories are registered.")
        return

    for repository in repositories:
        typer.echo(repository)


@app.command()
def status() -> None:
    """Show working-tree and upstream status for registered repositories."""
    repositories = _registry_call(lambda: _registry().repositories())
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
def sync(
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Show planned actions without contacting remotes.",
        ),
    ] = False,
) -> None:
    """Fetch and push committed changes without creating commits."""
    repositories = _registry_call(lambda: _registry().repositories())
    if not repositories:
        typer.echo("No repositories are registered.")
        return

    failed = False
    for repository in repositories:
        try:
            result = sync_repository(repository, dry_run=dry_run)
        except (RepositoryStatusError, RepositorySyncError) as error:
            typer.echo(f"Synchronization failed for {repository}: {error}", err=True)
            failed = True
            continue

        typer.echo(f"{repository}: {_sync_summary(result, dry_run=dry_run)}")
        if result.action is SyncAction.BLOCKED:
            failed = True

    if failed:
        raise typer.Exit(code=1)


def _sync_summary(result: SyncResult, *, dry_run: bool) -> str:
    if result.action is SyncAction.BLOCKED:
        if result.upstream is None:
            message = "skipped: no upstream configured"
        elif dry_run:
            message = (
                f"skipped: last fetched status shows {result.upstream} is ahead by "
                f"{result.behind} commit(s); remote was not fetched"
            )
        else:
            message = (
                f"skipped: {result.upstream} is ahead by {result.behind} commit(s); "
                "reconcile the branch before pushing"
            )
    elif result.action is SyncAction.DRY_RUN:
        message = (
            f"dry run: would push {result.ahead} commit(s); remote was not fetched"
        )
    elif result.action is SyncAction.PUSHED:
        message = f"pushed {result.ahead} commit(s)"
    else:
        message = f"up to date with {result.upstream}"
        if dry_run:
            message += " according to the last fetch"

    if result.working_tree_dirty:
        message += "; uncommitted changes left untouched"
    return message


@app.command()
def backup(
    message: Annotated[
        str | None,
        typer.Option(
            "--message",
            "-m",
            help="Commit message used for every repository.",
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Report proposed files without changing or contacting Git.",
        ),
    ] = False,
    repository: Annotated[
        Path | None,
        typer.Option(
            "--repository",
            metavar="PATH",
            help="Limit the operation to one registered repository.",
        ),
    ] = None,
) -> None:
    """Create a backup commit and push it to the configured upstream."""
    repositories = _registry_call(lambda: _registry().repositories())
    if repository is not None:
        selected = repository.expanduser().resolve()
        if selected not in repositories:
            typer.echo(f"Repository is not registered: {selected}", err=True)
            raise typer.Exit(code=1)
        repositories = (selected,)

    if not repositories:
        typer.echo("No repositories are registered.")
        return

    commit_message = message or (
        f"Backup by Hagrid on {datetime.now().astimezone():%Y-%m-%d %H:%M:%S %z}"
    )
    failed = False
    for repository_path in repositories:
        try:
            result = backup_repository(
                repository_path,
                message=commit_message,
                dry_run=dry_run,
            )
        except (RepositoryStatusError, RepositoryBackupError) as error:
            typer.echo(f"{repository_path}: backup failed: {error}", err=True)
            failed = True
            continue

        typer.echo(f"{repository_path}: {_backup_summary(result, dry_run=dry_run)}")
        if result.action in (
            BackupAction.SKIPPED,
            BackupAction.PUSH_FAILED,
            BackupAction.FAILED,
        ):
            failed = True
        if dry_run and result.action is BackupAction.DRY_RUN:
            for proposed_file in result.proposed_files:
                typer.echo(f"  would stage: {proposed_file}")

    if failed:
        raise typer.Exit(code=1)


def _backup_summary(result: BackupResult, *, dry_run: bool) -> str:
    del dry_run
    if result.action is BackupAction.DRY_RUN:
        return "would create and push a backup commit"
    if result.action is BackupAction.CREATED_PUSHED:
        return "backup commit created and pushed"
    if result.action is BackupAction.NO_CHANGES:
        return "no changes to back up"
    if result.action is BackupAction.PUSH_FAILED:
        message = "backup commit created, push failed"
        if result.error:
            message += f": {result.error}"
        return message
    if result.action is BackupAction.FAILED:
        message = "backup failed"
        if result.error:
            message += f": {result.error}"
        return message
    if result.reason:
        return f"skipped: {result.reason}"
    return "skipped"


@app.command()
def remove(
    folder: Annotated[Path, typer.Argument(metavar="PATH", resolve_path=True)],
) -> None:
    """Remove a repository from Hagrid's registry."""
    repository = folder.resolve()
    removed = _registry_call(lambda: _registry().remove(repository))
    if not removed:
        typer.echo(f"Repository is not registered: {repository}", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"Removed repository: {repository}")


if __name__ == "__main__":
    app()
