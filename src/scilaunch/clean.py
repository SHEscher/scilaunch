"""
Review and delete the example files of a research project created with `scilaunch`.

The project template tags its example files in the local file `.scilaunch.examples` (with their SHA-256 hash at
creation), which git ignores, since the example files are not committed either.
`scilaunch clean` walks through them in stages (e.g., example data, then literature, then code):
example files that are untouched are deleted after one confirmation per stage.
Example files that the user might have adopted are asked for one by one (default: keep), that is, files that
- were modified since creation,
- are used by other files of the project (e.g., imported), or
- are tracked by git (the examples are left out of the first commit, so tracking them was a deliberate choice).
Once no example files are left, it offers to remove the notes about them (listed under [[notes]]), e.g., from
README.md, and the example entry of the project's BibTeX file.

    scilaunch clean [PROJECT_DIR] [--list] [--yes]
"""

# %% Import
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import tomllib
from pathlib import Path, PurePosixPath

import tomlkit

from scilaunch.common import (
    EXAMPLES_NAME,
    MANIFEST_NAME,
    MAX_SOURCE_SIZE,
    ask_yes_no,
    find_project_root,
    in_git_repo,
    iter_project_files,
    tracked_by_git,
)
from scilaunch.errors import ScilaunchError
from scilaunch.style import BLUE, GREEN, RED, RESET, YELLOW

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

EXAMPLES_FILE_HEADER = (
    "# Example files of this copy of the project, for `scilaunch clean` (git ignores this file):\n"
    "# https://github.com/SHEscher/scilaunch\n"
)
EXAMPLES_HEADER = (
    "# [[examples]] lists the example files of the project template (path = SHA-256 at creation).\n"
    "# Run `scilaunch clean` to review and delete them. Remove an entry to keep a file as your own.\n"
)
NOTES_HEADER = (
    "# [[notes]] marks the notes about them (e.g., in README.md; SHA-256 of their text), removed once they are gone.\n"
)

# Marker lines around a note about the example files: an HTML comment (e.g., in README.md, invisible in rendered
# Markdown) or a %-comment line (e.g., around the example entry of a BibTeX file, which ignores lines outside entries)
NOTE_OPEN = re.compile(
    r"^[ \t]*(?:<!--[ \t]*scilaunch:examples[ \t]*-->|%[ \t]*scilaunch:examples)[ \t]*\r?$", re.MULTILINE
)
NOTE_CLOSE = re.compile(
    r"^[ \t]*(?:<!--[ \t]*/scilaunch:examples[ \t]*-->|%[ \t]*/scilaunch:examples)[ \t]*\r?$", re.MULTILINE
)

# Files whose notes are example content (e.g., the example entry of the project's BibTeX file): removed without a
# question while untouched, like the example files. Notes in other files (e.g., README.md) are asked for.
EXAMPLE_CONTENT_SUFFIXES = {".bib"}

# Files that are searched for references to example files (e.g., imports of an example module)
SOURCE_SUFFIXES = {".py", ".ipynb", ".r", ".rmd", ".qmd", ".jl", ".m", ".sh", ".toml", ".yaml", ".yml", ".cfg"}
# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def load_toml(path: Path) -> dict:
    """Load a TOML file (empty if it does not exist; raises ScilaunchError if it is no valid TOML)."""
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        msg = f"'{path}' is not valid TOML: {e}\nFix the file (or restore it with git, if tracked)."
        raise ScilaunchError(msg) from e


def load_manifest(root: Path) -> dict:
    """Load the list of example files, `.scilaunch.examples` (empty if missing; ScilaunchError if invalid TOML)."""
    return load_toml(root / EXAMPLES_NAME)


def save_manifest(root: Path, manifest: dict) -> bool:
    """
    Save the list of example files, `.scilaunch.examples` (with header comments for the tables it contains).

    The file is only written if its content changed, since writing it also changes its formatting
    (e.g., comments and line breaks). Once it would be empty, it is deleted.

    :return: whether the file was written (or deleted)
    """
    path = root / EXAMPLES_NAME
    if not manifest:
        if path.exists():
            path.unlink()
            return True
        return False
    try:
        if path.exists() and load_toml(path) == manifest:
            return False
    except ScilaunchError:
        pass  # broken file: write it
    header = EXAMPLES_FILE_HEADER + (EXAMPLES_HEADER if "examples" in manifest else "")
    header += NOTES_HEADER if "notes" in manifest else ""
    path.write_text(header + "\n" + tomlkit.dumps(manifest), encoding="utf-8")
    return True


def check_examples(manifest: dict) -> None:
    """Check the shape of the [[examples]] tables in `.scilaunch.examples` (raises ScilaunchError if broken)."""
    examples = manifest.get("examples", [])
    if not isinstance(examples, list) or not all(isinstance(stage, dict) for stage in examples):
        msg = f"'{EXAMPLES_NAME}' is broken: 'examples' must be a list of tables ([[examples]]). Fix the file."
        raise ScilaunchError(msg)
    for i, stage in enumerate(examples, start=1):
        files, dirs = stage.get("files", {}), stage.get("dirs", [])
        if not isinstance(files, dict) or not all(isinstance(sha, str) for sha in files.values()):
            msg = f"'{EXAMPLES_NAME}' is broken: [[examples]] table {i} needs a table 'files' (path = SHA-256). "
            msg += "Fix the file."
            raise ScilaunchError(msg)
        if not isinstance(dirs, list) or not all(isinstance(d, str) for d in dirs):
            msg = (
                f"'{EXAMPLES_NAME}' is broken: 'dirs' of [[examples]] table {i} must be a list of paths. Fix the file."
            )
            raise ScilaunchError(msg)


def is_safe_entry(root: Path, entry: str) -> bool:
    """
    Check whether a path from the project file may be acted on.

    `.scilaunch` can come with a copy or clone of the project and is untrusted: an entry must be a relative path
    without '..' that stays inside the project, and no component from the root down to the entry itself may be
    a symlink (e.g., `data/` linked to a real dataset).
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


def note_hash(text: str) -> str:
    """
    Return the SHA-256 hash of the text of a note, with whitespace collapsed (rewrapped text counts as untouched).

    The normalization must match the post-generation hook of the project template, which writes the hash.
    """
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


def find_note(text: str) -> tuple[int, int, str] | None:
    """
    Find the note about the example files: the lines from the opening through the closing marker line.

    :return: start and end of the note (incl. the line break after the closing marker) and the text between
             the markers; None unless there is exactly one opening marker followed by exactly one closing marker
    """
    opening, closing = list(NOTE_OPEN.finditer(text)), list(NOTE_CLOSE.finditer(text))
    if len(opening) != 1 or len(closing) != 1 or closing[0].start() < opening[0].end():
        return None
    end = closing[0].end()
    end += 1 if text.startswith("\n", end) else 0
    return opening[0].start(), end, text[opening[0].end() : closing[0].start()]


def cut_note(text: str, start: int, end: int) -> str:
    """Cut the note from `start` to `end` out of the text, and leave one blank line where the two sides meet."""
    before, after = text[:start].splitlines(keepends=True), text[end:].splitlines(keepends=True)
    while before and not before[-1].strip():
        before.pop()
    while after and not after[0].strip():
        after.pop(0)
    if before and after:
        newline = "\r\n" if before[-1].endswith("\r\n") else "\n"
        before.append(newline)
    return "".join(before + after)


def load_sources(root: Path, exclude: set[str]) -> dict[str, str]:
    """
    Return the text of the project's source files (code, notebooks, configs), except the excluded files.

    Files that cannot be read (e.g., a symlink to a missing file, or no permission) are skipped.
    """
    sources = {}
    for rel_path, path in iter_project_files(root):
        if path.suffix.lower() not in SOURCE_SUFFIXES or rel_path in exclude:
            continue
        try:
            if path.stat().st_size <= MAX_SOURCE_SIZE:
                sources[rel_path] = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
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
    if untouched and (yes or ask_yes_no(f"  Delete the {len(untouched)} untouched file(s) of this stage? [y/N]: ")):
        delete(root, untouched)
        deleted.extend(untouched)
    for file, why in reasons.items():
        if not why:
            continue
        if yes:
            print(f"{YELLOW}  Kept {file} ({', '.join(why)}){RESET}")
        elif ask_yes_no(f"  Delete '{file}' ({', '.join(why)})? [y/N]: "):
            delete(root, [file])
            deleted.append(file)
        else:
            del stage["files"][file]
            print(f"  Kept '{file}' as your own file (no longer tagged as example).")
    if deleted:
        remove_emptied_dirs(root, stage.get("dirs", []), deleted)


def update_manifest(root: Path, manifest: dict) -> bool:
    """
    Remove entries of example files that do not exist anymore (and empty stages), then save the manifest.

    Unsafe entries (see `is_safe_entry`) are kept unchanged. The order of the tables in the file is kept.

    :return: whether the file was written (i.e., its content changed)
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
    if stages:
        manifest["examples"] = stages  # replacing the value keeps the position of the table
    else:
        manifest.pop("examples", None)
    return save_manifest(root, manifest)


def note_name(file: str) -> str:
    """Return how a note in the given file is called in messages (e.g., 'the example entry' in a BibTeX file)."""
    if PurePosixPath(file).suffix.lower() in EXAMPLE_CONTENT_SUFFIXES:
        return "the example entry"
    return "the note about the example files"


def ask_to_remove_note(file: str, body: str, untouched: bool, yes: bool = False) -> bool | None:
    """
    Ask whether to remove the note about the example files from a file (default: no).

    An untouched note is removed directly with `yes`, and so is untouched example content (see
    `EXAMPLE_CONTENT_SUFFIXES`) without `yes`. An edited note is shown before asking; with `yes`, it is kept.

    :return: whether to remove the note; None if it is kept until an interactive run (edited note with `yes`)
    """
    what = note_name(file)
    if untouched:
        if yes or what == "the example entry":
            return True
        return ask_yes_no(f"Remove the note about the example files from {file}? [y/N]: ")
    if yes:
        print(
            f"{YELLOW}{what.capitalize()} in {file} was edited, so it stays. "
            f"Run `scilaunch clean` without --yes to review it.{RESET}"
        )
        return None
    print(f"{what.capitalize()} in {file} was edited:")
    for line in body.strip("\r\n").splitlines():
        print(f"    {line}")
    return ask_yes_no("Remove it anyway? [y/N]: ")


def clean_note(root: Path, note: dict, yes: bool = False) -> bool:
    """
    Offer to remove a note about the example files (e.g., in README.md), which lies between marker lines.

    Nothing is changed if the markers are broken (e.g., one is missing). See `ask_to_remove_note` for the questions.

    :return: whether to keep the entry of the note in the project file (to ask again in a later run)
    """
    file = note.get("file", "")
    if not is_safe_entry(root, file):
        print(skip_message(file))
        return True
    path = root / file
    try:
        # Bytes keep line endings (CRLF) and a BOM as they are
        text = path.read_bytes().decode("utf-8") if path.exists() else ""
    except (OSError, UnicodeDecodeError):
        print(f"{YELLOW}Could not read {file} (as UTF-8 text), so the note about the example files stays.{RESET}")
        return True
    if not NOTE_OPEN.search(text) and not NOTE_CLOSE.search(text):
        return False  # removed by the user (with its markers, or the whole file)
    found = find_note(text)
    if found is None:
        print(
            f"{YELLOW}The markers of the note about the example files in {file} are incomplete or repeated "
            f"(scilaunch:examples ... /scilaunch:examples), so it stays. "
            f"Remove the note by hand.{RESET}"
        )
        return True
    start, end, body = found
    remove = ask_to_remove_note(file, body, untouched=note_hash(body) == note.get("sha256"), yes=yes)
    if remove is None:
        return True
    if remove:
        (root / file).write_bytes(cut_note(text, start, end).encode("utf-8"))
        print(f"{GREEN}Removed {note_name(file)} from {file}.{RESET}")
        if in_git_repo(root):
            print(f"Commit the change to {file} when you are ready.")
    else:
        print(f"Kept {file} as it is.")
    return False


def clean_notes(root: Path, manifest: dict, yes: bool = False) -> None:
    """Offer to remove the notes about the example files once none are left."""
    if "notes" not in manifest:
        return
    kept = [note for note in manifest["notes"] if clean_note(root, note, yes=yes)]
    if kept != manifest["notes"]:
        if kept:
            manifest["notes"] = kept
        else:
            manifest.pop("notes")
        save_manifest(root, manifest)


def nothing_left(root: Path, manifest: dict, list_only: bool = False, yes: bool = False) -> None:
    """Report that no example files are left, untag the ones deleted by hand, and offer to remove the notes."""
    if not (root / EXAMPLES_NAME).exists():
        print(f"{GREEN}No example files listed in '{root.name}' (no {EXAMPLES_NAME} file).{RESET}")
        return
    files = [file for stage in manifest.get("examples", []) for file in stage.get("files", {})]
    skipped = sum(not is_safe_entry(root, file) for file in files)
    if skipped:
        print(f"{GREEN}No example files left to delete in '{root.name}' (skipped entries: {skipped}).{RESET}")
    else:
        print(f"{GREEN}No example files left in '{root.name}'.{RESET}")
    if list_only:
        return
    if "examples" in manifest:
        update_manifest(root, manifest)  # untag example files that were deleted by hand
        if "examples" not in manifest:
            clean_notes(root, manifest, yes=yes)
    elif "notes" in manifest:
        clean_notes(root, manifest, yes=yes)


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
    check_examples(manifest)
    all_examples = {file for stage in manifest.get("examples", []) for file in stage.get("files", {})}
    unsafe = sorted(file for file in all_examples if not is_safe_entry(root, file))
    for file in unsafe:
        print(skip_message(file))
    existing = sorted(file for file in all_examples if file not in unsafe and (root / file).is_file())
    stages = [s for s in manifest.get("examples", []) if any(f in existing for f in s.get("files", {}))]
    if not stages:
        nothing_left(root, manifest, list_only=list_only, yes=yes)
        return 0

    tracked = tracked_by_git(root, existing)
    sources = load_sources(root, exclude=all_examples)  # references among example files do not count

    print(f"{BLUE}Example files of '{root.name}' (tagged in {EXAMPLES_NAME}):{RESET}")
    for i, stage in enumerate(stages, start=1):
        reasons = {
            file: reasons_to_ask(root, file, sha, tracked, sources)
            for file, sha in stage["files"].items()
            if file in existing
        }
        name = stage.get("stage", "Example files")
        print(f"\n{BLUE}[{i}/{len(stages)}] {name}: {stage.get('description', '')}{RESET}")
        for file, why in sorted(reasons.items(), key=lambda item: bool(item[1])):
            print(f"    {file}" + (f"  {YELLOW}({', '.join(why)}){RESET}" if why else ""))
        if not list_only:
            clean_stage(root, stage, reasons, yes=yes)

    if not list_only:
        updated = update_manifest(root, manifest)
        print(f"\n{GREEN}Done." + (f" Updated {EXAMPLES_NAME}." if updated else "") + RESET)
        if "examples" not in manifest:
            clean_notes(root, manifest, yes=yes)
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
            "To create a project in a folder named 'clean', run `scilaunch new clean`."
        )
    return clean(project_dir=args.project_dir, list_only=args.list, yes=args.yes)


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
