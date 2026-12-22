import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hagrid import cli
from hagrid.registry import RepositoryRegistry
from hagrid.status import inspect_repository, parse_porcelain_status


def _git(repository: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", "-C", str(repository), *arguments],
        check=True,
        capture_output=True,
        text=True,
    )


def test_status_counts_staged_unstaged_and_untracked_files(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    subprocess.run(["git", "init", str(repository)], check=True, capture_output=True)
    _git(repository, "config", "user.name", "Hagrid Tests")
    _git(repository, "config", "user.email", "hagrid-tests@example.invalid")
    (repository / "staged.txt").write_text("initial\n", encoding="utf-8")
    (repository / "unstaged.txt").write_text("initial\n", encoding="utf-8")
    _git(repository, "add", ".")
    _git(repository, "commit", "-m", "initial")

    (repository / "staged.txt").write_text("staged edit\n", encoding="utf-8")
    _git(repository, "add", "staged.txt")
    (repository / "unstaged.txt").write_text("unstaged edit\n", encoding="utf-8")
    (repository / "new.txt").write_text("untracked\n", encoding="utf-8")

    status = inspect_repository(repository)

    assert status.staged == 1
    assert status.unstaged == 1
    assert status.untracked == 1
    assert not status.clean


def test_parser_reads_branch_upstream_and_divergence(tmp_path: Path) -> None:
    output = "\n".join(
        (
            "# branch.oid abc123",
            "# branch.head feature/example",
            "# branch.upstream origin/feature/example",
            "# branch.ab +3 -2",
        )
    )

    status = parse_porcelain_status(tmp_path, output)

    assert status.branch == "feature/example"
    assert status.upstream == "origin/feature/example"
    assert status.ahead == 3
    assert status.behind == 2
    assert status.clean


def test_parser_counts_renamed_and_unmerged_records(tmp_path: Path) -> None:
    output = "\n".join(
        (
            "# branch.head main",
            "2 RM N... 100644 100644 100644 a b R100 new-name\told-name",
            "u UU N... 100644 100644 100644 100644 a b c conflict.txt",
            "? untracked.txt",
        )
    )

    status = parse_porcelain_status(tmp_path, output)

    assert status.staged == 2
    assert status.unstaged == 2
    assert status.untracked == 1


def test_status_command_example_uses_the_hagrid_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = Path(__file__).parents[1].resolve()
    monkeypatch.setattr(
        cli, "repository_registry_path", lambda: tmp_path / "repositories.json"
    )
    RepositoryRegistry(tmp_path / "repositories.json").add(checkout)

    result = CliRunner().invoke(cli.app, ["status"])
    expected_branch = inspect_repository(checkout).branch

    assert result.exit_code == 0
    assert str(checkout) in result.output
    assert f": {expected_branch}; " in result.output
