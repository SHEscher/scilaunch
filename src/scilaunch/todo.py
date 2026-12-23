"""
List the open TODOs that the template left in a research project created with `scilaunch`.

The project template marks the places that need the user's input with `TODO(scilaunch):` comments
(e.g., the keywords in pyproject.toml). `scilaunch todo` lists them with file and line number.
Once a TODO is done, delete its marker. Other TODO comments are not listed.

In a git repository, the tracked files and the untracked files that are not ignored are searched.
Otherwise, the project folder is searched, except hidden, environment, and build folders, and data/.

    scilaunch todo [PROJECT_DIR]
"""

# %% Import
from __future__ import annotations

import argparse
import re
import subprocess
from typing import TYPE_CHECKING

from scilaunch.clean import (
    MAX_SOURCE_SIZE,
    find_project_dir,
    iter_project_files,
    no_project_message,
)
from scilaunch.style import BLUE, GREEN, RESET

if TYPE_CHECKING:
    from pathlib import Path

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

MARKER = "TODO(scilaunch)"
MARKER_PATTERN = re.compile(r"TODO\(scilaunch\):?[ \t]*(.*)")
BINARY_SNIFF_SIZE = 8192  # bytes; files with a NUL byte at the start are treated as binary


# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def git_files(root: Path) -> list[str]:
    """Return the tracked and the not ignored untracked files of the project (empty if git is not used)."""
    try:
        result = subprocess.run(  # noqa: S603
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:  # git is not installed
        return []
    if result.returncode != 0:  # e.g., not a git repository
        return []
    return sorted({file for file in result.stdout.split("\0") if file})


def project_files(root: Path) -> list[tuple[str, Path]]:
    """
    Return the files to search as (path relative to the root, path).

    The files come from git if it lists any. Otherwise, e.g., if the project folder is ignored by the git repository
    around it, the project folder is walked.
    """
    files = git_files(root)
    if files:
        return [(file, root / file) for file in files]
    return sorted(iter_project_files(root))


def find_todos(root: Path) -> list[tuple[str, int, str]]:
    """
    Find the `TODO(scilaunch)` markers in the project.

    Symlinks, binary files, and large files are skipped.

    :param root: Project root.
    :return: (file relative to the root, line number, text after the marker) for each marker.
    """
    todos = []
    for rel_path, path in project_files(root):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_SOURCE_SIZE:
            continue
        data = path.read_bytes()
        if b"\0" in data[:BINARY_SNIFF_SIZE] or MARKER.encode() not in data:
            continue
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), start=1):
            match = MARKER_PATTERN.search(line)
            if match:
                todos.append((rel_path, number, match.group(1).strip() or line.strip()))
    return todos


def todo(project_dir: str | Path = ".") -> int:
    """
    List the open `TODO(scilaunch)` markers of a project.

    :param project_dir: Project directory (or any directory within it, if the project has a .scilaunch file).
    :return: exit code
    """
    root = find_project_dir(project_dir)
    if root is None:
        print(no_project_message(project_dir, "todo"))
        return 1

    todos = find_todos(root)
    if not todos:
        print(f"{GREEN}No open {MARKER} markers left in '{root.name}'.{RESET}")
        return 0

    print(f"{BLUE}Open TODOs in '{root.name}' (marked with {MARKER}):{RESET}\n")
    locations = [f"{file}:{number}" for file, number, _ in todos]
    width = max(len(location) for location in locations)
    for location, (_, _, text) in zip(locations, todos, strict=True):
        print(f"    {location:<{width}}  {text}")
    print(f"\nOnce a TODO is done, delete its {MARKER} marker.")
    return 0


def build_todo_parser() -> argparse.ArgumentParser:
    """Build the argument parser for `scilaunch todo`."""
    parser = argparse.ArgumentParser(
        prog="scilaunch todo",
        description=f"List the open TODOs that the template left in a research project (marked with {MARKER}).",
    )
    parser.add_argument("project_dir", nargs="?", default=".", help="Project directory (default: current directory)")
    return parser


def todo_main(argv: list[str] | None = None) -> int:
    """Run `scilaunch todo` from the command line (exits with status 2 on unrecognized arguments)."""
    parser = build_todo_parser()
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error(
            f"unrecognized arguments: {' '.join(unknown)}\n"
            "To create a project in a folder named 'todo', run `scilaunch ./todo` or `scilaunch -o todo`."
        )
    return todo(project_dir=args.project_dir)


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
