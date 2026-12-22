"""Create and push backups of registered repositories."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from hagrid.status import inspect_repository


class BackupAction(StrEnum):
    """The result of a repository backup attempt."""

    CREATED_PUSHED = "created_pushed"
    DRY_RUN = "dry_run"
    NO_CHANGES = "no_changes"
    SKIPPED = "skipped"
    PUSH_FAILED = "push_failed"
    FAILED = "failed"


class RepositoryBackupError(RuntimeError):
    """Raised when Git cannot perform a repository backup operation."""


@dataclass(frozen=True, slots=True)
class BackupResult:
    """A snapshot of the outcome for one repository."""

    action: BackupAction
    upstream: str | None = None
    branch: str = "detached HEAD"
    proposed_files: tuple[Path, ...] = ()
    error: str | None = None
    reason: str | None = None


def backup_repository(
    path: Path,
    *,
    message: str,
    dry_run: bool = False,
) -> BackupResult:
    """Create and push a backup commit for a repository."""
    status = inspect_repository(path)
    if status.branch == "detached HEAD":
        return BackupResult(
            action=BackupAction.SKIPPED,
            branch=status.branch,
            reason="detached HEAD",
        )
    if status.upstream is None:
        return BackupResult(
            action=BackupAction.SKIPPED,
            branch=status.branch,
            reason="no upstream configured",
        )
    if dry_run:
        if status.behind:
            return BackupResult(
                action=BackupAction.SKIPPED,
                upstream=status.upstream,
                branch=status.branch,
                reason="upstream is ahead or branch has diverged",
            )
        if status.clean:
            return BackupResult(
                action=BackupAction.NO_CHANGES,
                upstream=status.upstream,
                branch=status.branch,
            )
        return BackupResult(
            action=BackupAction.DRY_RUN,
            upstream=status.upstream,
            branch=status.branch,
            proposed_files=_list_changes(path),
        )

    _run_git(path, "fetch", "--prune")
    status = inspect_repository(path)
    if status.branch == "detached HEAD":
        return BackupResult(
            action=BackupAction.SKIPPED,
            branch=status.branch,
            reason="detached HEAD",
        )
    if status.upstream is None:
        return BackupResult(
            action=BackupAction.SKIPPED,
            branch=status.branch,
            reason="no upstream configured",
        )
    if status.behind:
        return BackupResult(
            action=BackupAction.SKIPPED,
            upstream=status.upstream,
            branch=status.branch,
            reason="upstream is ahead or branch has diverged",
        )
    if status.clean:
        return BackupResult(
            action=BackupAction.NO_CHANGES,
            upstream=status.upstream,
            branch=status.branch,
        )

    proposed_files = _list_changes(path)
    commit_result = _run_git_result(path, "add", "-A", "--", ".")
    if commit_result.returncode:
        return BackupResult(
            action=BackupAction.FAILED,
            upstream=status.upstream,
            branch=status.branch,
            proposed_files=proposed_files,
            error=_git_error(commit_result, "git add failed"),
        )

    commit_result = _run_git_result(path, "commit", "-m", message)
    if commit_result.returncode:
        return BackupResult(
            action=BackupAction.FAILED,
            upstream=status.upstream,
            branch=status.branch,
            proposed_files=proposed_files,
            error=_git_error(commit_result, "git commit failed"),
        )

    push_result = _run_git_result(path, "push")
    if push_result.returncode:
        return BackupResult(
            action=BackupAction.PUSH_FAILED,
            upstream=status.upstream,
            branch=status.branch,
            proposed_files=proposed_files,
            error=_git_error(push_result, "git push failed"),
        )

    return BackupResult(
        action=BackupAction.CREATED_PUSHED,
        upstream=status.upstream,
        branch=status.branch,
        proposed_files=proposed_files,
    )


def _list_changes(path: Path) -> tuple[Path, ...]:
    staged = _nul_paths(
        _run_git_result(path, "diff", "--cached", "--name-only", "-z", "HEAD", "--")
    )
    unstaged = _nul_paths(_run_git_result(path, "diff", "--name-only", "-z", "--"))
    untracked = _nul_paths(
        _run_git_result(path, "ls-files", "--others", "--exclude-standard", "-z")
    )
    return tuple(dict.fromkeys((*staged, *unstaged, *untracked)))


def _nul_paths(result: subprocess.CompletedProcess[bytes]) -> tuple[Path, ...]:
    if result.returncode:
        return ()
    return tuple(
        Path(item.decode("utf-8", errors="surrogateescape"))
        for item in result.stdout.split(b"\0")
        if item
    )


def _run_git(path: Path, *arguments: str) -> None:
    result = _run_git_result(path, *arguments)
    if result.returncode:
        message = f"git {' '.join(arguments)} failed"
        raise RepositoryBackupError(_git_error(result, message))


def _run_git_result(path: Path, *arguments: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", "-C", str(path), *arguments],
            check=False,
            capture_output=True,
        )
    except FileNotFoundError as error:
        raise RepositoryBackupError("Git executable was not found") from error


def _git_error(result: subprocess.CompletedProcess[bytes], fallback: str) -> str:
    message = result.stderr.decode("utf-8", errors="replace").strip()
    return message or fallback
