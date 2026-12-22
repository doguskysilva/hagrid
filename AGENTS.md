# Instructions for coding agents

## Project conventions

- Target Python 3.12 or newer. Manage dependencies with `uv` and commit changes to `uv.lock` with `pyproject.toml`.
- Keep the Typer interface in `src/hagrid/cli.py`. Keep registry persistence and Git operations in their own modules.
- Use `pathlib.Path` for filesystem paths and pass Git arguments as a list to `subprocess.run`. Do not build shell command strings.
- Follow the practical style in *Fluent Python*: give functions and values clear domain names, use composition and the standard library, and add abstractions only when they clarify a real boundary.
- Use type annotations for public functions and domain data. Prefer Python 3.12 type parameter syntax when a generic is needed. Use frozen, slotted dataclasses for immutable result snapshots.
- Keep errors actionable at the CLI boundary. Do not expose tracebacks for expected user or repository errors.
- Do not create commits for a feature until its relevant tests pass.

## Tests and checks

- Add tests for behavior changes. Use temporary Git repositories and bare remotes for controlled Git states.
- The integration test may inspect the current Hagrid checkout. Do not assume that checkout is clean or attached to a named branch.
- Tests must not depend on public network access or mutate a real repository's remote.
- Before committing, run:

  ```console
  uv run ruff check .
  uv run ruff format --check .
  uv run pytest
  uv build
  ```

## Pull requests

- Open changes against `main` and keep each implementation in its own commit.
- If using stacked pull requests, after a parent merges, retarget the next pull request to `main` and update its branch before merging it.
