import tomllib
from pathlib import Path


def test_project_metadata_and_quality_tools_are_configured() -> None:
    project_file = Path(__file__).parents[1] / "pyproject.toml"
    config = tomllib.loads(project_file.read_text(encoding="utf-8"))

    assert config["project"]["name"] == "hagrid"
    assert config["project"]["requires-python"] == ">=3.12"
    runtime_dependencies = {
        dependency.split(">", maxsplit=1)[0]
        for dependency in config["project"]["dependencies"]
    }
    assert {"platformdirs", "typer"} <= runtime_dependencies
    assert {"pytest", "ruff"} <= {
        dependency.split(">", maxsplit=1)[0]
        for dependency in config["dependency-groups"]["dev"]
    }
