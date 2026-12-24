"""
Helpers that several `scilaunch` commands share.

- answers: yes/no values (`to_bool`, `ask_yes_no`) and email addresses (`check_email`)
- files: writing a file atomically (`write_atomically`)
- git: running git with UTF-8 output (`run_git`), and the questions the commands ask git
- projects: finding the project folder (`find_project_dir`) and the files to search in it (`project_files`)
"""

# %% Import
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from scilaunch.errors import ScilaunchError
from scilaunch.style import RED, RESET

if TYPE_CHECKING:
    from collections.abc import Iterator

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

# Project file of a research project created with scilaunch (tracked by git: the template, its version, ...)
MANIFEST_NAME = ".scilaunch"
# Local file with the example files of this copy of the project, for `scilaunch clean` (ignored by git)
EXAMPLES_NAME = ".scilaunch.examples"

# The scilaunch badge and the note for AI assistants mark the main README.md of a project (see `find_project_dir`)
PROJECT_README_MARKER = re.compile(r"shescher\.github\.io/scilaunch|<!--[ \t]*scilaunch:agents", re.IGNORECASE)

# Folders that are not searched when the project folder is walked
SKIP_DIRS = {"venv", "node_modules", "__pycache__", "build", "dist"}  # plus hidden dirs (.venv, .pixi, .git, ...)
SKIP_TOP_DIRS = {"data"}  # large data folders at the project root
MAX_SOURCE_SIZE = 5_000_000  # bytes; larger files are not searched

EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}")


# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def str_to_bool(val: str) -> bool | None:
    """Convert a yes/no answer (e.g., "y", "no", "true", "0") to bool (None if it is none of them)."""
    if val.strip().lower() in {"n", "no", "false", "f", "0", "off"}:
        return False
    if val.strip().lower() in {"y", "yes", "true", "t", "1", "on"}:
        return True
    return None


def int_to_bool(val: float) -> bool | None:
    """Convert 0 or 1 to bool (None for other numbers)."""
    if val == 0:
        return False
    if val == 1:
        return True
    return None


def to_bool(val: object) -> bool | None:
    """Convert a boolean written as string (e.g., "y", "no") or number (0, 1) to bool (None if not possible)."""
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return str_to_bool(val)
    if isinstance(val, (int, float)):
        return int_to_bool(val)
    return None


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    """
    Ask a yes/no question. Enter, an answer that is no yes or no, and a closed input give the default.

    :param prompt: Question, including the choices (e.g., "Delete them? [y/N]: ").
    :param default: Answer for Enter (e.g., True for "[Y/n]").
    """
    try:
        answer = str_to_bool(input(prompt))
    except EOFError:
        return default
    return default if answer is None else answer


def check_email(value: str) -> str:
    """Check an email address roughly (empty is fine), and return it without surrounding spaces."""
    value = value.strip()
    if value and not EMAIL_PATTERN.fullmatch(value):
        msg = f"Invalid email address: {value!r}."
        raise ScilaunchError(msg)
    return value


def write_atomically(path: Path, text: str, newline: str = "\n") -> None:
    """
    Write a text file atomically (as UTF-8): first to a temporary file in the same folder, which then replaces it.

    If the path is a symlink (e.g., into a dotfiles repository), its target is replaced, so the link stays.

    :param path: File to write.
    :param text: Text to write (with LF line breaks).
    :param newline: Line ending in the file (LF or CRLF), the same on all platforms (no translation on Windows).
    """
    target = path.resolve()
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=newline) as f:
            f.write(text)
        if target.exists():
            shutil.copymode(target, tmp)  # mkstemp creates files readable for the owner only
        Path(tmp).replace(target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def run_git(directory: str | Path, *args: str, timeout: float | None = None) -> subprocess.CompletedProcess:
    """
    Run a git command in the given folder (git -C), and capture its output as UTF-8 text.

    :raises OSError: If git is not installed.
    :raises subprocess.TimeoutExpired: If a timeout is given and git takes longer.
    """
    return subprocess.run(  # noqa: S603
        ["git", "-C", str(directory), *args],  # noqa: S607
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=timeout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},  # fail instead of waiting for credentials
    )


def git_lines(directory: str | Path, *args: str, sep: str = "\n") -> list[str] | None:
    """Return the output of a git command split into entries (None if git is not installed or the command fails)."""
    try:
        result = run_git(directory, *args)
    except OSError:  # git is not installed
        return None
    if result.returncode != 0:  # e.g., not a git repository
        return None
    return [entry for entry in result.stdout.split(sep) if entry]


def in_git_repo(directory: str | Path) -> bool:
    """Check whether the folder is (inside) a git repository."""
    return git_lines(directory, "rev-parse", "--is-inside-work-tree") == ["true"]


def git_top_level(directory: str | Path) -> Path | None:
    """Return the top folder of the git repository that contains `directory` (None: no repository, or no git)."""
    lines = git_lines(directory, "rev-parse", "--show-toplevel")
    return Path(lines[0].strip()).resolve() if lines else None


def tracked_by_git(root: Path, files: list[str]) -> set[str]:
    """Return the given files that are tracked by git (committed or staged); empty if git is not used."""
    if not files:
        return set()
    return set(git_lines(root, "ls-files", "-z", "--", *files, sep="\0") or [])


def git_files(root: Path) -> list[str]:
    """Return the tracked and the not ignored untracked files of the project (empty if git is not used)."""
    lines = git_lines(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", sep="\0")
    return sorted(set(lines or []))


def iter_project_files(root: Path) -> Iterator[tuple[str, Path]]:
    """
    Yield the files of the project as (path relative to the root, path).

    Hidden folders (e.g., .git, .venv, .pixi), environment and build folders, and data/ at the root are skipped.
    Symlinked folders are not followed.
    """
    for dirpath, dirnames, filenames in os.walk(root):
        at_root = Path(dirpath) == root
        dirnames[:] = [
            d
            for d in dirnames
            if not d.startswith(".")
            and d not in SKIP_DIRS
            and not d.endswith(".egg-info")
            and not (at_root and d in SKIP_TOP_DIRS)
        ]
        for name in filenames:
            path = Path(dirpath) / name
            yield path.relative_to(root).as_posix(), path


def project_files(root: Path) -> list[tuple[str, Path]]:
    """
    Return the files to search as (path relative to the root, path).

    The files come from git if it lists any. Otherwise, e.g., if the project folder is ignored by the git repository
    around it, the project folder is walked (see `iter_project_files`).
    """
    files = git_files(root)
    if files:
        return [(file, root / file) for file in files]
    return sorted(iter_project_files(root))


def find_project_root(start: str | Path) -> Path | None:
    """Return the first directory from `start` upwards with a `.scilaunch` (or `.scilaunch.examples`) file, or None."""
    start = Path(start).resolve()
    for directory in (start, *start.parents):
        if (directory / MANIFEST_NAME).is_file() or (directory / EXAMPLES_NAME).is_file():
            return directory
    return None


def is_project_readme(directory: Path) -> bool:
    """Check whether `directory` has a README.md with a scilaunch marker (see `PROJECT_README_MARKER`)."""
    try:
        text = (directory / "README.md").read_text(encoding="utf-8", errors="ignore")
    except OSError:  # e.g., no README.md
        return False
    return bool(PROJECT_README_MARKER.search(text))


def find_project_dir(project_dir: str | Path, strict: bool = False) -> Path | None:
    """
    Return the project folder (or None).

    That is the first folder from `project_dir` upwards that contains a `.scilaunch` file, or else whose README.md
    has the scilaunch badge or the note for AI assistants (e.g., in a clone: git does not track `.scilaunch`).

    Unless `strict`, a project without these marks (e.g., from an older template) is found too: the top folder of
    its git repository, or else `project_dir` itself, if it has a README.md.

    :param project_dir: Folder to start from (e.g., a subfolder of the project).
    :param strict: Whether only a folder with a `.scilaunch` file or a marked README.md counts (e.g., before
        a command changes files).
    """
    start = Path(project_dir).resolve()
    root = find_project_root(start)
    if root is None:
        root = next((directory for directory in (start, *start.parents) if is_project_readme(directory)), None)
    if root is None and not strict:
        top = git_top_level(start)
        candidates = [top] if top is not None else []
        root = next((directory for directory in [*candidates, start] if (directory / "README.md").is_file()), None)
    return root


def no_project_message(project_dir: str | Path, command: str, strict: bool = False) -> str:
    """Return the message for a `project_dir` without a project folder (see `find_project_dir`)."""
    if strict:
        return (
            f"{RED}'{Path(project_dir).resolve()}' is not in a scilaunch project: there is no '{MANIFEST_NAME}' file, "
            f"and no README.md with the scilaunch badge, in it or its parents. "
            f"Run `scilaunch {command}` in the project folder.{RESET}"
        )
    return (
        f"{RED}No '{MANIFEST_NAME}' file found in '{Path(project_dir).resolve()}' or its parents, "
        f"and no README.md in it. Run `scilaunch {command}` in the project folder.{RESET}"
    )


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
