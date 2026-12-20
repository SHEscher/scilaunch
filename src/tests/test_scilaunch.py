"""
Tests for scilaunch package.

Run with:

    pytest --cov --cov-report=html

The autouse fixture in `conftest.py` redirects `~/.cookiecutterrc` and the cookiecutter config to temporary folders.
"""

# %% Import
import sys
from pathlib import Path

import pytest
import toml
import yaml
from cookiecutter.exceptions import FailedHookException
from scilaunch import clean, configs, main, project
from scilaunch.errors import ScilaunchError

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

TEMPLATE = {
    "package_manager": ["pixi", "uv", "conda", "pip", "none"],
    "notebook": ["marimo", "jupyter"],
    "init_git": True,
}


def write_rc(content: str) -> bytes:
    """Write the (temporary) `.cookiecutterrc` file as UTF-8 and return its bytes."""
    project.COOKIECUTTERRC.write_bytes(content.encode("utf-8"))
    return project.COOKIECUTTERRC.read_bytes()


def backup_path() -> Path:
    """Return the path of the backup of the (temporary) `.cookiecutterrc` file."""
    return project.COOKIECUTTERRC.with_name(project.COOKIECUTTERRC.name + project.BACKUP_SUFFIX)


@pytest.fixture
def temp_project_dir(tmp_path):
    """Return a temporary parent folder for a test project, and the project name."""
    return tmp_path, "testproject"


@pytest.fixture
def temp_cookiecutterrc():
    """Create a temporary `.cookiecutterrc` file (in the temporary home folder of the autouse fixture)."""
    # Use different 'boolean' styles
    cookiecutterrc = {
        "default_context": {
            "full_name": "Test Author",
            "email": "pytest@author.me",
            "create_conda_env": "y",  # legacy key, replaced by package_manager
            "init_git": "no",
            "linting": "ruff",
        },
        "abbreviations": {
            "gh": "https://github.com/{0}.git",
            "rp": "https://github.com/SHEscher/research-project.git",
        },
    }
    write_rc(yaml.dump(cookiecutterrc))
    return cookiecutterrc


# %% Test Functions o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


# scilaunch.configs
def test_configs():
    """Test create_config()."""
    assert Path(configs.path_to.templates.local.cookiecutterrc).exists()


# scilaunch.project
def test_tests_use_temporary_home():
    """Test that the autouse fixture keeps the tests away from the real home folder."""
    assert Path.home() / ".cookiecutterrc" != project.COOKIECUTTERRC


def test__check_str_to_bool():
    """Test _check_str_to_bool()."""
    for val in ["n", "No", "False", "f", "0", "off"]:
        assert not project._check_str_to_bool(val)

    for val in ["y", "Yes", "true", "T", "1", "on"]:
        assert project._check_str_to_bool(val)

    for val in ["a", "b0", "D", "TR", "fA", "g"]:
        assert project._check_str_to_bool(val) is None


def test__check_int_to_bool():
    """Test _check_int_to_bool()."""
    for val in [0, 0.0]:
        assert not project._check_int_to_bool(val)
    for val in [1, 1.0]:
        assert project._check_int_to_bool(val)
    for val in [2, 2.0, -1, -1.0]:
        assert project._check_int_to_bool(val) is None


def test_check_booleans_in_cookiecutterrc():
    """Test check_booleans_in_cookiecutterrc()."""
    default_context = {"init_git": "no"}
    changes = project.check_booleans_in_cookiecutterrc(default_context, TEMPLATE)
    assert default_context["init_git"] is False
    assert changes == ["'init_git: no' -> 'init_git: false'"]

    # Valid booleans and missing keys are fine
    assert project.check_booleans_in_cookiecutterrc({"init_git": True}, TEMPLATE) == []
    assert project.check_booleans_in_cookiecutterrc({}, TEMPLATE) == []

    with pytest.raises(ScilaunchError, match=r"Invalid value for 'init_git' in '.*\.cookiecutterrc': 'invalid'"):
        project.check_booleans_in_cookiecutterrc({"init_git": "invalid"}, TEMPLATE)


def test_check_choices_in_cookiecutterrc():
    """Test check_choices_in_cookiecutterrc()."""
    project.check_choices_in_cookiecutterrc({"package_manager": "uv", "notebook": "jupyter"}, TEMPLATE)
    project.check_choices_in_cookiecutterrc({}, TEMPLATE)

    with pytest.raises(ScilaunchError, match=r"Invalid value for 'package_manager' in .*: 'poetry'"):
        project.check_choices_in_cookiecutterrc({"package_manager": "poetry"}, TEMPLATE)
    with pytest.raises(ScilaunchError, match=r"Invalid value for 'notebook' in .*: 'vscode'"):
        project.check_choices_in_cookiecutterrc({"notebook": "vscode"}, TEMPLATE)


@pytest.mark.parametrize(
    ("legacy", "package_manager"), [("y", "conda"), (True, "conda"), (False, "none"), (0, "none")]
)
def test_migrate_cookiecutterrc(legacy, package_manager):
    """Test migrate_cookiecutterrc(): create_conda_env true -> conda, false -> none (and the legacy key stays)."""
    default_context = {"create_conda_env": legacy}
    changes = project.migrate_cookiecutterrc(default_context)
    assert default_context == {"create_conda_env": legacy, "package_manager": package_manager}
    assert f"is now 'package_manager: {package_manager}'" in changes[0]

    # The second run changes nothing (package_manager is set now)
    assert project.migrate_cookiecutterrc(default_context) == []
    assert default_context == {"create_conda_env": legacy, "package_manager": package_manager}


def test_migrate_cookiecutterrc_keeps_package_manager():
    """Test that migrate_cookiecutterrc() does not overwrite a package manager set by the user."""
    default_context = {"create_conda_env": True, "package_manager": "uv"}
    assert project.migrate_cookiecutterrc(default_context) == []
    assert default_context["package_manager"] == "uv"


def test_migrate_cookiecutterrc_invalid():
    """Test that migrate_cookiecutterrc() stops on values that are no booleans."""
    with pytest.raises(ScilaunchError, match=r"Invalid value for 'create_conda_env' in .*: 'maybe'"):
        project.migrate_cookiecutterrc({"create_conda_env": "maybe"})


@pytest.mark.parametrize(
    "content",
    [
        "",  # empty file
        "abbreviations:\n    gh: https://github.com/{0}.git\n",  # no default_context
        "default_context:\n",  # empty default_context
        "default_context:\n    full_name: Test Author\n    package_manager: uv\n",  # no init_git
        "# my defaults\ndefault_context:\n    init_git: true  # keep this comment\n",  # valid, with comments
    ],
)
def test_update_cookiecutterrc_accepts_missing_keys(content):
    """Test that update_cookiecutterrc() accepts files with missing keys and leaves valid files untouched."""
    original = write_rc(content)
    mtime = project.COOKIECUTTERRC.stat().st_mtime_ns
    project.update_cookiecutterrc()
    assert project.COOKIECUTTERRC.read_bytes() == original
    assert project.COOKIECUTTERRC.stat().st_mtime_ns == mtime
    assert not backup_path().exists()


@pytest.mark.parametrize(
    ("content", "match"),
    [
        ("default_context:\n    init_git: maybe\n", "Invalid value for 'init_git' in '.*cookiecutterrc': 'maybe'"),
        ("default_context:\n    init_git:\n", "Invalid value for 'init_git' in .*: None"),
        ("default_context:\n    package_manager: poetry\n", "Invalid value for 'package_manager' in .*: 'poetry'"),
        ("default_context:\n    create_conda_env: maybe\n", "Invalid value for 'create_conda_env' in .*: 'maybe'"),
        ("default_context: [full_name]\n", "'default_context' in '.*cookiecutterrc' must contain keys with values"),
        ("- just a list\n", "'.*cookiecutterrc' must contain keys with values"),
        ("default_context:\n  full_name: 'unclosed\n", "'.*cookiecutterrc' is not valid YAML"),
    ],
)
def test_update_cookiecutterrc_invalid(content, match):
    """Test that update_cookiecutterrc() stops on invalid content (naming the file and key) and changes nothing."""
    original = write_rc(content)
    with pytest.raises(ScilaunchError, match=match):
        project.update_cookiecutterrc()
    assert project.COOKIECUTTERRC.read_bytes() == original
    assert not backup_path().exists()


def test_update_cookiecutterrc_not_utf8():
    """Test that update_cookiecutterrc() stops on a file that is no UTF-8 text."""
    project.COOKIECUTTERRC.write_bytes("default_context:\n    full_name: J\u00fcrgen\n".encode("cp1252"))
    with pytest.raises(ScilaunchError, match="is not UTF-8 text"):
        project.update_cookiecutterrc()


def test_update_cookiecutterrc_rewrites_once(capsys):
    """Test that update_cookiecutterrc() migrates, keeps umlauts and the key order, and backs up the original once."""
    content = (
        "default_context:\n"
        "    full_name: J\u00fcrgen M\u00fcller-\u00d6zt\u00fcrk\n"
        "    create_conda_env: 'y'\n"
        "    init_git: 'no'\n"
        "abbreviations:\n"
        "    gh: https://github.com/{0}.git\n"
    )
    original = write_rc(content)
    project.update_cookiecutterrc()
    out, _ = capsys.readouterr()

    updated = project.COOKIECUTTERRC.read_bytes()
    assert "full_name: J\u00fcrgen M\u00fcller-\u00d6zt\u00fcrk\n".encode() in updated
    config = yaml.safe_load(updated.decode("utf-8"))
    assert list(config) == ["default_context", "abbreviations"]
    assert config["default_context"] == {
        "full_name": "J\u00fcrgen M\u00fcller-\u00d6zt\u00fcrk",
        "create_conda_env": "y",
        "init_git": False,
        "package_manager": "conda",
    }
    assert "\n    init_git: false\n" in updated.decode("utf-8")  # same indentation style as before
    assert backup_path().read_bytes() == original
    assert f"Updated {project.COOKIECUTTERRC}: " in out
    assert "'init_git: no' -> 'init_git: false'" in out
    assert f"Your original file: {backup_path()}" in out
    assert "\n" not in out.strip().removeprefix("\033[33m\n")  # one line

    # The second run changes nothing
    mtime = project.COOKIECUTTERRC.stat().st_mtime_ns
    project.update_cookiecutterrc()
    assert project.COOKIECUTTERRC.stat().st_mtime_ns == mtime
    assert not capsys.readouterr().out

    # A later rewrite keeps the first backup
    write_rc("default_context:\n    init_git: 'yes'\n")
    project.update_cookiecutterrc()
    assert yaml.safe_load(project.COOKIECUTTERRC.read_text(encoding="utf-8"))["default_context"]["init_git"] is True
    assert backup_path().read_bytes() == original

    # No temporary files are left behind
    assert not list(project.COOKIECUTTERRC.parent.glob("*.tmp"))


def test_update_cookiecutterrc_atomic(monkeypatch):
    """Test that a failed write leaves the original file intact and no temporary files behind."""
    original = write_rc("default_context:\n    init_git: 'no'\n")

    def failing_replace(*_args):
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(Path, "replace", failing_replace)
    with pytest.raises(OSError, match="disk full"):
        project.update_cookiecutterrc()
    assert project.COOKIECUTTERRC.read_bytes() == original
    assert not list(project.COOKIECUTTERRC.parent.glob("*.tmp"))


def test_update_cookiecutterrc_keeps_symlink(tmp_path):
    """Test that a `.cookiecutterrc` symlink (e.g., into a dotfiles repository) stays a link to the updated file."""
    target = tmp_path / "dotfiles" / ".cookiecutterrc"
    target.parent.mkdir()
    target.write_text("default_context:\n    init_git: 'no'\n", encoding="utf-8")
    project.COOKIECUTTERRC.symlink_to(target)

    project.update_cookiecutterrc()
    assert project.COOKIECUTTERRC.is_symlink()
    assert yaml.safe_load(target.read_text(encoding="utf-8"))["default_context"]["init_git"] is False
    assert not list(target.parent.glob("*.tmp"))
    assert not backup_path().is_symlink()


def test_create_cookiecutterrc(capsys, temp_cookiecutterrc):
    """Test create_cookiecutterrc()."""
    _ = temp_cookiecutterrc

    # Test case when the .cookiecutterrc file is present
    project.create_cookiecutterrc(verbose=True)
    out, _ = capsys.readouterr()  # _ = err
    assert f"Using existing {project.COOKIECUTTERRC} to fill defaults." in out
    assert f"Updated {project.COOKIECUTTERRC}: " in out

    # Test case when no file is present
    project.COOKIECUTTERRC.unlink()
    project.create_cookiecutterrc(no_input=True)
    default_context = yaml.safe_load(project.COOKIECUTTERRC.read_text(encoding="utf-8"))["default_context"]
    assert default_context["package_manager"] == "pixi"
    assert default_context["init_git"] is True
    assert not list(project.COOKIECUTTERRC.parent.glob("*.tmp"))


def test_create(temp_project_dir, capfd, monkeypatch):
    """Test create()."""
    out_dir, test_project_name = temp_project_dir
    monkeypatch.setenv("PWD", str(out_dir))  # the calling shell's working directory (used for the `cd` hint)

    project.create(
        out_dir=out_dir,
        create_cc_rc=False,
        check_local_template=False,
        no_input=True,
        extra_context={
            "full_name": "test_author",
            "email": "test@test.ts",
            "project_name": test_project_name,
            "package_manager": "none",
            "init_git": False,
        },
    )
    assert (out_dir / test_project_name).exists()
    assert toml.load(out_dir / test_project_name / "pyproject.toml")["project"]["name"] == test_project_name
    # The template hook prints the next steps (output of a subprocess, hence capfd), starting with the `cd` hint
    out, _ = capfd.readouterr()
    cd_hint = f"cd {test_project_name}\033[0m"
    assert cd_hint in out
    assert out.index(cd_hint) < out.index("scilaunch clean")

    # `scilaunch clean` removes the note about the example files from README.md (the template hook and scilaunch
    # hash the note the same way), and the hook removed junk files copied from the template
    project_dir = out_dir / test_project_name
    assert "scilaunch clean" in (project_dir / "README.md").read_text()
    assert not list(project_dir.rglob(".DS_Store"))
    assert not list(project_dir.rglob("__pycache__"))
    assert clean.clean(project_dir, yes=True) == 0
    assert "scilaunch clean" not in (project_dir / "README.md").read_text()
    assert "\n\n\n" not in (project_dir / "README.md").read_text()
    manifest = clean.load_manifest(project_dir)
    assert "examples" not in manifest
    assert "notes" not in manifest


# scilaunch.main
def test_main_stops_on_hook_failure(capsys, monkeypatch):
    """Test that main() stops without a traceback if a template hook fails (e.g., missing package manager)."""

    def failing_create(**_kwargs):
        msg = "Hook script failed (exit status: 1)"
        raise FailedHookException(msg)

    monkeypatch.setattr(main, "create", failing_create)
    monkeypatch.setattr(sys, "argv", ["scilaunch"])
    assert main.main() == 1
    out, err = capsys.readouterr()
    assert "scilaunch stopped" in err
    assert not out


def test_main_reports_invalid_cookiecutterrc(capsys, monkeypatch):
    """Test that main() prints problems with the user's config to stderr, without a traceback."""
    write_rc("default_context:\n    package_manager: poetry\n")
    monkeypatch.setattr(sys, "argv", ["scilaunch"])
    assert main.main() == 1
    out, err = capsys.readouterr()
    assert f"scilaunch stopped: Invalid value for 'package_manager' in '{project.COOKIECUTTERRC}'" in err
    assert "Choose one of: pixi, uv, conda, pip, none" in err
    assert "Traceback" not in out + err


@pytest.mark.parametrize(
    ("error", "exit_code", "message"), [(KeyboardInterrupt, 130, "scilaunch was stopped"), (EOFError, 1, "no input")]
)
def test_main_stopped_by_user(capsys, monkeypatch, error, exit_code, message):
    """Test that main() stops quietly on Ctrl+C (exit code 130) and on missing input for a prompt."""

    def interrupted_create(**_kwargs):
        raise error

    monkeypatch.setattr(main, "create", interrupted_create)
    monkeypatch.setattr(sys, "argv", ["scilaunch"])
    assert main.main() == exit_code
    assert message in capsys.readouterr().err


def test_main_clean_reports_invalid_manifest(tmp_path, capsys, monkeypatch):
    """Test that `scilaunch clean` reports an invalid `.scilaunch` file without a traceback."""
    (tmp_path / clean.MANIFEST_NAME).write_text("[[examples]\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["scilaunch", "clean", str(tmp_path)])
    assert main.main() == 1
    assert f"'{tmp_path / clean.MANIFEST_NAME}' is not valid TOML" in capsys.readouterr().err


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
