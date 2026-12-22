"""Persistent storage for the repositories managed by Hagrid."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path


class RegistryFormatError(ValueError):
    """Raised when the repository registry is malformed or unsupported."""


@dataclass(frozen=True)
class RepositoryRegistry:
    """A JSON-backed registry of local Git repository paths."""

    path: Path

    def repositories(self) -> tuple[Path, ...]:
        """Return registered repositories in insertion order."""
        if not self.path.exists():
            return ()

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RegistryFormatError(
                f"Cannot read registry at {self.path}: {error}"
            ) from error

        if (
            not isinstance(data, dict)
            or data.get("version") != 1
            or not isinstance(data.get("repositories"), list)
            or not all(isinstance(item, str) for item in data["repositories"])
        ):
            raise RegistryFormatError(
                f"Unsupported or invalid registry format: {self.path}"
            )

        return tuple(Path(item) for item in data["repositories"])

    def add(self, repository: Path) -> bool:
        """Register a repository, returning false if it is already present."""
        resolved = repository.expanduser().resolve()
        repositories = list(self.repositories())
        if resolved in repositories:
            return False

        self._write([*repositories, resolved])
        return True

    def remove(self, repository: Path) -> bool:
        """Unregister a repository, returning false if it was not present."""
        resolved = repository.expanduser().resolve()
        repositories = list(self.repositories())
        if resolved not in repositories:
            return False

        self._write([item for item in repositories if item != resolved])
        return True

    def _write(self, repositories: list[Path]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "repositories": [str(repository) for repository in repositories],
        }

        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                delete=False,
            ) as file:
                temporary_path = Path(file.name)
                json.dump(payload, file, indent=2)
                file.write("\n")
            os.replace(temporary_path, self.path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
