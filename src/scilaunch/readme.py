"""
Check the README files of a research project created with `scilaunch`.

The project template describes what belongs in a README section in an HTML comment (invisible in rendered Markdown):

    ## Publications

    <!-- scilaunch:placeholder: List publications resulted from this project (including papers, ...) -->

Text written below such a placeholder (up to the next heading) fills the section; the comment can stay.
Hints for the authors (`<!-- scilaunch:hint: ... -->`) can be deleted once they are no longer needed.
`scilaunch readme` lists the sections that are still empty and the hints that are left.

In a git repository, the tracked READMEs and the untracked ones that are not ignored are checked. Otherwise, the
READMEs in the project folder are checked, except in hidden, environment, and build folders, and below data/.

    scilaunch readme [PROJECT_DIR]
"""

# %% Import
from __future__ import annotations

import argparse
import bisect
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from scilaunch.clean import (
    BLUE,
    GREEN,
    MANIFEST_NAME,
    MAX_SOURCE_SIZE,
    NOTE_CLOSE,
    NOTE_OPEN,
    RED,
    RESET,
    SKIP_TOP_DIRS,
    find_project_root,
)
from scilaunch.todo import project_files

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

README_NAME = "README.md"
MARKER = re.compile(r"<!--[ \t]*scilaunch:(placeholder|hint):?(.*?)-->", re.DOTALL)
ANY_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
EXAMPLES_NOTE = re.compile(f"{NOTE_OPEN.pattern}.*?{NOTE_CLOSE.pattern}", re.MULTILINE | re.DOTALL)
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)[ \t]*$")  # ATX heading (outside code blocks)
RULE = re.compile(r"^ {0,3}([-*_])([ \t]*\1){2,}[ \t]*$")  # horizontal rule, e.g., *** before a footer
FENCE = re.compile(r"^ {0,3}(```|~~~)")
MAX_TEXT_WIDTH = 90  # characters of a placeholder or hint shown in the list


# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


@dataclass
class Marker:
    """A `scilaunch:placeholder` or `scilaunch:hint` comment in a README."""

    kind: str  # "placeholder" or "hint"
    line: int  # line number of the comment start (from 1)
    heading: str  # the heading above the comment (empty if there is none)
    text: str  # the text of the comment (whitespace collapsed)
    filled: bool  # placeholders: whether text follows below the comment (up to the next heading)


def clean_heading(title: str) -> str:
    """Return the text of a heading without closing hashes and emphasis markers."""
    return re.sub(r"[*_`]", "", re.sub(r"[ \t]+#+$", "", title)).strip()


def parse_readme(text: str) -> list[Marker]:
    """
    Find the scilaunch placeholders and hints in the text of a README.

    Headings and comments within fenced code blocks are ignored. A placeholder counts as filled if there is text
    between the comment and the next heading or horizontal rule (e.g., before a footer), apart from other comments
    and the note about the example files.
    """
    lines = text.splitlines(keepends=True)
    starts = [0]  # offset of each line
    for line in lines:
        starts.append(starts[-1] + len(line))

    fenced, headings, breaks, fence = [], {}, [], None  # headings: line index -> title; breaks: section ends
    for i, line in enumerate(lines):
        match = FENCE.match(line)
        if fence is None and match:
            fence = match.group(1)
            fenced.append(True)
        elif fence is not None:
            fenced.append(True)
            if line.lstrip().startswith(fence):
                fence = None
        else:
            fenced.append(False)
            heading = HEADING.match(line.rstrip("\r\n"))
            if heading:
                headings[i] = clean_heading(heading.group(1))
            if heading or RULE.match(line.rstrip("\r\n")):
                breaks.append(i)

    markers = []
    for match in MARKER.finditer(text):
        first = bisect.bisect_right(starts, match.start()) - 1  # index of the line with the comment start
        last = bisect.bisect_right(starts, match.end() - 1) - 1
        if fenced[first]:
            continue
        above = [i for i in headings if i < first]
        below = [i for i in breaks if i > last]
        section_end = starts[min(below)] if below else len(text)
        content = ANY_COMMENT.sub("", EXAMPLES_NOTE.sub("", text[match.end() : section_end]))
        markers.append(
            Marker(
                kind=match.group(1),
                line=first + 1,
                heading=headings[max(above)] if above else "",
                text=" ".join(match.group(2).split()),
                filled=bool(content.strip()),
            )
        )
    return markers


def readme_files(root: Path) -> list[tuple[str, Path]]:
    """Return the README files of the project as (path relative to the root, path)."""
    files = {rel_path: path for rel_path, path in project_files(root) if PurePosixPath(rel_path).name == README_NAME}
    for folder in SKIP_TOP_DIRS:  # not walked without git, but its own README belongs to the project
        path = root / folder / README_NAME
        if path.is_file():
            files.setdefault(f"{folder}/{README_NAME}", path)
    return sorted(files.items())


def find_markers(root: Path) -> list[tuple[str, Marker]]:
    """Find the scilaunch placeholders and hints in the READMEs of the project (symlinks and large files skipped)."""
    found = []
    for rel_path, path in readme_files(root):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_SOURCE_SIZE:
            continue
        found.extend((rel_path, marker) for marker in parse_readme(path.read_text(encoding="utf-8", errors="replace")))
    return found


def shorten(text: str, width: int = MAX_TEXT_WIDTH) -> str:
    """Shorten the text to the given width (with an ellipsis)."""
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def print_markers(title: str, entries: list[tuple[str, str]]) -> None:
    """Print a title and the (location, description) entries below it, aligned."""
    width = max(len(location) for location, _ in entries)
    print(f"{BLUE}{title}{RESET}\n")
    for location, description in entries:
        print(f"    {location:<{width}}  {description}")


def find_readme_root(project_dir: str | Path) -> Path | None:
    """Return the project root: the folder with the .scilaunch file, or else the given folder if it has a README."""
    root = find_project_root(project_dir)
    if root is None and (Path(project_dir) / README_NAME).is_file():
        root = Path(project_dir).resolve()
    return root


def readme(project_dir: str | Path = ".") -> int:
    """
    List the README sections of a project that still need text, and the hints for the authors that are left.

    :param project_dir: Project directory (or any directory within it, if the project has a .scilaunch file).
    :return: exit code
    """
    root = find_readme_root(project_dir)
    if root is None:
        print(
            f"{RED}No '{MANIFEST_NAME}' file found in '{Path(project_dir).resolve()}' or its parents, "
            f"and no {README_NAME} in it. Run `scilaunch readme` in the project folder.{RESET}"
        )
        return 1

    markers = find_markers(root)
    placeholders = [(file, m) for file, m in markers if m.kind == "placeholder"]
    empty = [(file, m) for file, m in placeholders if not m.filled]
    hints = [(file, m) for file, m in markers if m.kind == "hint"]
    if not markers:
        print(f"{GREEN}No scilaunch placeholders or hints found in the READMEs of '{root.name}'.{RESET}")
        return 0

    if empty:
        print_markers(
            f"README sections to fill in '{root.name}' (marked with scilaunch:placeholder):",
            [(f"{file}:{m.line}", shorten(f"{m.heading}: {m.text}" if m.heading else m.text)) for file, m in empty],
        )
        print()
    if hints:
        print_markers(
            "Hints for the authors, delete them once no longer needed (marked with scilaunch:hint):",
            [(f"{file}:{m.line}", shorten(m.text)) for file, m in hints],
        )
        print()

    if placeholders and not empty:
        print(f"{GREEN}All {len(placeholders)} README sections are filled.{RESET}")
    elif placeholders:
        print(
            f"{len(placeholders) - len(empty)} of {len(placeholders)} README sections are filled. "
            "Write the text below the placeholder comment (the comment can stay)."
        )
    return 0


def build_readme_parser() -> argparse.ArgumentParser:
    """Build the argument parser for `scilaunch readme`."""
    parser = argparse.ArgumentParser(
        prog="scilaunch readme",
        description=(
            "List the README sections of a research project that still need text (marked with "
            "scilaunch:placeholder), and the hints for the authors that are left (scilaunch:hint)."
        ),
    )
    parser.add_argument("project_dir", nargs="?", default=".", help="Project directory (default: current directory)")
    return parser


def readme_main(argv: list[str] | None = None) -> int:
    """Run `scilaunch readme` from the command line (exits with status 2 on unrecognized arguments)."""
    parser = build_readme_parser()
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error(
            f"unrecognized arguments: {' '.join(unknown)}\n"
            "To create a project in a folder named 'readme', run `scilaunch ./readme` or `scilaunch -o readme`."
        )
    return readme(project_dir=args.project_dir)


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
