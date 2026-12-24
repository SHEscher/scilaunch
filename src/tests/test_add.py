"""
Tests for scilaunch.add (`scilaunch add author`).

Run with:

    pytest src/tests/test_add.py

"""

# %% Import
import sys
import tomllib

import pytest
import yaml
from scilaunch import add, common, main
from scilaunch.errors import ScilaunchError

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

README = "# Project\n\n    Period:     2026-12 - ...\n\n    Author(s):  Jane Doe\n    Contact:    jane@example.org\n"
PYPROJECT = (
    "[project]\n"
    'name = "proj"\n'
    "authors = [  # TODO(scilaunch): add co-authors (e.g., with `scilaunch add author`)\n"
    '    { name = "Jane Doe", email = "jane@example.org" },\n'
    "]\n"
    "maintainers = [\n"
    '    { name = "Jane Doe", email = "jane@example.org" },\n'
    "]\n"
    'keywords = ["a"] # TODO(scilaunch): change to actual keywords\n'
)
CITATION = (
    "# How to cite this project\n"
    "# TODO(scilaunch): add co-authors (e.g., with `scilaunch add author`), and the ORCID iDs and affiliations\n"
    "cff-version: 1.2.0\n"
    'message: "If you use this project, please cite it as below."\n'
    'title: "Project"\n'
    "authors:\n"
    '  - given-names: "Jane"\n'
    '    family-names: "Doe"\n'
    '    email: "jane@example.org"\n'
)
MAX = add.Author(given_names="Max", family_names="Mustermann", email="max@example.org")


@pytest.fixture
def project(tmp_path):
    """Create a project with README.md, pyproject.toml, and CITATION.cff (like the comprehensive template)."""
    # newline="\n": the files have LF line endings on all platforms (no translation to CRLF on Windows)
    (tmp_path / "README.md").write_text(README, encoding="utf-8", newline="\n")
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8", newline="\n")
    (tmp_path / "CITATION.cff").write_text(CITATION, encoding="utf-8", newline="\n")
    (tmp_path / ".scilaunch").write_text('[template]\nname = "research-project"\n', encoding="utf-8")
    return tmp_path


def answers(monkeypatch, *replies):
    """Answer the next input() calls with the given replies (fails if more are asked)."""
    replies = iter(replies)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(replies))


def no_input(monkeypatch):
    """Make any input() call fail."""

    def fail(_prompt=""):
        msg = "unexpected question"
        raise AssertionError(msg)

    monkeypatch.setattr("builtins.input", fail)


def project_table(project):
    """Return the [project] table of the project's pyproject.toml."""
    return tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def cff_authors(project):
    """Return the authors in the project's CITATION.cff."""
    return yaml.safe_load((project / "CITATION.cff").read_text(encoding="utf-8"))["authors"]


# %% Tests >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def test_add_author_to_all_files(project, monkeypatch, capsys):
    """Test that an author is added to all three files (and as maintainer by default), keeping the comments."""
    no_input(monkeypatch)
    assert add.add_author(project, author=MAX) == 0
    out = capsys.readouterr().out
    assert "added to authors, added to maintainers" in out
    assert "delete the TODO(scilaunch) markers" in out

    assert cff_authors(project)[-1] == {"given-names": "Max", "family-names": "Mustermann", "email": "max@example.org"}
    table = project_table(project)
    assert table["authors"][-1] == {"name": "Max Mustermann", "email": "max@example.org"}
    assert table["maintainers"][-1] == {"name": "Max Mustermann", "email": "max@example.org"}
    assert "    Author(s):  Jane Doe, Max Mustermann\n" in (project / "README.md").read_text(encoding="utf-8")

    pyproject = (project / "pyproject.toml").read_text(encoding="utf-8")
    assert "authors = [  # TODO(scilaunch): add co-authors" in pyproject
    assert '    { name = "Max Mustermann", email = "max@example.org" },\n]' in pyproject  # one entry per line
    assert "# TODO(scilaunch): add co-authors" in (project / "CITATION.cff").read_text(encoding="utf-8")


def test_add_author_without_maintainer_and_twice(project):
    """Test --no-maintainer, and that adding the same author again changes nothing."""
    assert add.add_author(project, author=MAX, maintainer=False) == 0
    assert len(project_table(project)["maintainers"]) == 1
    before = {f: (project / f).read_bytes() for f in ("README.md", "pyproject.toml", "CITATION.cff")}
    assert add.add_author(project, author=MAX, maintainer=False) == 0
    assert {f: (project / f).read_bytes() for f in before} == before


def test_add_author_interactive(project, monkeypatch):
    """Test the questions: names, optional details (with ORCID and affiliation), and the maintainer question."""
    # given, family, email (invalid, then empty), ORCID (invalid, then valid), affiliation, maintainer: no
    answers(monkeypatch, "Erika", "Musterfrau", "not-an-email", "", "123", "0000-0002-1694-233X", "Example Inst.", "n")
    assert add.add_author(project) == 0
    assert cff_authors(project)[-1] == {
        "given-names": "Erika",
        "family-names": "Musterfrau",
        "orcid": "https://orcid.org/0000-0002-1694-233X",
        "affiliation": "Example Inst.",
    }
    table = project_table(project)
    assert table["authors"][-1] == {"name": "Erika Musterfrau"}
    assert len(table["maintainers"]) == 1


def test_add_author_needs_a_name(project, monkeypatch, capsys):
    """Test that empty names are asked again."""
    answers(monkeypatch, "", "", "", "Plato", "", "", "", "")
    assert add.add_author(project) == 0
    assert "Enter at least a given or a family name" in capsys.readouterr().out
    assert cff_authors(project)[-1] == {"family-names": "Plato"}


def test_add_author_keeps_crlf(project):
    """Test that files with CRLF line endings keep them."""
    for file in ("README.md", "pyproject.toml", "CITATION.cff"):
        path = project / file
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert add.add_author(project, author=MAX) == 0
    for file in ("README.md", "pyproject.toml", "CITATION.cff"):
        data = (project / file).read_bytes()
        assert b"Mustermann" in data
        assert b"\n" not in data.replace(b"\r\n", b""), file


def test_add_author_lite_project(tmp_path, monkeypatch):
    """Test a project without pyproject.toml: no maintainer question, CITATION.cff and README.md are updated."""
    # A lite project has no .scilaunch file: the scilaunch badge in README.md marks it
    badge = "\n[badge](https://shescher.github.io/scilaunch/)\n"
    (tmp_path / "README.md").write_text(README + badge, encoding="utf-8", newline="\n")
    (tmp_path / "CITATION.cff").write_text(CITATION, encoding="utf-8", newline="\n")
    answers(monkeypatch, "Max", "Mustermann", "", "", "")  # no fifth question about maintainers
    assert add.add_author(tmp_path) == 0
    assert cff_authors(tmp_path)[-1] == {"given-names": "Max", "family-names": "Mustermann"}


def test_add_author_skips_unusual_files(project, capsys):
    """Test that a CITATION.cff in flow style and a README without Author(s) line stay unchanged."""
    citation = 'cff-version: 1.2.0\ntitle: "P"\nauthors: [{given-names: "Jane", family-names: "Doe"}]\n'
    (project / "CITATION.cff").write_text(citation, encoding="utf-8", newline="\n")
    (project / "README.md").write_text("# Project\n", encoding="utf-8", newline="\n")
    assert add.add_author(project, author=MAX) == 0
    out = capsys.readouterr().out
    assert "skipped: unusual format, add by hand" in out
    assert '  - given-names: "Max"\n    family-names: "Mustermann"' in out
    assert "skipped: no 'Author(s):' line found" in out
    assert (project / "CITATION.cff").read_text(encoding="utf-8") == citation
    assert (project / "README.md").read_text(encoding="utf-8") == "# Project\n"
    assert project_table(project)["authors"][-1]["name"] == "Max Mustermann"


def test_add_author_cff_with_unindented_list(project):
    """Test a CITATION.cff whose list items are not indented, followed by another key."""
    citation = 'cff-version: 1.2.0\nauthors:\n- given-names: "Jane"\n  family-names: "Doe"\ntitle: "P"\n'
    (project / "CITATION.cff").write_text(citation, encoding="utf-8", newline="\n")
    assert add.add_author(project, author=MAX) == 0
    text = (project / "CITATION.cff").read_text(encoding="utf-8")
    assert '- given-names: "Max"\n  family-names: "Mustermann"\n  email: "max@example.org"\ntitle: "P"\n' in text


def test_add_author_to_array_of_tables(project):
    """Test that authors given as [[project.authors]] tables get a new table (with the blank line kept)."""
    pyproject = '[project]\nname = "p"\n\n[[project.authors]]\nname = "Jane Doe"\n\n[tool.x]\na = 1\n'
    (project / "pyproject.toml").write_text(pyproject, encoding="utf-8", newline="\n")
    assert add.add_author(project, author=MAX) == 0
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    assert '[[project.authors]]\nname = "Max Mustermann"\nemail = "max@example.org"\n\n[tool.x]' in text
    assert project_table(project)["authors"][-1]["name"] == "Max Mustermann"


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_add_author_to_array_of_tables_at_the_end(project, newline):
    """Test a blank line between the tables, and the line endings of the file, for [[project.authors]] at the end."""
    pyproject = '[project]\nname = "p"\n\n[[project.authors]]\nname = "Jane Doe"\n'.replace("\n", newline)
    (project / "pyproject.toml").write_bytes(pyproject.encode())
    assert add.add_author(project, author=MAX, maintainer=False) == 0
    expected = '[[project.authors]]\nname = "Jane Doe"\n\n[[project.authors]]\nname = "Max Mustermann"\n'
    data = (project / "pyproject.toml").read_bytes().decode()
    assert expected.replace("\n", newline) in data
    assert "\n" not in data.replace(newline, "")


def test_add_author_skips_dynamic_and_missing_maintainers(project, capsys):
    """Test that dynamic authors are not set statically, and a missing maintainers list is not created."""
    pyproject = '[project]\nname = "p"\nversion = "0.1.0"\ndynamic = ["authors"]\n'
    (project / "pyproject.toml").write_text(pyproject, encoding="utf-8", newline="\n")
    assert add.add_author(project, author=MAX) == 0  # CITATION.cff and README.md are updated
    out = capsys.readouterr().out
    assert "authors skipped (listed in 'dynamic'" in out
    assert "maintainers skipped (no list yet" in out
    assert (project / "pyproject.toml").read_text(encoding="utf-8") == pyproject


def test_add_author_with_invalid_maintainers(project, capsys):
    """Test that a maintainers value that is no list does not keep the author out of authors."""
    pyproject = '[project]\nname = "p"\nauthors = [{ name = "Jane Doe" }]\nmaintainers = "Jane Doe"\n'
    (project / "pyproject.toml").write_text(pyproject, encoding="utf-8", newline="\n")
    assert add.add_author(project, author=MAX) == 0
    assert "maintainers skipped (no list)" in capsys.readouterr().out
    table = project_table(project)
    assert table["authors"][-1]["name"] == "Max Mustermann"
    assert table["maintainers"] == "Jane Doe"


def test_add_author_skips_files_that_are_no_utf8(project, capsys):
    """Test that a file that is no UTF-8 text is reported and skipped, while the others are changed."""
    (project / "README.md").write_bytes("    Author(s):  J\xfcrgen Doe\n".encode("latin-1"))
    assert add.add_author(project, author=MAX) == 0
    assert "README.md       skipped: no UTF-8 text" in capsys.readouterr().out  # no colors: not a terminal
    assert cff_authors(project)[-1]["family-names"] == "Mustermann"
    assert (project / "README.md").read_bytes() == "    Author(s):  J\xfcrgen Doe\n".encode("latin-1")


def test_add_author_fails_where_nothing_can_be_added(tmp_path, capsys):
    """Test the exit code in a project whose README.md has no Author(s) line (and no other file to change)."""
    (tmp_path / "README.md").write_text("# Code\n", encoding="utf-8", newline="\n")
    (tmp_path / ".scilaunch").write_text("", encoding="utf-8")
    assert add.add_author(tmp_path, author=MAX) == 1
    assert "was not added. Run `scilaunch add author` in the project folder" in capsys.readouterr().out


def test_add_author_to_empty_readme_line(project):
    """Test an Author(s) line without names and without a space after the colon."""
    (project / "README.md").write_text("# P\n\nAuthor(s):\n", encoding="utf-8")
    assert add.add_author(project, author=MAX) == 0
    assert (project / "README.md").read_text(encoding="utf-8") == "# P\n\nAuthor(s): Max Mustermann\n"


def test_add_author_interactive_maintainer_default(project, monkeypatch):
    """Test that Enter at the maintainer question adds the author as maintainer."""
    answers(monkeypatch, "Max", "Mustermann", "", "", "", "")
    assert add.add_author(project) == 0
    assert project_table(project)["maintainers"][-1] == {"name": "Max Mustermann"}


@pytest.mark.parametrize("email", ["a@b.c", "max@example", "max mustermann@example.org"])
def test_check_email_matches_citation_cff(email):
    """Test that email addresses that CITATION.cff rejects are rejected."""
    with pytest.raises(ScilaunchError, match="Invalid email address"):
        common.check_email(email)


def test_add_author_without_project(tmp_path, capsys):
    """Test that a folder without README.md (or .scilaunch) is rejected."""
    assert add.add_author(tmp_path, author=MAX) == 1
    assert "is not in a scilaunch project" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("value", "valid"),
    [("0000-0002-1825-0097", True), ("https://orcid.org/0000-0002-1694-233X", True), ("0000-0002-1825-0098", False)],
)
def test_normalize_orcid(value, valid):
    """Test the ORCID check (format and check digit)."""
    if valid:
        assert add.normalize_orcid(value).startswith("https://orcid.org/0000-")
    else:
        with pytest.raises(ScilaunchError, match="check digit"):
            add.normalize_orcid(value)


def test_main_dispatches_add(project, monkeypatch, capsys):
    """Test `scilaunch add author` with options, and the errors for wrong arguments."""
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["scilaunch", "add", "author", "--given-names", "Max", "--no-maintainer"])
    assert main.main() == 0
    assert project_table(project)["authors"][-1] == {"name": "Max"}

    for argv in (["add"], ["add", "author", "--email", "a@example.org"]):
        monkeypatch.setattr(sys, "argv", ["scilaunch", *argv])
        with pytest.raises(SystemExit):
            main.main()
    assert "error" in capsys.readouterr().err


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END


def test_add_author_only_in_scilaunch_projects(tmp_path, capsys):
    """Test that a folder without .scilaunch and without the scilaunch badge in its README.md is not changed."""
    text = "# Other notes\n\n    Author(s):  Erika Beispiel\n"
    (tmp_path / "README.md").write_text(text, encoding="utf-8")
    assert add.add_author(tmp_path, author=MAX) == 1
    assert "is not in a scilaunch project" in capsys.readouterr().out
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == text


def test_add_author_from_subfolder(project):
    """Test that the project folder is found from a subfolder via the badge in its README.md (e.g., in a clone)."""
    (project / ".scilaunch").unlink()  # git does not track it
    readme = (project / "README.md").read_text(encoding="utf-8")
    (project / "README.md").write_text(readme + "\n[badge](https://shescher.github.io/scilaunch/)\n", encoding="utf-8")
    (project / "code").mkdir()
    (project / "code/README.md").write_text("# code\n\n    Author(s):  Jane Doe\n", encoding="utf-8")
    assert add.add_author(project / "code", author=MAX, maintainer=False) == 0
    assert "Max Mustermann" in (project / "README.md").read_text(encoding="utf-8")
    assert "Max Mustermann" not in (project / "code/README.md").read_text(encoding="utf-8")
