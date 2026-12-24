"""
List what is left to do in a research project created with `scilaunch`.

The project template marks the places that need the user's input with `TODO(scilaunch):` comments
(e.g., the keywords in pyproject.toml). `scilaunch todo` lists them with file and line number.
Once a TODO is done, delete its marker. Other TODO comments are not listed.
After them, it lists the README sections that still need text (see `readme.py`).

In a git repository, the tracked files and the untracked files that are not ignored are searched.
Otherwise, the project folder is searched, except hidden, environment, and build folders, and data/.

    scilaunch todo [PROJECT_DIR] [--check]
"""

# %% Import
from __future__ import annotations

import argparse
import re
from typing import TYPE_CHECKING

from scilaunch.common import MAX_SOURCE_SIZE, find_project_dir, no_project_message, project_files
from scilaunch.readme import readme_report
from scilaunch.style import BLUE, GREEN, RESET

if TYPE_CHECKING:
    from pathlib import Path

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

MARKER = "TODO(scilaunch)"
MARKER_PATTERN = re.compile(r"TODO\(scilaunch\):?[ \t]*(.*)")
BINARY_SNIFF_SIZE = 8192  # bytes; files with a NUL byte at the start are treated as binary


# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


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


def todo(project_dir: str | Path = ".", check: bool = False) -> int:
    """
    List what is left to do in a project: the open `TODO(scilaunch)` markers, and the README sections to fill in.

    :param project_dir: Project folder, or a folder within it (see `find_project_dir`).
    :param check: Whether to exit with status 1 if TODOs or README sections are left (e.g., for scripts).
    :return: exit code
    """
    root = find_project_dir(project_dir)
    if root is None:
        print(no_project_message(project_dir, "todo"))
        return 1

    todos = find_todos(root)
    if todos:
        print(f"{BLUE}Open TODOs in '{root.name}' (marked with {MARKER}):{RESET}\n")
        locations = [f"{file}:{number}" for file, number, _ in todos]
        width = max(len(location) for location in locations)
        for location, (_, _, text) in zip(locations, todos, strict=True):
            print(f"    {location:<{width}}  {text}")
        print(f"\nOnce a TODO is done, delete its {MARKER} marker.")
    else:
        print(f"{GREEN}No open {MARKER} markers left in '{root.name}'.{RESET}")
    print()
    empty_sections = readme_report(root)
    return 1 if check and (todos or empty_sections) else 0


def build_todo_parser() -> argparse.ArgumentParser:
    """Build the argument parser for `scilaunch todo`."""
    parser = argparse.ArgumentParser(
        prog="scilaunch todo",
        description=(
            f"List what is left to do in a research project: the open TODOs that the template left (marked with "
            f"{MARKER}), and the README sections that still need text (marked with scilaunch:placeholder)."
        ),
    )
    parser.add_argument("project_dir", nargs="?", default=".", help="Project directory (default: current directory)")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with status 1 if TODOs or README sections are left (e.g., in scripts or CI)",
    )
    return parser


def todo_main(argv: list[str] | None = None) -> int:
    """Run `scilaunch todo` from the command line (exits with status 2 on unrecognized arguments)."""
    parser = build_todo_parser()
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error(
            f"unrecognized arguments: {' '.join(unknown)}\n"
            "To create a project in a folder named 'todo', run `scilaunch new todo`."
        )
    return todo(project_dir=args.project_dir, check=args.check)


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
