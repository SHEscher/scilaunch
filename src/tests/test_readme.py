"""
Tests for scilaunch.readme (`scilaunch readme`).

Run with:

    pytest src/tests/test_readme.py

"""

# %% Import
import sys

import pytest
from scilaunch import clean, main, readme, todo

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

README = """\
# Project

    Status:     work in progress

***

<!-- scilaunch:hint:
In general, one can add READMEs in nearly every folder.
-->

## Project structure

<!-- scilaunch:placeholder:
A brief description of the project's folder structure (Where is what?).
-->

<!-- scilaunch:examples -->
**Temporary example files**: `scilaunch` added example files.
<!-- /scilaunch:examples -->

## Install

```shell
# a comment in a code block, not a heading
uv sync
```

<!-- scilaunch:placeholder: Describe the setup. -->
Run `uv sync`.

## Publications

<!-- scilaunch:placeholder: List publications. -->

## Contributors

<!-- scilaunch:placeholder: Name people who are involved. -->

***

*Based on the scilaunch project structure.*
"""


@pytest.fixture
def project(tmp_path):
    """Create a project with a .scilaunch file and READMEs with scilaunch placeholders and hints."""
    (tmp_path / clean.MANIFEST_NAME).write_text('[template]\nname = "research-project (comprehensive)"\n')
    (tmp_path / "README.md").write_text(README, encoding="utf-8")
    (tmp_path / "data/sub-01").mkdir(parents=True)
    (tmp_path / "data/README.md").write_text(
        "# Data\n\n## Preprocessing\n\n<!-- scilaunch:placeholder: Which preprocessing steps were done. -->\n",
        encoding="utf-8",
    )
    return tmp_path


# %% Tests >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def test_parse_readme():
    """Test which placeholders count as filled, and the headings, texts, and line numbers found."""
    markers = readme.parse_readme(README)
    assert [(m.kind, m.line, m.heading, m.filled) for m in markers] == [
        ("hint", 7, "Project", False),
        ("placeholder", 13, "Project structure", False),  # the note about the example files does not count
        ("placeholder", 28, "Install", True),  # text below; the comment in the code block is no heading
        ("placeholder", 33, "Publications", False),
        ("placeholder", 37, "Contributors", False),  # the footer after the horizontal rule does not count
    ]
    assert markers[0].text == "In general, one can add READMEs in nearly every folder."
    assert markers[2].text == "Describe the setup."


def test_parse_readme_ignores_code_blocks():
    """Test that a marker shown in a code block is not listed."""
    text = "# Docs\n\n~~~markdown\n<!-- scilaunch:placeholder: an example -->\n~~~\n"
    assert readme.parse_readme(text) == []


def test_readme_lists_empty_sections_and_hints(project, capsys):
    """Test the README part of `scilaunch todo`, incl. data/README.md, which is not walked otherwise (no git)."""
    assert readme.readme_report(project) == 4  # noqa: PLR2004 (sections to fill in)
    out = capsys.readouterr().out
    assert "README sections to fill in" in out
    assert "    README.md:13      Project structure: A brief description" in out
    assert "    data/README.md:5  Preprocessing: Which preprocessing steps were done." in out
    assert "README.md:28" not in out  # filled
    assert "Hints for the authors" in out
    assert "    README.md:7  In general, one can add READMEs" in out
    assert "1 of 5 README sections are filled." in out


def test_readme_all_filled(project, capsys):
    """Test the output when all sections are filled and no hints are left."""
    (project / "README.md").write_text(
        "# Project\n\n## Publications\n\n<!-- scilaunch:placeholder: List publications. -->\nDoe et al. (2026)\n",
        encoding="utf-8",
    )
    (project / "data/README.md").unlink()
    assert readme.readme_report(project) == 0
    out = capsys.readouterr().out
    assert "All 1 README sections are filled." in out
    assert "to fill in" not in out


def test_readme_without_markers(project, capsys):
    """Test the output for READMEs without scilaunch comments (e.g., of a project created before)."""
    (project / "README.md").write_text("# Project\n\n*An italic text.*\n", encoding="utf-8")
    (project / "data/README.md").unlink()
    assert readme.readme_report(project) == 0
    assert "No scilaunch placeholders or hints found" in capsys.readouterr().out


def test_readme_without_project_file(tmp_path, capsys):
    """Test that a project without .scilaunch (lite and no-python variants) is checked from its folder."""
    (tmp_path / "README.md").write_text("# P\n\n## A\n\n<!-- scilaunch:placeholder: a -->\n", encoding="utf-8")
    assert todo.todo(tmp_path) == 0
    assert "README.md:5" in capsys.readouterr().out
    assert todo.todo(tmp_path, check=True) == 1  # a section is left
    (tmp_path / "README.md").unlink()
    assert todo.todo(tmp_path) == 1
    assert "Run `scilaunch todo` in the project folder." in capsys.readouterr().out


def test_main_todo_lists_readme_sections(project, monkeypatch, capsys):
    """Test that `scilaunch todo` lists the README sections after the TODOs."""
    monkeypatch.setattr(sys, "argv", ["scilaunch", "todo", str(project)])
    assert main.main() == 0
    out = capsys.readouterr().out
    assert out.index("TODO(scilaunch)") < out.index("README sections to fill in")
    assert "Project structure" in out


def test_main_readme_points_to_todo(monkeypatch, capsys):
    """Test that the former command `scilaunch readme` points to `scilaunch todo`."""
    monkeypatch.setattr(main, "create", lambda **_kwargs: pytest.fail("create() must not run"))
    monkeypatch.setattr(sys, "argv", ["scilaunch", "readme"])
    assert main.main() == 2  # noqa: PLR2004
    assert "`scilaunch readme` is part of `scilaunch todo` now" in capsys.readouterr().err


def test_main_help_lists_todo_with_readme_sections(capsys, monkeypatch):
    """Test that `scilaunch --help` describes that `scilaunch todo` lists the README sections too."""
    monkeypatch.setattr(sys, "argv", ["scilaunch", "--help"])
    with pytest.raises(SystemExit):
        main.main()
    out = capsys.readouterr().out
    assert "scilaunch todo [-h] [--check] [PROJECT_DIR]" in out
    assert "README sections that still need text" in out
    assert "scilaunch readme" not in out


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
