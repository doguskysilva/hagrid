"""Platform-specific locations used by Hagrid."""

from pathlib import Path

from platformdirs import user_config_path


def repository_registry_path() -> Path:
    """Return the path to the user's repository registry."""
    return user_config_path("hagrid", appauthor=False) / "repositories.json"
