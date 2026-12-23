"""
Add things to an existing research project created with `scilaunch`.

    scilaunch add author [PROJECT_DIR]    add an author (asks for the name, and optionally email, ORCID, affiliation)

An author is added wherever the project lists its authors:
- `CITATION.cff` (`authors`, with ORCID and affiliation, see https://citation-file-format.github.io),
- `pyproject.toml` (`authors`, and on request also `maintainers`), and
- the `Author(s):` line at the top of `README.md`.

The files keep their comments and line endings. A file that does not look as expected is left as it is,
and the entry to add by hand is printed instead. The global defaults in `~/.cookiecutterrc` are not changed.
"""

# %% Import
from __future__ import annotations

import argparse
import json
import re
import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING

import tomlkit
import tomlkit.exceptions
import yaml
from tomlkit.items import AoT, Array

from scilaunch import project
from scilaunch.clean import find_project_dir, in_git_repo, no_project_message
from scilaunch.errors import ScilaunchError
from scilaunch.style import BLUE, GREEN, RESET, YELLOW

if TYPE_CHECKING:
    from pathlib import Path

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

README_AUTHORS = re.compile(r"^([ \t]*Author\(s\):[ \t]*)([^\r\n]*?)[ \t]*(?=\r?$)", re.MULTILINE)  # LF or CRLF
ORCID_PATTERN = re.compile(r"^(?:https?://orcid\.org/)?(\d{4}-\d{4}-\d{4}-\d{3}[\dX])$")
CFF_AUTHORS_KEY = re.compile(r"^authors:[ \t]*(#.*)?$")
# Stricter than the email pattern of CITATION.cff (^[\S]+@[\S]+\.[\S]{2,}$), so a checked address is valid there
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}")


# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


@dataclass
class Author:
    """An author of a project (at least one of the given or family names is set)."""

    given_names: str = ""
    family_names: str = ""
    email: str = ""
    orcid: str = ""  # as URL, e.g., https://orcid.org/0000-0002-1825-0097
    affiliation: str = ""

    @property
    def name(self) -> str:
        """Return the full name (given names first)."""
        return f"{self.given_names} {self.family_names}".strip()

    def cff_entry(self) -> dict:
        """Return the author as entry of `authors` in `CITATION.cff` (without empty fields)."""
        fields = {
            "given-names": self.given_names,
            "family-names": self.family_names,
            "email": self.email,
            "orcid": self.orcid,
            "affiliation": self.affiliation,
        }
        return {key: value for key, value in fields.items() if value}


def normalize_orcid(value: str) -> str:
    """
    Check an ORCID iD (e.g., 0000-0002-1825-0097, also as URL), including its check digit.

    :return: the ORCID iD as URL (as `CITATION.cff` expects it), or an empty string for an empty value
    :raises ScilaunchError: If the value is no valid ORCID iD.
    """
    value = value.strip()
    if not value:
        return ""
    match = ORCID_PATTERN.match(value)
    if match is None:
        msg = f"Invalid ORCID iD: {value!r}. It looks like 0000-0002-1825-0097."
        raise ScilaunchError(msg)
    digits = match.group(1).replace("-", "")
    total = 0
    for digit in digits[:-1]:  # ISO 7064 11,2
        total = (total + int(digit)) * 2
    check = (12 - total % 11) % 11
    if digits[-1] != ("X" if check == 10 else str(check)):  # noqa: PLR2004
        msg = f"Invalid ORCID iD: {value!r} (the check digit does not match)."
        raise ScilaunchError(msg)
    return f"https://orcid.org/{match.group(1)}"


def check_email(value: str) -> str:
    """Check an email address roughly (empty is fine), and return it without surrounding spaces."""
    value = value.strip()
    if value and not EMAIL_PATTERN.fullmatch(value):
        msg = f"Invalid email address: {value!r}."
        raise ScilaunchError(msg)
    return value


def read_text(path: Path) -> str:
    """Read a UTF-8 text file without translating its line endings."""
    return path.read_bytes().decode("utf-8")


def write_text(path: Path, text: str) -> None:
    """Write a UTF-8 text file atomically, exactly as given (no translation of line endings)."""
    project._write_atomically(path, text, newline="")  # noqa: SLF001


def newline_of(text: str) -> str:
    """Return the line ending of a text (CRLF if it has any, else LF)."""
    return "\r\n" if "\r\n" in text else "\n"


def yaml_str(value: str) -> str:
    """Return a string as double-quoted YAML scalar."""
    return json.dumps(value, ensure_ascii=False)


@dataclass
class Edit:
    """The planned change of one file: its new text (None: leave it as it is) and what happened, for the report."""

    file: str
    report: str
    status: str  # "added", "listed" (already there), or "skipped"
    new_text: str | None = None


def skipped(file: str, reason: str) -> Edit:
    """Return the edit of a file that stays as it is (`reason` is shown in the report)."""
    return Edit(file, f"{YELLOW}skipped: {reason}{RESET}", "skipped")


def cff_by_hand(reason: str, author: Author) -> Edit:
    """Return the edit of a `CITATION.cff` file that could not be changed, with the entry to add by hand."""
    entry = format_cff_entry(author, "  ", "\n")
    return skipped("CITATION.cff", f"{reason}, add by hand:\n{entry}")


def find_cff_authors(lines: list[str]) -> tuple[int, int] | None:
    """
    Find the list under `authors:` in the lines of a `CITATION.cff` file (in block style).

    :return: index of its last line and the indentation of its dashes, or None if not found
    """
    start = next((i for i, line in enumerate(lines) if CFF_AUTHORS_KEY.match(line.rstrip("\r\n"))), None)
    if start is None:
        return None
    last, dash_indent = None, None
    for i in range(start + 1, len(lines)):
        stripped = lines[i].strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(lines[i]) - len(lines[i].lstrip(" "))
        if indent == 0 and not stripped.startswith("-"):
            break  # the next top-level key
        if stripped.startswith("-") and dash_indent is None:
            dash_indent = indent
        last = i
    return None if last is None or dash_indent is None else (last, dash_indent)


def is_same_person(entry: object, author: Author) -> bool:
    """Check whether an entry of `authors` in `CITATION.cff` has the author's given and family names."""
    return isinstance(entry, dict) and (
        str(entry.get("given-names", "")).casefold(),
        str(entry.get("family-names", "")).casefold(),
    ) == (author.given_names.casefold(), author.family_names.casefold())


def citation_edit(text: str, author: Author) -> Edit:
    """Plan to add the author to `authors` in `CITATION.cff` (as text, so comments stay; the result is checked)."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        data = None
    authors = data.get("authors") if isinstance(data, dict) else None
    if not isinstance(authors, list) or not authors:
        return cff_by_hand("no list of authors found", author)
    if any(is_same_person(entry, author) for entry in authors):
        return Edit("CITATION.cff", "already listed", "listed")

    lines = text.splitlines(keepends=True)
    found = find_cff_authors(lines)
    if found is None:  # e.g., `authors: [...]` in flow style
        return cff_by_hand("unusual format", author)
    last, dash_indent = found
    newline = newline_of(text)
    if not lines[last].endswith(("\n", "\r")):
        lines[last] += newline
    lines.insert(last + 1, format_cff_entry(author, " " * dash_indent, newline))
    new_text = "".join(lines)
    try:
        new_authors = yaml.safe_load(new_text)["authors"]
    except (yaml.YAMLError, KeyError, TypeError):
        new_authors = None
    if new_authors != [*authors, author.cff_entry()]:
        return cff_by_hand("unusual format", author)
    return Edit("CITATION.cff", "added to authors", "added", new_text)


def format_cff_entry(author: Author, indent: str, newline: str) -> str:
    """Return the author as YAML list item for `authors` in `CITATION.cff`."""
    items = list(author.cff_entry().items())
    lines = [f"{indent}- {items[0][0]}: {yaml_str(items[0][1])}"]
    lines += [f"{indent}  {key}: {yaml_str(value)}" for key, value in items[1:]]
    return newline.join(lines) + newline


def pyproject_fields(author: Author) -> str:
    """Return the author as TOML key-value pairs (name, and email if given)."""
    fields = f"name = {json.dumps(author.name, ensure_ascii=False)}"
    if author.email:
        fields += f", email = {json.dumps(author.email, ensure_ascii=False)}"
    return fields


def append_to_list(entries: Array | AoT, author: Author, newline: str) -> None:
    """Append the author to `authors` or `maintainers`: an array of inline tables, or an array of tables."""
    if isinstance(entries, AoT):  # [[project.authors]]
        blank_after = bool(entries) and entries[-1].as_string().endswith(newline * 2)
        if entries and not blank_after:
            entries[-1].add(tomlkit.ws(newline))  # a blank line between the tables
        table = tomlkit.table()
        table["name"] = author.name
        if author.email:
            table["email"] = author.email
        if blank_after:
            table.add(tomlkit.ws(newline))  # keep the blank line before what follows
        entries.append(table)
    else:
        entries.append(tomlkit.parse(f"entry = {{ {pyproject_fields(author)} }}")["entry"])


def pyproject_edit(text: str, author: Author, maintainer: bool) -> Edit:
    """Plan to add the author to `authors` (and to `maintainers`, if wanted) in `[project]` of `pyproject.toml`."""
    doc = tomlkit.parse(text)
    table = doc["project"]
    dynamic = table.get("dynamic", [])
    done, status = [], "skipped"
    for key in ("authors", "maintainers") if maintainer else ("authors",):
        entries = table.get(key)
        if isinstance(dynamic, list) and key in dynamic:
            done.append(f"{YELLOW}{key} skipped (listed in 'dynamic', i.e., set by the build tool){RESET}")
            continue
        if entries is None and key == "maintainers":
            done.append(f"{YELLOW}maintainers skipped (no list yet; add one by hand to keep all maintainers){RESET}")
            continue
        if entries is None:
            table[key] = entries = tomlkit.array()
        if not isinstance(entries, (Array, AoT)):
            done.append(f"{YELLOW}{key} skipped (no list), add by hand: {{ {pyproject_fields(author)} }}{RESET}")
            continue
        if any(
            str(entry.get("name", "")).casefold() == author.name.casefold()
            for entry in entries
            if hasattr(entry, "get")
        ):
            done.append(f"already in {key}")
            status = "listed" if status == "skipped" else status
            continue
        append_to_list(entries, author, newline_of(text))
        done.append(f"added to {key}")
        status = "added"
    new_text = tomlkit.dumps(doc)
    if newline_of(text) == "\r\n":
        new_text = re.sub(r"(?<!\r)\n", "\r\n", new_text)  # tomlkit writes LF for new lines
    if new_text == text:
        return Edit("pyproject.toml", ", ".join(done), status)
    tomllib.loads(new_text)  # tomlkit writes valid TOML; this guards against surprises before writing
    return Edit("pyproject.toml", ", ".join(done), status, new_text)


def readme_edit(text: str, author: Author) -> Edit:
    """Plan to add the author to the `Author(s):` line at the top of `README.md`."""
    match = README_AUTHORS.search(text)
    if match is None:
        return skipped("README.md", f"no 'Author(s):' line found, add {author.name} by hand")
    names = [name.strip() for name in match.group(2).split(",") if name.strip()]
    if author.name.casefold() in (name.casefold() for name in names):
        return Edit("README.md", "already listed", "listed")
    prefix = match.group(1) if match.group(1).endswith((" ", "\t")) else match.group(1) + " "
    line = prefix + ", ".join([*names, author.name])
    return Edit(
        "README.md", "added to the Author(s) line", "added", text[: match.start()] + line + text[match.end() :]
    )


def plan_edit(path: Path, plan, *args) -> Edit:
    """Read a file and plan its change with `plan(text, *args)` (files that are no UTF-8 text are skipped)."""
    try:
        text = read_text(path)
    except UnicodeDecodeError:
        return skipped(path.name, "no UTF-8 text")
    except OSError as e:
        return skipped(path.name, f"cannot be read ({e.strerror})")
    try:
        return plan(text, *args)
    except tomlkit.exceptions.TOMLKitError as e:
        return skipped(path.name, f"cannot be parsed ({e})")


def ask(prompt: str, check=None) -> str:
    """Ask for a value until it passes `check` (a function that returns the checked value or raises)."""
    while True:
        answer = input(prompt).strip()
        if check is None:
            return answer
        try:
            return check(answer)
        except ScilaunchError as e:
            print(f"{YELLOW}  {e}{RESET}")


def ask_author(with_citation: bool) -> Author:
    """Ask for the name, email, and (if there is a `CITATION.cff` file) the ORCID iD and affiliation of an author."""
    while True:
        author = Author(given_names=ask("Given name(s): "), family_names=ask("Family name(s): "))
        if author.name:
            break
        print(f"{YELLOW}  Enter at least a given or a family name.{RESET}")
    print("The following entries are optional (press Enter to skip). They end up in files that are usually shared,")
    print("so add someone's email or ORCID iD only with their consent.")
    author.email = ask("Email: ", check_email)
    if with_citation:
        author.orcid = ask("ORCID iD (e.g., 0000-0002-1825-0097): ", normalize_orcid)
        author.affiliation = ask("Affiliation: ")
    return author


def has_project_table(path: Path) -> bool:
    """Check whether a `pyproject.toml` file exists and has a `[project]` table."""
    if not path.is_file():
        return False
    try:
        return isinstance(tomllib.loads(read_text(path)).get("project"), dict)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError):
        return False


def ask_maintainer(author: Author) -> bool:
    """Ask whether to add the author to `maintainers` too (default: yes)."""
    answer = input(f"Also add {author.name} as maintainer (pyproject.toml)? [Y/n]: ").strip().lower()
    return answer not in ("n", "no")


def print_report(root: Path, author: Author, edits: list[Edit]) -> None:
    """Print what happened per file, and what is left to do."""
    print(f"\n{GREEN}{author.name}:{RESET}")
    width = max(len(edit.file) for edit in edits)
    for edit in edits:
        print(f"    {edit.file:<{width}}  {edit.report}")
    if any(
        "TODO(scilaunch)" in line and "co-author" in line
        for path in (root / "CITATION.cff", root / "pyproject.toml")
        if path.is_file()
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()
    ):
        print("\nOnce all authors are added, delete the TODO(scilaunch) markers about them (see `scilaunch todo`).")
    if in_git_repo(root) and any(edit.new_text is not None for edit in edits):
        print("Commit the changes when you are ready.")


def plan_edits(root: Path, author: Author, maintainer: bool, with_pyproject: bool) -> list[Edit]:
    """Plan the changes of CITATION.cff, pyproject.toml (if it has a [project] table), and README.md."""
    edits = []
    if (root / "CITATION.cff").is_file():
        edits.append(plan_edit(root / "CITATION.cff", citation_edit, author))
    if with_pyproject:
        edits.append(plan_edit(root / "pyproject.toml", pyproject_edit, author, maintainer))
    if (root / "README.md").is_file():
        edits.append(plan_edit(root / "README.md", readme_edit, author))
    return edits


def add_author(project_dir: str | Path = ".", author: Author | None = None, maintainer: bool | None = None) -> int:
    """
    Add an author to a project (see the module docstring for the files).

    All changes are planned first and written at the end, so a file that cannot be changed leaves the others as
    they are planned (not half-written).

    :param project_dir: Project folder, or a folder within it (see `find_project_dir` with `strict`).
    :param author: Author to add (None: ask for it).
    :param maintainer: Whether to add the author to `maintainers` in `pyproject.toml` too (None: ask, if asking
        for the author; else yes, since in research projects the maintainers are nearly always authors).
    :return: exit code (1 if the author could not be added to any file)
    """
    root = find_project_dir(project_dir, strict=True)  # files are changed: only in a project made with scilaunch
    if root is None:
        print(no_project_message(project_dir, "add author", strict=True))
        return 1
    citation, pyproject, readme = root / "CITATION.cff", root / "pyproject.toml", root / "README.md"
    with_pyproject = has_project_table(pyproject)
    if not (citation.is_file() or with_pyproject or readme.is_file()):
        print(f"{YELLOW}'{root.name}' has no CITATION.cff, pyproject.toml, or README.md to add an author to.{RESET}")
        return 1

    interactive = author is None
    if interactive:
        print(f"{BLUE}Add an author to '{root.name}':{RESET}")
        author = ask_author(with_citation=citation.is_file())
    if maintainer is None:
        maintainer = ask_maintainer(author) if interactive and with_pyproject else True

    edits = plan_edits(root, author, maintainer=maintainer, with_pyproject=with_pyproject)
    for edit in edits:
        if edit.new_text is not None:
            write_text(root / edit.file, edit.new_text)

    print_report(root, author, edits)
    if all(edit.status == "skipped" for edit in edits):
        print(f"{YELLOW}\n{author.name} was not added. Run `scilaunch add author` in the project folder.{RESET}")
        return 1
    return 0


def build_add_parser() -> argparse.ArgumentParser:
    """Build the argument parser for `scilaunch add`."""
    parser = argparse.ArgumentParser(prog="scilaunch add", description="Add things to an existing research project.")
    things = parser.add_subparsers(dest="thing", metavar="THING", required=True)
    author = things.add_parser(
        "author",
        help="Add an author to CITATION.cff, pyproject.toml, and README.md",
        description=(
            "Add an author to CITATION.cff, pyproject.toml (authors, and maintainers), and the Author(s) line in "
            "README.md. Without names, it asks for the author's details."
        ),
    )
    author.add_argument("project_dir", nargs="?", default=".", help="Project directory (default: current directory)")
    author.add_argument("--given-names", default="", help="Given name(s) of the author")
    author.add_argument("--family-names", default="", help="Family name(s) of the author")
    author.add_argument("--email", default="", help="Email address (optional)")
    author.add_argument("--orcid", default="", help="ORCID iD, e.g., 0000-0002-1825-0097 (optional)")
    author.add_argument("--affiliation", default="", help="Affiliation, e.g., the institute (optional)")
    author.add_argument(
        "--maintainer",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Also add the author to maintainers in pyproject.toml (default: yes; asked if names are not given)",
    )
    return parser


def add_main(argv: list[str] | None = None) -> int:
    """Run `scilaunch add` from the command line (exits with status 2 on wrong arguments)."""
    parser = build_add_parser()
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error(
            f"unrecognized arguments: {' '.join(unknown)}\n"
            "To create a project in a folder named 'add', run `scilaunch new add`."
        )
    author = None
    if args.given_names.strip() or args.family_names.strip():
        author = Author(
            given_names=args.given_names.strip(),
            family_names=args.family_names.strip(),
            email=check_email(args.email),
            orcid=normalize_orcid(args.orcid),
            affiliation=args.affiliation.strip(),
        )
    elif args.email or args.orcid or args.affiliation:
        parser.error("give --given-names or --family-names together with the other details")
    return add_author(args.project_dir, author=author, maintainer=args.maintainer)


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
