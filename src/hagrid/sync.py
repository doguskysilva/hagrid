"""Safe synchronization of committed repository changes."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from hagrid.status import RepositoryStatus, inspect_repository


class SyncAction(StrEnum):
    """The result of a repository synchronization attempt."""

    ALREADY_UP_TO_DATE = "already_up_to_date"
    BLOCKED = "blocked"
    DRY_RUN = "dry_run"
    PUSHED = "pushed"


class RepositorySyncError(RuntimeError):
    """Raised when Git cannot fetch or push a repository."""


@dataclass(frozen=True, slots=True)
class SyncResult:
    """Outcome for one repository, including any uncommitted file changes."""

    action: SyncAction
    upstream: str | None
    ahead: int = 0
    behind: int = 0
    working_tree_dirty: bool = False


def sync_repository(path: Path, *, dry_run: bool = False) -> SyncResult:
    """Fetch and push existing commits without changing the working tree."""
    status = inspect_repository(path)
    if status.upstream is None:
        return SyncResult(
            action=SyncAction.BLOCKED,
            upstream=None,
            working_tree_dirty=not status.clean,
        )

    if dry_run:
        if status.ahead:
            return _result(SyncAction.DRY_RUN, status)
        if status.behind:
            return _result(SyncAction.BLOCKED, status)
        return _result(SyncAction.ALREADY_UP_TO_DATE, status)

    _run_git(path, "fetch", "--prune")
    status = inspect_repository(path)
    if status.upstream is None or status.behind:
        return _result(SyncAction.BLOCKED, status)
    if not status.ahead:
        return _result(SyncAction.ALREADY_UP_TO_DATE, status)

    _run_git(path, "push")
    return _result(SyncAction.PUSHED, status)


def _result(action: SyncAction, status: RepositoryStatus) -> SyncResult:
    return SyncResult(
        action=action,
        upstream=status.upstream,
        ahead=status.ahead,
        behind=status.behind,
        working_tree_dirty=not status.clean,
    )


def _run_git(path: Path, *arguments: str) -> None:
    try:
        result = subprocess.run(
            ["git", "-C", str(path), *arguments],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as error:
        raise RepositorySyncError("Git executable was not found") from error

    if result.returncode:
        message = result.stderr.strip() or f"git {' '.join(arguments)} failed"
        raise RepositorySyncError(message)
