"""Read-only Git status inspection for managed repositories."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


class RepositoryStatusError(RuntimeError):
    """Raised when Git cannot inspect a registered repository."""


@dataclass(frozen=True, slots=True)
class RepositoryStatus:
    """A snapshot of a repository's working tree and upstream relationship."""

    path: Path
    branch: str
    upstream: str | None
    ahead: int
    behind: int
    staged: int
    unstaged: int
    untracked: int

    @property
    def clean(self) -> bool:
        """Return whether the repository has no local file changes."""
        return self.staged == self.unstaged == self.untracked == 0


def inspect_repository(path: Path) -> RepositoryStatus:
    """Read repository status using Git's stable porcelain v2 format."""
    try:
        result = subprocess.run(
            [
                "git",
                "-C",
                str(path),
                "status",
                "--porcelain=v2",
                "--branch",
                "--untracked-files=all",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as error:
        raise RepositoryStatusError("Git executable was not found") from error

    if result.returncode:
        message = result.stderr.strip() or "git status failed"
        raise RepositoryStatusError(message)
    return parse_porcelain_status(path, result.stdout)


def parse_porcelain_status(path: Path, output: str) -> RepositoryStatus:
    """Parse the branch and file records from `git status --porcelain=v2`."""
    branch = "detached HEAD"
    upstream = None
    ahead = behind = staged = unstaged = untracked = 0

    for line in output.splitlines():
        if line.startswith("# branch.head "):
            branch_name = line.removeprefix("# branch.head ")
            branch = "detached HEAD" if branch_name == "(detached)" else branch_name
        elif line.startswith("# branch.upstream "):
            upstream = line.removeprefix("# branch.upstream ")
        elif line.startswith("# branch.ab "):
            ahead_text, behind_text = line.removeprefix("# branch.ab ").split()
            ahead = int(ahead_text.removeprefix("+"))
            behind = int(behind_text.removeprefix("-"))
        elif line.startswith("? "):
            untracked += 1
        elif line.startswith(("1 ", "2 ", "u ")):
            record = line.split(" ", maxsplit=2)
            status = record[1]
            staged += status[0] != "."
            unstaged += status[1] != "."

    return RepositoryStatus(
        path=path,
        branch=branch,
        upstream=upstream,
        ahead=ahead,
        behind=behind,
        staged=staged,
        unstaged=unstaged,
        untracked=untracked,
    )
