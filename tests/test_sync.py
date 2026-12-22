import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hagrid import cli
from hagrid.registry import RepositoryRegistry
from hagrid.sync import RepositorySyncError, SyncAction, sync_repository


def _git(repository: Path, *arguments: str) -> str:
    git_directory = (
        ["git", "--git-dir", str(repository)]
        if (repository / "HEAD").is_file()
        else ["git", "-C", str(repository)]
    )
    result = subprocess.run(
        [*git_directory, *arguments],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _repository_with_remote(tmp_path: Path) -> tuple[Path, Path]:
    remote = tmp_path / "remote.git"
    subprocess.run(
        ["git", "init", "--bare", str(remote)], check=True, capture_output=True
    )
    repository = tmp_path / "repository"
    subprocess.run(
        ["git", "init", "--initial-branch=main", str(repository)],
        check=True,
        capture_output=True,
    )
    _git(repository, "config", "user.name", "Hagrid Tests")
    _git(repository, "config", "user.email", "hagrid-tests@example.invalid")
    (repository / "tracked.txt").write_text("initial\n", encoding="utf-8")
    _git(repository, "add", ".")
    _git(repository, "commit", "-m", "initial")
    _git(repository, "remote", "add", "origin", str(remote))
    _git(repository, "push", "--set-upstream", "origin", "main")
    return repository, remote


def _add_local_commit(repository: Path) -> None:
    with (repository / "tracked.txt").open("a", encoding="utf-8") as file:
        file.write("local commit\n")
    _git(repository, "add", "tracked.txt")
    _git(repository, "commit", "-m", "local commit")


def test_sync_pushes_commits_and_leaves_working_tree_changes_alone(
    tmp_path: Path,
) -> None:
    repository, remote = _repository_with_remote(tmp_path)
    _add_local_commit(repository)
    with (repository / "tracked.txt").open("a", encoding="utf-8") as file:
        file.write("uncommitted edit\n")
    local_head = _git(repository, "rev-parse", "HEAD")

    result = sync_repository(repository)

    assert result.action is SyncAction.PUSHED
    assert result.ahead == 1
    assert result.working_tree_dirty
    assert _git(remote, "rev-parse", "refs/heads/main") == local_head
    assert "M tracked.txt" in _git(repository, "status", "--short")


def test_sync_dry_run_does_not_contact_or_update_remote(tmp_path: Path) -> None:
    repository, remote = _repository_with_remote(tmp_path)
    _add_local_commit(repository)
    remote_head = _git(remote, "rev-parse", "refs/heads/main")

    result = sync_repository(repository, dry_run=True)

    assert result.action is SyncAction.DRY_RUN
    assert result.ahead == 1
    assert _git(remote, "rev-parse", "refs/heads/main") == remote_head
    assert _git(repository, "rev-list", "--count", "origin/main..main") == "1"


def test_sync_blocks_when_remote_has_commits_not_in_local_branch(
    tmp_path: Path,
) -> None:
    repository, remote = _repository_with_remote(tmp_path)
    other = tmp_path / "other-clone"
    subprocess.run(
        ["git", "clone", "--branch", "main", str(remote), str(other)],
        check=True,
        capture_output=True,
    )
    _git(other, "config", "user.name", "Hagrid Tests")
    _git(other, "config", "user.email", "hagrid-tests@example.invalid")
    with (other / "tracked.txt").open("a", encoding="utf-8") as file:
        file.write("remote commit\n")
    _git(other, "add", "tracked.txt")
    _git(other, "commit", "-m", "remote commit")
    _git(other, "push")
    original_head = _git(repository, "rev-parse", "HEAD")

    result = sync_repository(repository)

    assert result.action is SyncAction.BLOCKED
    assert result.behind == 1
    assert _git(repository, "rev-parse", "HEAD") == original_head


def test_sync_reports_a_missing_upstream(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    subprocess.run(["git", "init", str(repository)], check=True, capture_output=True)

    result = sync_repository(repository)

    assert result.action is SyncAction.BLOCKED
    assert result.upstream is None


def test_sync_reports_git_failures(tmp_path: Path) -> None:
    repository, _ = _repository_with_remote(tmp_path)
    _add_local_commit(repository)
    _git(
        repository,
        "remote",
        "set-url",
        "--push",
        "origin",
        str(tmp_path / "missing.git"),
    )

    with pytest.raises(
        RepositorySyncError, match="does not appear to be a git repository"
    ):
        sync_repository(repository)


def test_sync_cli_dry_run_uses_registered_repositories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, _ = _repository_with_remote(tmp_path)
    _add_local_commit(repository)
    registry_path = tmp_path / "repositories.json"
    RepositoryRegistry(registry_path).add(repository)
    monkeypatch.setattr(cli, "repository_registry_path", lambda: registry_path)

    result = CliRunner().invoke(cli.app, ["sync", "--dry-run"])

    assert result.exit_code == 0
    assert "would push 1 commit(s)" in result.output
