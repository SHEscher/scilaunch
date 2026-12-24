"""
Tests for scilaunch.clean (`scilaunch clean`).

Run with:

    pytest src/tests/test_clean.py

"""

# %% Import
import contextlib
import hashlib
import shutil
import subprocess
import sys

import pytest
from scilaunch import clean, main
from scilaunch.errors import ScilaunchError

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

DATA_FILES = ["data/sub-01/anat/sub-01_T1w.nii.gz", "data/participants.tsv"]
CODE_FILES = ["code/proj/preprocessing/freesurfer.py", "code/proj/modeling/glm.py"]

# README.md with the note about the example files between marker lines
README_BEFORE = "# Project\n\nIntro text.\n\n"
README_NOTE = "**Example files**: The template added example files.\nDelete them with `scilaunch clean`.\n"
README_AFTER = "## Install\n\nMore text.\n"


@pytest.fixture
def project(tmp_path):
    """Create a project with example files in two stages, tagged in .scilaunch.examples (next to .scilaunch)."""
    for file in [*DATA_FILES, *CODE_FILES, "data/README.md", "code/proj/main.py"]:
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / file).write_text(f"content of {file}")
    # An example that uses another example: this does not count as usage
    (tmp_path / CODE_FILES[1]).write_text("from proj.preprocessing.freesurfer import foo\n")

    def hashes(files):
        return {f: hashlib.sha256((tmp_path / f).read_bytes()).hexdigest() for f in files}

    (tmp_path / clean.MANIFEST_NAME).write_text('[template]\nname = "research-project (comprehensive)"\n')
    manifest = {
        "examples": [
            {"stage": "Example data", "description": "data", "dirs": ["data/sub-01"], "files": hashes(DATA_FILES)},
            {"stage": "Example code", "description": "code", "dirs": [], "files": hashes(CODE_FILES)},
        ],
    }
    clean.save_manifest(tmp_path, manifest)
    return tmp_path


def readme_text(note=README_NOTE, newline="\n"):
    """Return the text of a README.md with the marked note about the example files."""
    text = f"{README_BEFORE}<!-- scilaunch:examples -->\n{note}<!-- /scilaunch:examples -->\n\n{README_AFTER}"
    return text.replace("\n", newline)


@pytest.fixture
def project_with_note(project):
    """Add a README.md with the marked note about the example files to the project, listed under [[notes]]."""
    (project / "README.md").write_bytes(readme_text().encode())
    manifest = clean.load_manifest(project)
    manifest["notes"] = [{"file": "README.md", "sha256": clean.note_hash(README_NOTE)}]
    clean.save_manifest(project, manifest)
    return project


def delete_examples(project):
    """Delete all example files by hand (without scilaunch clean)."""
    for file in [*DATA_FILES, *CODE_FILES]:
        (project / file).unlink()


def answers(monkeypatch, *replies):
    """Answer the next input() calls with the given replies."""
    replies = iter(replies)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(replies))


def symlink(link, target, target_is_directory=False):
    """Create a symlink, or skip the test where symlinks cannot be created (e.g., on Windows without privileges)."""
    try:
        link.symlink_to(target, target_is_directory=target_is_directory)
    except OSError as e:
        pytest.skip(f"cannot create symlinks: {e}")


def link_to_outside_examples(project, outside, linked):
    """Replace a folder of the project by a symlink to an outside folder with files named like the example data."""
    for file in DATA_FILES:
        path = outside / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"content of {file}")  # same content: would count as untouched examples
    shutil.rmtree(project / linked)
    symlink(project / linked, outside / linked, target_is_directory=True)
    return outside


def assert_outside_examples_untouched(project, outside, linked, out):
    """Assert that the outside files and the symlink are untouched, and that the skipped entry is reported."""
    assert all((outside / file).read_text() == f"content of {file}" for file in DATA_FILES)
    assert (project / linked).is_symlink()
    assert f"Skipped '{DATA_FILES[0]}': it goes through a symlink or leaves the project" in out
    assert DATA_FILES[0] in clean.load_manifest(project)["examples"][0]["files"]  # left in the manifest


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
    assert not (project / clean.EXAMPLES_NAME).exists()  # an empty list of example files is deleted
    assert clean.clean(project) == 0
    assert "No example files listed" in capsys.readouterr().out


def test_main_dispatches_clean(project, monkeypatch):
    """Test that `scilaunch clean` is dispatched from main()."""
    monkeypatch.setattr(sys, "argv", ["scilaunch", "clean", "--list", str(project)])
    assert main.main() == 0


def test_main_rejects_unknown_clean_args(monkeypatch, capsys):
    """Test that `scilaunch clean` with unknown args stops with a hint instead of creating a project."""

    def fail(**_kwargs):
        pytest.fail("create() must not be called")

    monkeypatch.setattr(main, "create", fail)
    monkeypatch.setattr(sys, "argv", ["scilaunch", "clean", "--dry-run"])
    with pytest.raises(SystemExit) as exit_info:
        main.main()
    assert exit_info.value.code == 2  # noqa: PLR2004
    err = capsys.readouterr().err
    assert "unrecognized arguments: --dry-run" in err
    assert "`scilaunch new clean`" in err


def test_main_creates_project_in_folder_clean(monkeypatch):
    """Test that `scilaunch new clean -v` creates a project in the folder 'clean'."""
    calls = {}
    monkeypatch.setattr(main, "create", lambda **kwargs: calls.update(kwargs))
    monkeypatch.setattr(sys, "argv", ["scilaunch", "new", "clean", "-v"])
    assert main.main() == 0
    assert calls == {"out_dir": "clean", "check_local_template": True, "verbose": True}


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
    assert "\n  clean       Review and delete" in out


def test_clean_keeps_user_dirs(project):
    """Test that an empty folder the user created inside an example dir survives, and so does that dir."""
    (project / "data/sub-01/func").mkdir()
    assert clean.clean(project, yes=True) == 0
    assert not (project / DATA_FILES[0]).exists()
    assert not (project / "data/sub-01/anat").exists()  # emptied by this run: removed
    assert (project / "data/sub-01/func").is_dir()
    assert (project / "data/sub-01").is_dir()


def test_clean_keeps_symlinks_in_example_dirs(project, tmp_path_factory):
    """Test that a symlink to a directory and a broken symlink inside an example dir survive, and so does that dir."""
    derivatives = tmp_path_factory.mktemp("derivatives")
    (derivatives / "result.tsv").write_text("my results")
    symlink(project / "data/sub-01/derivatives", derivatives, target_is_directory=True)
    symlink(project / "data/sub-01/anat/broken", project / "does-not-exist")
    assert clean.clean(project, yes=True) == 0
    assert not (project / DATA_FILES[0]).exists()
    assert (project / "data/sub-01/derivatives").is_symlink()
    assert (project / "data/sub-01/anat/broken").is_symlink()
    assert (derivatives / "result.tsv").read_text() == "my results"


def test_clean_removes_emptied_dirs_with_leftovers(project):
    """Test that dirs emptied by this run are removed with leftovers, up to the listed dir, and nothing outside."""
    (project / "data/sub-01/anat/.DS_Store").write_text("")
    (project / "data/sub-01/__pycache__").mkdir()
    (project / "data/sub-01/__pycache__/mod.cpython-312.pyc").write_text("")
    (project / "data/empty").mkdir()  # not a listed example dir
    assert clean.clean(project, yes=True) == 0
    assert not (project / "data/sub-01").exists()
    assert (project / "data").is_dir()  # parent of the listed dir: kept
    assert (project / "data/empty").is_dir()
    assert (project / "data/README.md").exists()


def test_clean_no_removes_no_dirs(project, monkeypatch):
    """Test that answering 'no' everywhere removes no directory, not even an empty listed example dir."""
    manifest = clean.load_manifest(project)
    manifest["examples"][0]["dirs"].append("data/derivatives")
    clean.save_manifest(project, manifest)
    (project / "data/derivatives").mkdir()
    (project / "data/sub-01/func").mkdir()
    answers(monkeypatch, "n", "n")
    assert clean.clean(project) == 0
    assert (project / "data/derivatives").is_dir()
    assert (project / "data/sub-01/func").is_dir()
    assert all((project / file).exists() for file in [*DATA_FILES, *CODE_FILES])


def test_clean_no_leaves_manifest_unchanged(project_with_note, monkeypatch, capsys):
    """Test that answering 'no' everywhere leaves the examples file as it is (incl. comments, formatting, order)."""
    manifest_file = project_with_note / clean.EXAMPLES_NAME
    manifest_file.write_text("# my own comment\n" + manifest_file.read_text())
    before = manifest_file.read_bytes()
    answers(monkeypatch, "n", "n")
    assert clean.clean(project_with_note) == 0
    assert manifest_file.read_bytes() == before
    assert "Updated" not in capsys.readouterr().out


def test_clean_keeps_table_order(project_with_note, monkeypatch, capsys):
    """Test that updating .scilaunch.examples keeps [[examples]] above [[notes]]."""
    answers(monkeypatch, "y", "n")  # stage 1: delete; stage 2: keep
    assert clean.clean(project_with_note) == 0
    assert f"Updated {clean.EXAMPLES_NAME}" in capsys.readouterr().out
    text = (project_with_note / clean.EXAMPLES_NAME).read_text()
    assert text.index("\n[[examples]]") < text.index("\n[[notes]]")  # table lines, not the header comments
    assert [stage["stage"] for stage in clean.load_manifest(project_with_note)["examples"]] == ["Example code"]


@pytest.mark.parametrize("linked", ["data", "data/sub-01"])
def test_clean_yes_skips_examples_behind_symlinks(project, tmp_path_factory, capsys, linked):
    """Test that --yes never deletes example files reached through a symlinked folder (e.g., a real dataset)."""
    outside = link_to_outside_examples(project, tmp_path_factory.mktemp("dataset"), linked)
    assert clean.clean(project, yes=True) == 0
    assert_outside_examples_untouched(project, outside, linked, capsys.readouterr().out)


@pytest.mark.parametrize("linked", ["data", "data/sub-01"])
def test_clean_interactive_skips_examples_behind_symlinks(project, tmp_path_factory, monkeypatch, capsys, linked):
    """Test that answering 'yes' never deletes example files reached through a symlinked folder."""
    outside = link_to_outside_examples(project, tmp_path_factory.mktemp("dataset"), linked)
    answers(monkeypatch, *["y"] * 10)
    assert clean.clean(project) == 0
    assert_outside_examples_untouched(project, outside, linked, capsys.readouterr().out)


def test_clean_skips_paths_outside_project(project, tmp_path_factory, capsys):
    """Test that manifest entries with '..' or an absolute path are skipped, and the outside files stay."""
    absolute = tmp_path_factory.mktemp("outside") / "outside.txt"
    relative = project.parent / f"{project.name}-outside.txt"
    for path in (absolute, relative):
        path.write_text("not an example")
    entries = [str(absolute), f"../{relative.name}"]
    manifest = clean.load_manifest(project)
    sha = hashlib.sha256(b"not an example").hexdigest()
    manifest["examples"][0]["files"].update(dict.fromkeys(entries, sha))
    clean.save_manifest(project, manifest)

    assert clean.clean(project, yes=True) == 0
    assert absolute.exists()
    assert relative.exists()
    out = capsys.readouterr().out
    assert all(f"Skipped '{entry}'" in out for entry in entries)
    assert all(entry in clean.load_manifest(project)["examples"][0]["files"] for entry in entries)


def test_clean_skipped_entries_only(project, tmp_path_factory, capsys):
    """Test the message when only skipped entries (behind a symlink) are left."""
    link_to_outside_examples(project, tmp_path_factory.mktemp("dataset"), "data")
    assert clean.clean(project, yes=True) == 0
    capsys.readouterr()
    assert clean.clean(project, yes=True) == 0
    out = capsys.readouterr().out
    assert "No example files left to delete in" in out
    assert "(skipped entries: 2)" in out


def test_clean_removes_note(project_with_note, capsys):
    """Test that the note is removed from README.md once all example files are deleted, and nothing else."""
    project = project_with_note
    assert clean.clean(project, yes=True) == 0
    readme = (project / "README.md").read_bytes().decode()
    assert readme == README_BEFORE + README_AFTER
    assert "\n\n\n" not in readme
    assert "Removed the note about the example files from README.md" in capsys.readouterr().out
    assert not (project / clean.EXAMPLES_NAME).exists()  # nothing left to list: the local file is gone
    assert (project / clean.MANIFEST_NAME).read_text().startswith("[template]")  # the project file stays


def test_clean_keeps_note_while_examples_left(project_with_note):
    """Test that README.md stays unchanged as long as example files are left."""
    project = project_with_note
    (project / CODE_FILES[1]).write_text("my own model")  # modified: kept with --yes
    assert clean.clean(project, yes=True) == 0
    assert (project / "README.md").read_bytes() == readme_text().encode()
    manifest = clean.load_manifest(project)
    assert "notes" in manifest
    assert "[[notes]]" in (project / clean.EXAMPLES_NAME).read_text()  # header comment


def test_clean_list_keeps_note(project_with_note):
    """Test that --list changes nothing, even when all example files were deleted by hand."""
    project = project_with_note
    delete_examples(project)
    before = {file: (project / file).read_bytes() for file in ["README.md", ".scilaunch"]}
    assert clean.clean(project, list_only=True) == 0
    assert all((project / file).read_bytes() == content for file, content in before.items())


def test_clean_removes_note_when_nothing_left(project_with_note, capsys):
    """Test that a run that starts with no example files left (deleted by hand) removes the note."""
    project = project_with_note
    delete_examples(project)
    assert clean.clean(project, yes=True) == 0
    assert "No example files left" in capsys.readouterr().out
    assert (project / "README.md").read_bytes().decode() == README_BEFORE + README_AFTER
    manifest = clean.load_manifest(project)
    assert "examples" not in manifest
    assert "notes" not in manifest


def test_clean_removes_rewrapped_note(project_with_note):
    """Test that a rewrapped note (only whitespace changed) counts as untouched."""
    project = project_with_note
    rewrapped = "  **Example files**: The template\nadded example files.  Delete them with\n`scilaunch clean`.\n"
    (project / "README.md").write_bytes(readme_text(note=rewrapped).encode())
    assert clean.clean(project, yes=True) == 0
    assert (project / "README.md").read_bytes().decode() == README_BEFORE + README_AFTER


def test_clean_keeps_edited_note(project_with_note, monkeypatch, capsys):
    """Test that an edited note is kept with --yes, and that answering 'no' keeps it for good."""
    project = project_with_note
    edited = readme_text(note="My own words about the examples.\n").encode()
    (project / "README.md").write_bytes(edited)
    delete_examples(project)

    assert clean.clean(project, yes=True) == 0
    assert "was edited, so it stays" in capsys.readouterr().out
    assert (project / "README.md").read_bytes() == edited
    assert "notes" in clean.load_manifest(project)  # a later interactive run asks

    answers(monkeypatch, "n")
    assert clean.clean(project) == 0
    out = capsys.readouterr().out
    assert "My own words about the examples." in out  # the note is shown before asking
    assert "Kept README.md as it is." in out
    assert (project / "README.md").read_bytes() == edited
    assert "notes" not in clean.load_manifest(project)

    def fail(_prompt=""):
        pytest.fail("input() must not be called")

    monkeypatch.setattr("builtins.input", fail)
    assert clean.clean(project) == 0
    assert (project / "README.md").read_bytes() == edited


def test_clean_removes_edited_note_on_request(project_with_note, monkeypatch):
    """Test that an edited note is removed if the user confirms."""
    project = project_with_note
    (project / "README.md").write_bytes(readme_text(note="My own words.\n").encode())
    delete_examples(project)
    answers(monkeypatch, "y")
    assert clean.clean(project) == 0
    assert (project / "README.md").read_bytes().decode() == README_BEFORE + README_AFTER


@pytest.mark.parametrize(
    "readme",
    [
        f"{README_BEFORE}<!-- scilaunch:examples -->\n{README_NOTE}\n{README_AFTER}",  # only the opening marker
        readme_text() + readme_text(),  # the block twice
        readme_text().replace("<!-- scilaunch:examples -->", "<!-- /scilaunch:examples -->", 1),  # wrong order
    ],
)
def test_clean_keeps_note_with_broken_markers(project_with_note, capsys, readme):
    """Test that README.md stays unchanged if a marker is missing or repeated."""
    project = project_with_note
    (project / "README.md").write_bytes(readme.encode())
    assert clean.clean(project, yes=True) == 0
    assert (project / "README.md").read_bytes() == readme.encode()
    assert "are incomplete or repeated" in capsys.readouterr().out
    assert "notes" in clean.load_manifest(project)


def test_clean_drops_note_entry_without_markers(project_with_note, capsys):
    """Test that the entry is dropped silently if the user removed the note (with its markers) by hand."""
    project = project_with_note
    (project / "README.md").write_bytes(b"# My README\n")
    assert clean.clean(project, yes=True) == 0
    assert (project / "README.md").read_bytes() == b"# My README\n"
    assert "README.md" not in capsys.readouterr().out
    assert "notes" not in clean.load_manifest(project)


def test_clean_drops_note_entry_without_file(project_with_note, capsys):
    """Test that the entry is dropped silently if the user deleted the file with the note."""
    project = project_with_note
    (project / "README.md").unlink()
    assert clean.clean(project, yes=True) == 0
    assert "README.md" not in capsys.readouterr().out
    assert "notes" not in clean.load_manifest(project)


def test_clean_keeps_crlf_line_endings(project_with_note):
    """Test that a README.md with CRLF line endings (and a BOM) keeps them when the note is removed."""
    project = project_with_note
    (project / "README.md").write_bytes(b"\xef\xbb\xbf" + readme_text(newline="\r\n").encode())
    assert clean.clean(project, yes=True) == 0
    expected = b"\xef\xbb\xbf" + (README_BEFORE + README_AFTER).replace("\n", "\r\n").encode()
    assert (project / "README.md").read_bytes() == expected


def test_clean_skips_unsafe_note_file(project_with_note, tmp_path_factory, capsys):
    """Test that a note in a file outside the project, or behind a symlink, is skipped."""
    project = project_with_note
    outside = tmp_path_factory.mktemp("outside") / "README.md"
    outside.write_bytes(readme_text().encode())
    symlink(project / "LINKED.md", outside)
    manifest = clean.load_manifest(project)
    sha = manifest["notes"][0]["sha256"]
    manifest["notes"] = [{"file": "../README.md", "sha256": sha}, {"file": "LINKED.md", "sha256": sha}]
    clean.save_manifest(project, manifest)

    assert clean.clean(project, yes=True) == 0
    out = capsys.readouterr().out
    assert "Skipped '../README.md'" in out
    assert "Skipped 'LINKED.md'" in out
    assert outside.read_bytes() == readme_text().encode()
    assert len(clean.load_manifest(project)["notes"]) == 2  # noqa: PLR2004
    assert (project / "README.md").read_bytes() == readme_text().encode()  # not listed: untouched


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_clean_note_commit_hint(project_with_note, capsys):
    """Test that committing the change is mentioned only in a git repository."""
    project = project_with_note
    assert clean.clean(project, yes=True) == 0
    assert "Commit the change" not in capsys.readouterr().out

    (project / "README.md").write_bytes(readme_text().encode())
    manifest = clean.load_manifest(project)
    manifest["notes"] = [{"file": "README.md", "sha256": clean.note_hash(README_NOTE)}]
    clean.save_manifest(project, manifest)
    subprocess.run(["git", "init", "-q", str(project)], check=True)  # noqa: S603, S607
    assert clean.clean(project, yes=True) == 0
    assert "Commit the change to README.md" in capsys.readouterr().out


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END


def test_clean_skips_dangling_symlinks(project):
    """Test that a symlink to a missing file (or another unreadable file) does not stop `scilaunch clean`."""
    with contextlib.suppress(OSError):  # e.g., no permission to create symlinks on Windows
        (project / "code/proj/missing.py").symlink_to(project / "nowhere.py")
    assert clean.clean(project, yes=True) == 0


@pytest.mark.parametrize(
    ("examples", "message"),
    [
        ('examples = ["data/x.csv"]\n', "'examples' must be a list of tables"),
        ('[[examples]]\nstage = "Data"\nfiles = ["data/x.csv"]\n', "needs a table 'files'"),
        ('[[examples]]\nstage = "Data"\ndirs = "data"\n[examples.files]\n', "must be a list of paths"),
    ],
)
def test_clean_reports_broken_project_file(project, examples, message):
    """Test that a broken [[examples]] table stops `scilaunch clean` with a message instead of a traceback."""
    (project / clean.EXAMPLES_NAME).write_text(examples, encoding="utf-8")
    with pytest.raises(ScilaunchError, match=message):
        clean.clean(project, yes=True)


def test_clean_stage_without_name(project, capsys):
    """Test that an [[examples]] table without 'stage' gets a default name."""
    manifest = clean.load_manifest(project)
    del manifest["examples"][0]["stage"]
    clean.save_manifest(project, manifest)
    assert clean.clean(project, list_only=True) == 0
    assert "[1/2] Example files: " in capsys.readouterr().out


def test_clean_without_examples_file(project, capsys):
    """Test a project whose example list is missing (e.g., a clone, or no example files were added)."""
    (project / clean.EXAMPLES_NAME).unlink()
    assert clean.clean(project, yes=True) == 0
    assert "No example files listed in" in capsys.readouterr().out
    assert all((project / file).exists() for file in [*DATA_FILES, *CODE_FILES])  # nothing deleted


def test_clean_removes_bib_entry(project, capsys):
    """Test that the example entry of a BibTeX file (between %-marker lines) is removed with the other notes."""
    entry = "@Article{Doe2016,\n  title = {An example},\n}\n"
    bib = f"% Literature\n\n% scilaunch:examples\n{entry}% /scilaunch:examples\n\n@Book{{Own2026,\n}}\n"
    (project / "literature").mkdir()
    (project / "literature/proj.bib").write_text(bib, encoding="utf-8")
    manifest = clean.load_manifest(project)
    manifest["notes"] = [{"file": "literature/proj.bib", "sha256": clean.note_hash(entry)}]
    clean.save_manifest(project, manifest)
    assert clean.clean(project, yes=True) == 0
    assert (project / "literature/proj.bib").read_text(encoding="utf-8") == "% Literature\n\n@Book{Own2026,\n}\n"
    assert "Removed the example entry from literature/proj.bib" in capsys.readouterr().out


def write_bib_note(project, entry):
    """Write a BibTeX file with a marked example entry (listed under [[notes]] with the hash of `entry`)."""
    original = "@Article{Doe2016,\n  title = {An example},\n}\n"
    bib = f"% Literature\n\n% scilaunch:examples\n{entry}% /scilaunch:examples\n\n@Book{{Own2026,\n}}\n"
    (project / "literature").mkdir(exist_ok=True)
    (project / "literature/proj.bib").write_text(bib, encoding="utf-8")
    manifest = clean.load_manifest(project)
    manifest["notes"] = [{"file": "literature/proj.bib", "sha256": clean.note_hash(original)}]
    clean.save_manifest(project, manifest)


def test_clean_removes_untouched_bib_entry_without_asking(project, monkeypatch):
    """Test that the untouched example entry of a BibTeX file is removed without a question (example content)."""
    write_bib_note(project, "@Article{Doe2016,\n  title = {An example},\n}\n")
    delete_examples(project)
    monkeypatch.setattr("builtins.input", lambda _prompt="": pytest.fail("no question expected"))
    assert clean.clean(project) == 0
    assert "Doe2016" not in (project / "literature/proj.bib").read_text(encoding="utf-8")


def test_clean_asks_for_edited_bib_entry(project, monkeypatch, capsys):
    """Test that an edited example entry of a BibTeX file is asked for (default: keep)."""
    write_bib_note(project, "@Article{Doe2016,\n  title = {An example I cite},\n}\n")
    delete_examples(project)
    answers(monkeypatch, "")  # Enter: keep
    assert clean.clean(project) == 0
    assert "The example entry in literature/proj.bib was edited" in capsys.readouterr().out
    assert "Doe2016" in (project / "literature/proj.bib").read_text(encoding="utf-8")
