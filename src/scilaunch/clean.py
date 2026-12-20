"""
Review and delete the example files of a research project created with `scilaunch`.

The project template tags its example files in the project file `.scilaunch` (with their SHA-256 hash at creation).
`scilaunch clean` walks through them in stages (e.g., example data, then literature, then code):
example files that are untouched are deleted after one confirmation per stage.
Example files that the user might have adopted are asked for one by one (default: keep), that is, files that
- were modified since creation,
- are used by other files of the project (e.g., imported), or
- are tracked by git (the examples are left out of the first commit, so tracking them was a deliberate choice).

    scilaunch clean [PROJECT_DIR] [--list] [--yes]
"""

# %% Import
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

import tomli_w

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

MANIFEST_NAME = ".scilaunch"
MANIFEST_HEADER = (
    "# scilaunch project file: https://github.com/SHEscher/scilaunch\n"
    "# [[examples]] lists the example files of the project template (path = SHA-256 at creation).\n"
    "# Run `scilaunch clean` to review and delete them. Remove an entry to keep a file as your own.\n\n"
)

# Files that are searched for references to example files (e.g., imports of an example module)
SOURCE_SUFFIXES = {".py", ".ipynb", ".r", ".rmd", ".qmd", ".jl", ".m", ".sh", ".toml", ".yaml", ".yml", ".cfg"}
SKIP_DIRS = {"venv", "node_modules", "__pycache__", "build", "dist"}  # plus hidden dirs (.venv, .pixi, .git, ...)
SKIP_TOP_DIRS = {"data"}  # large data folders at the project root
MAX_SOURCE_SIZE = 5_000_000  # bytes

BLUE, GREEN, YELLOW, RED, RESET = "\033[34m", "\033[32m", "\033[33m", "\033[31m", "\033[0m"


# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def find_project_root(start: str | Path) -> Path | None:
    """Return the first directory from `start` upwards that contains a `.scilaunch` file (or None)."""
    start = Path(start).resolve()
    for directory in (start, *start.parents):
        if (directory / MANIFEST_NAME).is_file():
            return directory
    return None


def load_manifest(root: Path) -> dict:
    """Load the `.scilaunch` project file."""
    with (root / MANIFEST_NAME).open("rb") as f:
        return tomllib.load(f)


def save_manifest(root: Path, manifest: dict) -> None:
    """Save the `.scilaunch` project file."""
    (root / MANIFEST_NAME).write_text(MANIFEST_HEADER + tomli_w.dumps(manifest), encoding="utf-8")


def is_safe_entry(root: Path, entry: str) -> bool:
    """
    Check whether a path from the project file may be acted on.

    `.scilaunch` travels with clones and is untrusted: an entry must be a relative path without '..' that stays
    inside the project, and no component from the root down to the entry itself may be a symlink
    (e.g., `data/` linked to a real dataset).
    """
    if not isinstance(entry, str) or "\0" in entry:
        return False
    posix, native = PurePosixPath(entry), Path(entry)
    if posix.is_absolute() or native.anchor or not native.parts or ".." in posix.parts or ".." in native.parts:
        return False
    path = root
    for part in native.parts:
        path /= part
        if path.is_symlink():
            return False
    return path.resolve().is_relative_to(root)


def skip_message(entry: str) -> str:
    """Return the message for an entry of the project file that is skipped as unsafe."""
    return f"{YELLOW}Skipped '{entry}': it goes through a symlink or leaves the project.{RESET}"


def file_hash(path: Path) -> str:
    """Return the SHA-256 hash of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tracked_by_git(root: Path, files: list[str]) -> set[str]:
    """Return the given files that are tracked by git (committed or staged); empty if git is not used."""
    if not files:
        return set()
    try:
        result = subprocess.run(  # noqa: S603
            ["git", "-C", str(root), "ls-files", "-z", "--", *files],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:  # git is not installed
        return set()
    if result.returncode != 0:  # e.g., not a git repository
        return set()
    return {file for file in result.stdout.split("\0") if file}


def load_sources(root: Path, exclude: set[str]) -> dict[str, str]:
    """Return the text of the project's source files (code, notebooks, configs), except the excluded files."""
    sources = {}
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
            rel_path = path.relative_to(root).as_posix()
            if (
                path.suffix.lower() in SOURCE_SUFFIXES
                and rel_path not in exclude
                and path.stat().st_size <= MAX_SOURCE_SIZE
            ):
                sources[rel_path] = path.read_text(encoding="utf-8", errors="ignore")
    return sources


def reference_pattern(file: str) -> re.Pattern:
    """Return a regex that matches references to an example file: its file name, or imports of a Python module."""
    path = PurePosixPath(file)
    alternatives = [rf"(?<![\w-]){re.escape(path.name)}"]
    if path.suffix == ".py":
        alternatives.append(rf"\b(?:from|import)\b[^\n]*\b{re.escape(path.stem)}\b")
    return re.compile("|".join(alternatives))


def reasons_to_ask(root: Path, file: str, sha: str, tracked: set[str], sources: dict[str, str]) -> list[str]:
    """Return why the user might have adopted an example file (empty if it is untouched)."""
    reasons = []
    if file_hash(root / file) != sha:
        reasons.append("modified")
    if file in tracked:
        reasons.append("tracked by git")
    pattern = reference_pattern(file)
    users = [source for source, text in sources.items() if pattern.search(text)]
    if users:
        reasons.append(f"used in {', '.join(users[:2])}{', ...' if len(users) > 2 else ''}")  # noqa: PLR2004
    return reasons


def is_leftover(entry: os.DirEntry) -> bool:
    """Check whether a directory entry does not count as content: a `.DS_Store` file or a `__pycache__` folder."""
    if entry.name == ".DS_Store":
        return entry.is_file(follow_symlinks=False)
    if entry.name == "__pycache__" and entry.is_dir(follow_symlinks=False):
        with os.scandir(entry.path) as cached:
            return all(file.is_file(follow_symlinks=False) for file in cached)
    return False


def remove_if_emptied(directory: Path) -> None:
    """Remove a directory (without following symlinks) if nothing but leftovers (see `is_leftover`) is left in it."""
    if directory.is_symlink() or not directory.is_dir():
        return
    with os.scandir(directory) as it:
        entries = list(it)
    if not all(is_leftover(entry) for entry in entries):
        return
    for entry in entries:
        if entry.name == "__pycache__":
            shutil.rmtree(entry.path)  # contains only regular files (see is_leftover)
        else:
            Path(entry.path).unlink()
    directory.rmdir()


def remove_emptied_dirs(root: Path, dirs: list[str], deleted: list[str]) -> None:
    """
    Remove the example directories that this run emptied.

    These are the directories in (or below) the listed example `dirs` that held a deleted file. They are removed
    bottom-up, up to the listed directory, if nothing but leftovers is left in them. Other directories stay,
    even if they are empty (e.g., prepared by the user).
    """
    candidates = set()
    for rel_dir in dirs:
        if not is_safe_entry(root, rel_dir):
            print(skip_message(rel_dir))
            continue
        top = PurePosixPath(rel_dir)
        for file in deleted:
            directory = PurePosixPath(file).parent
            if not directory.is_relative_to(top):
                continue
            candidates.add(directory)
            while directory != top:
                directory = directory.parent
                candidates.add(directory)
    for directory in sorted(candidates, key=lambda d: len(d.parts), reverse=True):
        remove_if_emptied(root / directory)


def confirm(question: str) -> bool:
    """Ask a yes/no question (default: no)."""
    try:
        return input(f"{question} [y/N]: ").strip().lower() in {"y", "yes"}
    except EOFError:
        return False


def delete(root: Path, files: list[str]) -> None:
    """Delete the given files of the project."""
    for file in files:
        (root / file).unlink()
    print(f"{GREEN}  Deleted {len(files)} file(s).{RESET}")


def clean_stage(root: Path, stage: dict, reasons: dict[str, list[str]], yes: bool = False) -> None:
    """
    Delete the example files of one stage after confirmation, and untag the ones the user keeps.

    Untouched files (without reasons) are deleted together after one confirmation (or directly with `yes`).
    Files with reasons (e.g., modified) are asked for one by one; if kept, they count as the user's own files
    (no longer tagged). With `yes`, they are kept but stay tagged.
    """
    deleted = []
    untouched = [file for file, why in reasons.items() if not why]
    if untouched and (yes or confirm(f"  Delete the {len(untouched)} untouched file(s) of this stage?")):
        delete(root, untouched)
        deleted.extend(untouched)
    for file, why in reasons.items():
        if not why:
            continue
        if yes:
            print(f"{YELLOW}  Kept {file} ({', '.join(why)}){RESET}")
        elif confirm(f"  Delete '{file}' ({', '.join(why)})?"):
            delete(root, [file])
            deleted.append(file)
        else:
            del stage["files"][file]
            print(f"  Kept '{file}' as your own file (no longer tagged as example).")
    if deleted:
        remove_emptied_dirs(root, stage.get("dirs", []), deleted)


def update_manifest(root: Path, manifest: dict) -> None:
    """
    Remove entries of example files that do not exist anymore (and empty stages), then save the manifest.

    Unsafe entries (see `is_safe_entry`) are kept unchanged.
    """
    stages = []
    for stage in manifest.get("examples", []):
        stage["files"] = {
            file: sha
            for file, sha in stage.get("files", {}).items()
            if not is_safe_entry(root, file) or (root / file).is_file()
        }
        if stage["files"]:
            stages.append(stage)
    manifest.pop("examples", None)
    if stages:
        manifest["examples"] = stages
    save_manifest(root, manifest)


def clean(project_dir: str | Path = ".", list_only: bool = False, yes: bool = False) -> int:
    """
    Review and delete the example files of a project in stages.

    :param project_dir: Project directory (or any directory within it).
    :param list_only: Only list the example files, do not delete anything.
    :param yes: Delete all untouched example files without asking (keep the others).
    :return: exit code
    """
    root = find_project_root(project_dir)
    if root is None:
        print(f"{RED}No '{MANIFEST_NAME}' file found in '{Path(project_dir).resolve()}' or its parents.{RESET}")
        return 1

    manifest = load_manifest(root)
    all_examples = {file for stage in manifest.get("examples", []) for file in stage.get("files", {})}
    unsafe = sorted(file for file in all_examples if not is_safe_entry(root, file))
    for file in unsafe:
        print(skip_message(file))
    existing = sorted(file for file in all_examples if file not in unsafe and (root / file).is_file())
    stages = [s for s in manifest.get("examples", []) if any(f in existing for f in s.get("files", {}))]
    if not stages:
        print(f"{GREEN}No example files left in '{root.name}'.{RESET}")
        return 0

    tracked = tracked_by_git(root, existing)
    sources = load_sources(root, exclude=all_examples)  # references among example files do not count

    print(f"{BLUE}Example files of '{root.name}' (tagged in {MANIFEST_NAME}):{RESET}")
    for i, stage in enumerate(stages, start=1):
        reasons = {
            file: reasons_to_ask(root, file, sha, tracked, sources)
            for file, sha in stage["files"].items()
            if file in existing
        }
        print(f"\n{BLUE}[{i}/{len(stages)}] {stage['stage']}: {stage.get('description', '')}{RESET}")
        for file, why in sorted(reasons.items(), key=lambda item: bool(item[1])):
            print(f"    {file}" + (f"  {YELLOW}({', '.join(why)}){RESET}" if why else ""))
        if not list_only:
            clean_stage(root, stage, reasons, yes=yes)

    if not list_only:
        update_manifest(root, manifest)
        print(f"\n{GREEN}Done. Updated {MANIFEST_NAME}.{RESET}")
    return 0


def build_clean_parser() -> argparse.ArgumentParser:
    """Build the argument parser for `scilaunch clean`."""
    parser = argparse.ArgumentParser(
        prog="scilaunch clean",
        description="Review and delete the example files of a research project in stages (tagged in .scilaunch).",
    )
    parser.add_argument("project_dir", nargs="?", default=".", help="Project directory (default: current directory)")
    parser.add_argument("-l", "--list", action="store_true", help="Only list the example files")
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Delete all untouched example files without asking (keep modified, used, or git-tracked ones)",
    )
    return parser


def clean_main(argv: list[str] | None = None) -> int:
    """Run `scilaunch clean` from the command line (exits with status 2 on unrecognized arguments)."""
    parser = build_clean_parser()
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error(
            f"unrecognized arguments: {' '.join(unknown)}\n"
            "To create a project in a folder named 'clean', run `scilaunch ./clean` or `scilaunch -o clean`."
        )
    return clean(project_dir=args.project_dir, list_only=args.list, yes=args.yes)


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
