# Hagrid

**Who could take better care of my local repositories?**

![Hagrid](./hagrid.jpeg)

Hagrid is a command-line tool for tracking local Git repositories, checking their status, and pushing existing commits to their remotes.

## Requirements

- Python 3.12 or newer
- Git
- [uv](https://docs.astral.sh/uv/)

## Installation

From a Hagrid clone, install the tool for your user:

```console
uv tool install .
```

To work on the source checkout:

```console
uv sync --locked
uv run hagrid --help
```

## Usage

Check the installed version:

```console
hagrid --version
```

Register a repository. The path can point to a subdirectory; Hagrid finds and records the Git root.

```console
hagrid add ~/src/my-project
hagrid list
```

Inspect staged, unstaged, and untracked files, as well as the branch's distance from its upstream:

```console
hagrid status
```

Remove a repository from the registry:

```console
hagrid remove ~/src/my-project
```

Preview synchronization without contacting the remote:

```console
hagrid sync --dry-run
```

Synchronize existing commits:

```console
hagrid sync
```

`sync` fetches from the remote and pushes local commits when the remote has no newer commits. If the local branch is behind or has diverged, Hagrid stops for that repository and asks you to reconcile the branches. The command does not create commits, pull, merge, rebase, or alter uncommitted local files. The `--dry-run` option does not contact remotes; it uses the state from the last fetch.

Create one backup commit from all staged, unstaged, and non-ignored untracked
changes, then push it to the configured upstream:

```console
hagrid backup
hagrid backup --message "End-of-day snapshot"
hagrid backup --repository ~/src/my-project
hagrid backup --dry-run
```

Without `--message`/`-m`, Hagrid uses a timestamped message containing the local
date, time, and UTC offset. `.gitignore` controls which untracked files are
excluded. `backup --dry-run` is read-only and reports the files that would be
staged; it does not fetch or contact remotes.

`backup` fetches before creating a commit and skips a branch that is behind or
has diverged from its upstream. It does not switch branches or pull, merge,
rebase, reset, amend, or force-push. Ignored files are not staged. A clean
working tree creates no empty commit. If pushing a newly created commit fails,
the commit remains in the local branch and Hagrid reports it as local-only.

## Registry

The registry is stored as `repositories.json` in the user's platform-specific configuration directory, selected by `platformdirs`. It contains absolute paths and a format version. Hagrid creates the file when you register the first repository.

Older Hagrid versions stored paths in a `repositories.txt` file in the current directory. Hagrid does not import that file automatically; register those paths again with `hagrid add`.

## Development

The CLI is in `src/hagrid/cli.py`. Registry persistence, Git status inspection, and synchronization are kept in separate modules.

```console
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv build
```

Tests use temporary repositories for controlled Git states and include an integration test against the Hagrid checkout. GitHub Actions runs linting, formatting checks, and tests on Python 3.12, 3.13, and 3.14.

