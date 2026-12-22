import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hagrid import cli

runner = CliRunner()


def test_add_registers_git_repository_and_list_shows_it(
    tmp_path: Path, monkeypatch
) -> None:
    repository = tmp_path / "repository with spaces"
    repository.mkdir()
    subprocess.run(["git", "init", str(repository)], check=True, capture_output=True)
    registry_path = tmp_path / "config" / "repositories.json"
    monkeypatch.setattr(cli, "repository_registry_path", lambda: registry_path)

    add_result = runner.invoke(cli.app, ["add", str(repository)])
    list_result = runner.invoke(cli.app, ["list"])

    assert add_result.exit_code == 0
    assert f"Registered repository: {repository}" in add_result.output
    assert list_result.exit_code == 0
    assert str(repository) in list_result.output


def test_add_from_subdirectory_registers_repository_root(
    tmp_path: Path, monkeypatch
) -> None:
    repository = tmp_path / "repository"
    nested = repository / "nested"
    nested.mkdir(parents=True)
    subprocess.run(["git", "init", str(repository)], check=True, capture_output=True)
    monkeypatch.setattr(
        cli, "repository_registry_path", lambda: tmp_path / "repositories.json"
    )

    result = runner.invoke(cli.app, ["add", str(nested)])

    assert result.exit_code == 0
    assert f"Registered repository: {repository}" in result.output


def test_add_rejects_non_repository_directory(tmp_path: Path, monkeypatch) -> None:
    folder = tmp_path / "not-a-repository"
    folder.mkdir()
    monkeypatch.setattr(
        cli, "repository_registry_path", lambda: tmp_path / "repositories.json"
    )

    result = runner.invoke(cli.app, ["add", str(folder)])

    assert result.exit_code == 1
    assert "Not a Git repository" in result.output


def test_add_rejects_duplicate_repository(tmp_path: Path, monkeypatch) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    subprocess.run(["git", "init", str(repository)], check=True, capture_output=True)
    monkeypatch.setattr(
        cli, "repository_registry_path", lambda: tmp_path / "repositories.json"
    )

    first = runner.invoke(cli.app, ["add", str(repository)])
    second = runner.invoke(cli.app, ["add", str(repository)])

    assert first.exit_code == 0
    assert second.exit_code == 1
    assert "already registered" in second.output


def test_remove_unregisters_repository(tmp_path: Path, monkeypatch) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    registry_path = tmp_path / "repositories.json"
    monkeypatch.setattr(cli, "repository_registry_path", lambda: registry_path)
    cli.RepositoryRegistry(registry_path).add(repository)

    result = runner.invoke(cli.app, ["remove", str(repository)])

    assert result.exit_code == 0
    assert "Removed repository" in result.output
    assert cli.RepositoryRegistry(registry_path).repositories() == ()


def test_remove_reports_unregistered_repository(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        cli, "repository_registry_path", lambda: tmp_path / "repositories.json"
    )

    result = runner.invoke(cli.app, ["remove", str(tmp_path / "missing")])

    assert result.exit_code == 1
    assert "is not registered" in result.output


def test_malformed_registry_is_reported_without_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry_path = tmp_path / "repositories.json"
    registry_path.write_text("not JSON", encoding="utf-8")
    monkeypatch.setattr(cli, "repository_registry_path", lambda: registry_path)

    result = runner.invoke(cli.app, ["list"])

    assert result.exit_code == 1
    assert "Repository registry is invalid" in result.output
    assert "Traceback" not in result.output


def test_version_option_prints_installed_version() -> None:
    result = runner.invoke(cli.app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == "Hagrid 0.2.0"
