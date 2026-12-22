import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hagrid import cli
from hagrid.backup import BackupAction, backup_repository
from hagrid.registry import RepositoryRegistry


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


def test_backup_includes_tracked_and_untracked_changes(tmp_path: Path) -> None:
    repository, remote = _repository_with_remote(tmp_path)
    (repository / "tracked.txt").write_text("modified\n", encoding="utf-8")
    (repository / "new.txt").write_text("new\n", encoding="utf-8")

    result = backup_repository(repository, message="test backup", dry_run=False)

    assert result.action is BackupAction.CREATED_PUSHED
    assert set(result.proposed_files) == {
        Path("tracked.txt"),
        Path("new.txt"),
    }
    assert set(
        _git(repository, "show", "--format=", "--name-only", "HEAD").splitlines()
    ) == {"new.txt", "tracked.txt"}
    assert _git(remote, "rev-parse", "refs/heads/main") == _git(
        repository, "rev-parse", "HEAD"
    )


def test_backup_includes_existing_staged_and_unstaged_changes(
    tmp_path: Path,
) -> None:
    repository, remote = _repository_with_remote(tmp_path)
    (repository / "tracked.txt").write_text("staged\n", encoding="utf-8")
    _git(repository, "add", "tracked.txt")
    (repository / "unstaged.txt").write_text("unstaged\n", encoding="utf-8")

    result = backup_repository(repository, message="test backup")

    assert result.action is BackupAction.CREATED_PUSHED
    assert set(result.proposed_files) == {
        Path("tracked.txt"),
        Path("unstaged.txt"),
    }
    assert _git(remote, "rev-parse", "refs/heads/main") == _git(
        repository, "rev-parse", "HEAD"
    )


def test_backup_ignores_ignored_files_and_clean_tree_does_not_push(
    tmp_path: Path,
) -> None:
    repository, remote = _repository_with_remote(tmp_path)
    (repository / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
    (repository / "ignored.txt").write_text("ignored\n", encoding="utf-8")
    (repository / "tracked.txt").write_text("changed\n", encoding="utf-8")

    ignored_result = backup_repository(repository, message="test backup")

    assert ignored_result.action is BackupAction.CREATED_PUSHED
    assert set(ignored_result.proposed_files) == {
        Path(".gitignore"),
        Path("tracked.txt"),
    }
    assert "ignored.txt" not in _git(
        repository, "show", "--format=", "--name-only", "HEAD"
    )

    clean_result = backup_repository(repository, message="should not commit")

    assert clean_result.action is BackupAction.NO_CHANGES
    assert _git(remote, "rev-parse", "refs/heads/main") == _git(
        repository, "rev-parse", "HEAD"
    )


def test_backup_skips_detached_and_missing_upstream(tmp_path: Path) -> None:
    detached, _ = _repository_with_remote(tmp_path)
    _git(detached, "checkout", "--detach")

    detached_result = backup_repository(detached, message="test backup")
    assert detached_result.action is BackupAction.SKIPPED
    assert detached_result.reason == "detached HEAD"

    no_upstream = tmp_path / "no-upstream"
    subprocess.run(
        ["git", "init", "--initial-branch=main", str(no_upstream)],
        check=True,
        capture_output=True,
    )
    _git(no_upstream, "config", "user.name", "Hagrid Tests")
    _git(no_upstream, "config", "user.email", "hagrid-tests@example.invalid")
    (no_upstream / "tracked.txt").write_text("change\n", encoding="utf-8")

    upstream_result = backup_repository(no_upstream, message="test backup")
    assert upstream_result.action is BackupAction.SKIPPED
    assert upstream_result.reason == "no upstream configured"


def test_backup_remote_ahead_is_skipped_after_fetch(tmp_path: Path) -> None:
    repository, remote = _repository_with_remote(tmp_path)
    other = tmp_path / "other"
    subprocess.run(
        ["git", "clone", "--branch", "main", str(remote), str(other)],
        check=True,
        capture_output=True,
    )
    _git(other, "config", "user.name", "Hagrid Tests")
    _git(other, "config", "user.email", "hagrid-tests@example.invalid")
    (other / "remote.txt").write_text("remote\n", encoding="utf-8")
    _git(other, "add", ".")
    _git(other, "commit", "-m", "remote commit")
    _git(other, "push")
    (repository / "tracked.txt").write_text("local\n", encoding="utf-8")
    original_head = _git(repository, "rev-parse", "HEAD")
    original_index = _git(repository, "diff", "--cached", "--name-only")

    result = backup_repository(repository, message="test backup")

    assert result.action is BackupAction.SKIPPED
    assert result.reason == "upstream is ahead or branch has diverged"
    assert _git(repository, "rev-parse", "HEAD") == original_head
    assert _git(repository, "diff", "--cached", "--name-only") == original_index


def test_backup_push_failure_keeps_commit(tmp_path: Path) -> None:
    repository, _ = _repository_with_remote(tmp_path)
    (repository / "tracked.txt").write_text("changed\n", encoding="utf-8")
    _git(
        repository,
        "remote",
        "set-url",
        "--push",
        "origin",
        str(tmp_path / "missing.git"),
    )

    result = backup_repository(repository, message="test backup")

    assert result.action is BackupAction.PUSH_FAILED
    assert _git(repository, "log", "-1", "--format=%s") == "test backup"
    assert result.error


def test_backup_dry_run_lists_files_without_changes(tmp_path: Path) -> None:
    repository, remote = _repository_with_remote(tmp_path)
    (repository / "tracked.txt").write_text("changed\n", encoding="utf-8")
    (repository / "new file.txt").write_text("new\n", encoding="utf-8")
    before_head = _git(repository, "rev-parse", "HEAD")
    before_index = _git(repository, "diff", "--cached", "--binary")
    before_remote = _git(remote, "rev-parse", "refs/heads/main")

    result = backup_repository(repository, message="test backup", dry_run=True)

    assert result.action is BackupAction.DRY_RUN
    assert set(result.proposed_files) == {
        Path("tracked.txt"),
        Path("new file.txt"),
    }
    assert _git(repository, "rev-parse", "HEAD") == before_head
    assert _git(repository, "diff", "--cached", "--binary") == before_index
    assert _git(remote, "rev-parse", "refs/heads/main") == before_remote


def test_backup_cli_repository_filter_and_multiple_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, _ = _repository_with_remote(tmp_path)
    second = tmp_path / "second"
    subprocess.run(
        ["git", "init", "--initial-branch=main", str(second)],
        check=True,
        capture_output=True,
    )
    registry_path = tmp_path / "repositories.json"
    registry = RepositoryRegistry(registry_path)
    registry.add(first)
    registry.add(second)
    monkeypatch.setattr(cli, "repository_registry_path", lambda: registry_path)

    restricted = CliRunner().invoke(
        cli.app, ["backup", "--dry-run", "--repository", str(first)]
    )
    assert restricted.exit_code == 0
    assert "no changes to back up" in restricted.output

    unregistered = CliRunner().invoke(
        cli.app, ["backup", "--repository", str(tmp_path / "missing")]
    )
    assert unregistered.exit_code == 1
    assert "Repository is not registered" in unregistered.output

    multiple = CliRunner().invoke(cli.app, ["backup", "--dry-run"])
    assert multiple.exit_code == 1
    assert str(first) in multiple.output
    assert str(second) in multiple.output
