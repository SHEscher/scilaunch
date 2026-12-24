"""
Tests for scilaunch.todo (`scilaunch todo`).

Run with:

    pytest src/tests/test_todo.py

"""

# %% Import
import contextlib
import shutil
import subprocess
import sys

import pytest
from scilaunch import clean, main, todo

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

PYPROJECT = (
    "[project]\n"
    'name = "proj"\n'
    'keywords = ["very", "great", "study"] # TODO(scilaunch): change to actual keywords\n'
    "# TODO: a plain TODO of the user, not listed\n"
    '# homepage = "https://proj.org" # TODO(scilaunch): change to actual homepage and uncomment\n'
)


@pytest.fixture
def project(tmp_path):
    """Create a project with a .scilaunch file and TODO(scilaunch) markers in pyproject.toml and an R script."""
    (tmp_path / clean.MANIFEST_NAME).write_text('[template]\nname = "research-project (comprehensive)"\n')
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (tmp_path / "code/Rscripts").mkdir(parents=True)
    (tmp_path / "code/Rscripts/configs.R").write_text("x <- 1  # TODO(scilaunch)\n", encoding="utf-8")
    return tmp_path


# %% Tests >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def test_find_todos(project):
    """Test that the markers are found with file, line number and text, but plain TODOs are not."""
    assert todo.find_todos(project) == [
        ("code/Rscripts/configs.R", 1, "x <- 1  # TODO(scilaunch)"),  # no text after the marker: the whole line
        ("pyproject.toml", 3, "change to actual keywords"),
        ("pyproject.toml", 5, "change to actual homepage and uncomment"),
    ]


def test_todo_lists_markers(project, capsys):
    """Test the output of `scilaunch todo` from a subfolder of the project."""
    assert todo.todo(project / "code") == 0
    out = capsys.readouterr().out
    assert f"Open TODOs in '{project.name}'" in out
    assert "    pyproject.toml:3           change to actual keywords\n" in out
    assert "    code/Rscripts/configs.R:1  x <- 1" in out
    assert "a plain TODO" not in out


def test_todo_without_markers(project, capsys):
    """Test that `scilaunch todo` says so when no markers are left."""
    (project / "pyproject.toml").write_text('[project]\nname = "proj"\n', encoding="utf-8")
    (project / "code/Rscripts/configs.R").unlink()
    assert todo.todo(project) == 0
    assert "No open TODO(scilaunch) markers left" in capsys.readouterr().out


def test_todo_without_project_file(tmp_path, capsys):
    """Test that `scilaunch todo` outside a project stops without searching."""
    assert todo.todo(tmp_path) == 1
    assert "No '.scilaunch' file found" in capsys.readouterr().out


def test_todo_in_clone_without_project_file(project, capsys):
    """Test that `scilaunch todo` works in a project folder with a README.md but no .scilaunch (e.g., a clone)."""
    (project / clean.MANIFEST_NAME).unlink()
    (project / "README.md").write_text("# Project\n", encoding="utf-8")
    assert todo.todo(project) == 0
    assert "    pyproject.toml:3           change to actual keywords\n" in capsys.readouterr().out
    assert todo.todo(project / "code") == 1  # without .scilaunch or a marked README.md: only from the project folder

    # With the scilaunch badge in README.md, the project folder is found from a subfolder too
    (project / "README.md").write_text(
        "# Project\n\n[badge](https://shescher.github.io/scilaunch/)\n", encoding="utf-8"
    )
    (project / "code/README.md").write_text("# code\n", encoding="utf-8")
    capsys.readouterr()
    assert todo.todo(project / "code") == 0
    assert "    pyproject.toml:3           change to actual keywords\n" in capsys.readouterr().out


def test_find_todos_skips_data_env_binary_and_symlinks(project, tmp_path_factory):
    """Test that data/, hidden folders, binary files, and symlinks are not searched (without git)."""
    marker = "# TODO(scilaunch): should not be listed\n"
    for folder in ["data", ".venv/lib", "code/proj/__pycache__"]:
        (project / folder).mkdir(parents=True)
        (project / folder / "file.py").write_text(marker, encoding="utf-8")
    (project / "code/notes.bin").write_bytes(b"\0\1" + marker.encode())
    outside = tmp_path_factory.mktemp("outside") / "outside.py"
    outside.write_text(marker, encoding="utf-8")
    with contextlib.suppress(OSError):  # e.g., no permission to create symlinks on Windows
        (project / "code/link.py").symlink_to(outside)
    assert [file for file, _, _ in todo.find_todos(project)] == [
        "code/Rscripts/configs.R",
        "pyproject.toml",
        "pyproject.toml",
    ]


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_find_todos_in_git_repo(project):
    """Test that in a git repository, ignored files are skipped, and untracked files that are not ignored are found."""
    subprocess.run(["git", "init", "-q", str(project)], check=True)  # noqa: S603, S607
    (project / ".gitignore").write_text("results/\n", encoding="utf-8")
    (project / "results").mkdir()
    (project / "results/ignored.py").write_text("# TODO(scilaunch): ignored\n", encoding="utf-8")
    (project / "data").mkdir()
    (project / "data/README.md").write_text("TODO(scilaunch): describe the data\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(project), "add", "pyproject.toml"], check=True)  # noqa: S603, S607
    found = {(file, text) for file, _, text in todo.find_todos(project)}
    assert ("data/README.md", "describe the data") in found  # untracked, not ignored (data/ only skipped by the walk)
    assert ("pyproject.toml", "change to actual keywords") in found  # tracked
    assert not any(file.startswith("results/") for file, _ in found)  # ignored


def test_main_dispatches_todo(project, monkeypatch, capsys):
    """Test that `scilaunch todo` is dispatched from main()."""
    monkeypatch.setattr(sys, "argv", ["scilaunch", "todo", str(project)])
    assert main.main() == 0
    assert "change to actual keywords" in capsys.readouterr().out


def test_main_rejects_unknown_todo_args(monkeypatch, capsys):
    """Test that `scilaunch todo` with unknown args stops with a hint instead of creating a project."""

    def fail(**_kwargs):
        pytest.fail("create() must not be called")

    monkeypatch.setattr(main, "create", fail)
    monkeypatch.setattr(sys, "argv", ["scilaunch", "todo", "--all"])
    with pytest.raises(SystemExit) as exit_info:
        main.main()
    assert exit_info.value.code == 2  # noqa: PLR2004
    err = capsys.readouterr().err
    assert "unrecognized arguments: --all" in err
    assert "`scilaunch new todo`" in err


def test_main_help_lists_todo(capsys, monkeypatch):
    """Test that `scilaunch --help` lists the todo command."""
    monkeypatch.setattr(sys, "argv", ["scilaunch", "--help"])
    with pytest.raises(SystemExit):
        main.main()
    out = capsys.readouterr().out
    assert "scilaunch todo [-h] [--check] [PROJECT_DIR]" in out
    assert "\n  todo        List what is left to do in a project" in out


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END


def test_todo_check(project):
    """Test that `scilaunch todo --check` exits with 1 while TODOs are left, and with 0 once they are done."""
    assert todo.todo(project, check=True) == 1
    for file in project.rglob("*"):
        if file.is_file() and "TODO(scilaunch)" in file.read_text(encoding="utf-8", errors="ignore"):
            file.write_text(file.read_text(encoding="utf-8").replace("TODO(scilaunch)", "done"), encoding="utf-8")
    assert todo.todo(project, check=True) == 0
