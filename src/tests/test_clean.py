"""
Tests for scilaunch.clean (`scilaunch clean`).

Run with:

    pytest src/tests/test_clean.py

"""

# %% Import
import hashlib
import shutil
import subprocess
import sys

import pytest
from scilaunch import clean, main

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

DATA_FILES = ["data/sub-01/anat/sub-01_T1w.nii.gz", "data/participants.tsv"]
CODE_FILES = ["code/proj/preprocessing/freesurfer.py", "code/proj/modeling/glm.py"]


@pytest.fixture
def project(tmp_path):
    """Create a project with example files in two stages, tagged in a .scilaunch file."""
    for file in [*DATA_FILES, *CODE_FILES, "data/README.md", "code/proj/main.py"]:
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / file).write_text(f"content of {file}")
    # An example that uses another example: this does not count as usage
    (tmp_path / CODE_FILES[1]).write_text("from proj.preprocessing.freesurfer import foo\n")

    def hashes(files):
        return {f: hashlib.sha256((tmp_path / f).read_bytes()).hexdigest() for f in files}

    manifest = {
        "template": {"name": "research-project (comprehensive)"},
        "examples": [
            {"stage": "Example data", "description": "data", "dirs": ["data/sub-01"], "files": hashes(DATA_FILES)},
            {"stage": "Example code", "description": "code", "dirs": [], "files": hashes(CODE_FILES)},
        ],
    }
    clean.save_manifest(tmp_path, manifest)
    return tmp_path


def answers(monkeypatch, *replies):
    """Answer the next input() calls with the given replies."""
    replies = iter(replies)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(replies))


# %% Test Functions o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def test_find_project_root(project):
    """Test find_project_root() from a subdirectory, and outside of a project."""
    assert clean.find_project_root(project / "code" / "proj") == project.resolve()
    assert clean.find_project_root(project.parent) is None


def test_clean_without_manifest(tmp_path, capsys):
    """Test clean() outside of a scilaunch project."""
    assert clean.clean(tmp_path) == 1
    assert "No '.scilaunch' file found" in capsys.readouterr().out


def test_clean_list_only(project, capsys):
    """Test that --list only lists the example files and marks modified ones."""
    (project / CODE_FILES[1]).write_text("my own model")
    assert clean.clean(project, list_only=True) == 0
    out = capsys.readouterr().out
    assert all(file in out for file in [*DATA_FILES, *CODE_FILES])
    assert "(modified)" in out
    assert all((project / file).exists() for file in [*DATA_FILES, *CODE_FILES])


def test_clean_yes(project):
    """Test that --yes deletes unchanged example files, keeps modified ones, and removes emptied example dirs."""
    (project / CODE_FILES[1]).write_text("my own model")
    assert clean.clean(project, yes=True) == 0

    assert not any((project / file).exists() for file in [*DATA_FILES, CODE_FILES[0]])
    assert (project / CODE_FILES[1]).exists()  # modified: kept
    assert not (project / "data/sub-01").exists()  # emptied example dir: removed
    assert (project / "data/README.md").exists()  # no example: untouched
    assert (project / "code/proj/main.py").exists()
    assert (project / "code/proj/preprocessing").is_dir()  # not an example dir: kept

    manifest = clean.load_manifest(project)
    assert [stage["stage"] for stage in manifest["examples"]] == ["Example code"]
    assert list(manifest["examples"][0]["files"]) == [CODE_FILES[1]]  # modified file stays tagged


def test_clean_interactive_stages(project, monkeypatch):
    """Test the interactive stages: keep stage 1, delete stage 2, keep a modified file as own file."""
    (project / CODE_FILES[1]).write_text("my own model")
    answers(monkeypatch, "n", "y", "n")  # stage 1: keep; stage 2: delete unchanged; modified glm.py: keep
    assert clean.clean(project) == 0

    assert all((project / file).exists() for file in DATA_FILES)
    assert not (project / CODE_FILES[0]).exists()
    assert (project / CODE_FILES[1]).exists()

    manifest = clean.load_manifest(project)
    assert [stage["stage"] for stage in manifest["examples"]] == ["Example data"]  # kept glm.py is not tagged


def test_clean_everything(project, monkeypatch, capsys):
    """Test that the examples table is removed once all example files are gone."""
    answers(monkeypatch, "y", "y")
    assert clean.clean(project) == 0
    assert "examples" not in clean.load_manifest(project)
    assert clean.clean(project) == 0
    assert "No example files left" in capsys.readouterr().out


def test_main_dispatches_clean(project, monkeypatch):
    """Test that `scilaunch clean` is dispatched from main()."""
    monkeypatch.setattr(sys, "argv", ["scilaunch", "clean", "--list", str(project)])
    assert main.main() == 0


def test_main_treats_unknown_clean_args_as_parent_dir(monkeypatch):
    """Test that `scilaunch clean -v` creates a project in the folder 'clean' instead of running the clean command."""
    calls = {}
    monkeypatch.setattr(main, "create", lambda **kwargs: calls.update(kwargs))
    monkeypatch.setattr(sys, "argv", ["scilaunch", "clean", "-v"])
    assert main.main() == 0
    assert calls == {"out_dir": "clean", "verbose": True}


def test_clean_keeps_used_files(project, capsys):
    """Test that example files used by other files (e.g., imported) are not deleted with the untouched ones."""
    analysis = project / "code/proj/analysis.py"
    analysis.write_text("from proj.preprocessing.freesurfer import foo\n\nfoo()\n")
    assert clean.clean(project, yes=True) == 0
    assert "(used in code/proj/analysis.py)" in capsys.readouterr().out
    assert (project / CODE_FILES[0]).exists()  # used: kept
    assert not (project / CODE_FILES[1]).exists()  # only used by another example: deleted


def test_reference_pattern():
    """Test which references to an example module are detected."""
    pattern = clean.reference_pattern("code/proj/preprocessing/freesurfer.py")
    for text in [
        "from proj.preprocessing.freesurfer import foo",
        "import proj.preprocessing.freesurfer as fs",
        "from proj.preprocessing import freesurfer",
        '    "from proj.preprocessing.freesurfer import foo\\n",',  # notebook (JSON)
        "python code/proj/preprocessing/freesurfer.py",
    ]:
        assert pattern.search(text), text
    for text in ["import freesurfer_utils", "x = 'my_freesurfer.py'", "# freesurfer preprocessing"]:
        assert not pattern.search(text), text


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_clean_keeps_git_tracked_files(project, capsys):
    """Test that example files tracked by git (a deliberate choice) are not deleted with the untouched ones."""
    subprocess.run(["git", "init", "-q", str(project)], check=True)  # noqa: S603, S607
    subprocess.run(["git", "-C", str(project), "add", DATA_FILES[1]], check=True)  # noqa: S603, S607
    assert clean.clean(project, yes=True) == 0
    assert "(tracked by git)" in capsys.readouterr().out
    assert (project / DATA_FILES[1]).exists()
    assert not (project / DATA_FILES[0]).exists()


def test_main_help_lists_clean(capsys, monkeypatch):
    """Test that `scilaunch --help` lists the clean command."""
    monkeypatch.setattr(sys, "argv", ["scilaunch", "--help"])
    with pytest.raises(SystemExit):
        main.main()
    out = capsys.readouterr().out
    assert "scilaunch clean [-h] [-l] [-y] [PROJECT_DIR]" in out
    assert "commands:\n  clean" in out


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
