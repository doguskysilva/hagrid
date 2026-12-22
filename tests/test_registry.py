import json
from pathlib import Path

import pytest

from hagrid.config import repository_registry_path
from hagrid.registry import RegistryFormatError, RepositoryRegistry


def test_registry_path_uses_platform_config_directory() -> None:
    assert repository_registry_path().name == "repositories.json"
    assert "hagrid" in repository_registry_path().parts


def test_missing_registry_is_empty(tmp_path: Path) -> None:
    registry = RepositoryRegistry(tmp_path / "config" / "repositories.json")

    assert registry.repositories() == ()


def test_add_normalizes_path_and_ignores_duplicates(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    registry = RepositoryRegistry(tmp_path / "config" / "repositories.json")

    assert registry.add(repository)
    assert not registry.add(repository / ".." / "repo")
    assert registry.repositories() == (repository.resolve(),)


def test_remove_returns_false_for_unknown_repository(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    registry = RepositoryRegistry(tmp_path / "repositories.json")
    registry.add(repository)

    assert not registry.remove(tmp_path / "other")
    assert registry.remove(repository)
    assert registry.repositories() == ()


def test_malformed_registry_has_a_clear_error(tmp_path: Path) -> None:
    path = tmp_path / "repositories.json"
    path.write_text(json.dumps({"version": 2, "repositories": []}), encoding="utf-8")
    registry = RepositoryRegistry(path)

    with pytest.raises(RegistryFormatError, match="Unsupported or invalid"):
        registry.repositories()
