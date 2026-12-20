"""
Tests for scilaunch package.

Run with:

    pytest --cov --cov-report=html

"""

# %% Import
import shutil
import sys
from pathlib import Path

import pytest
import toml
import yaml
from cookiecutter.exceptions import FailedHookException
from scilaunch import clean, configs, main, project

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


@pytest.fixture
def temp_scilaunch_cache():
    """Create temp cache dir."""
    scilaunch_cache = Path.home() / ".cache/scilaunch"
    test_project_name = "testproject"

    yield scilaunch_cache, test_project_name

    # Tear down
    # Remove the test project
    if (scilaunch_cache / test_project_name).exists():
        shutil.rmtree(scilaunch_cache / test_project_name)

    # Check if the cache dir is empty, if so, remove it
    if not list(scilaunch_cache.iterdir()):
        scilaunch_cache.rmdir()


@pytest.fixture
def temp_cookiecutterrc():
    """Create temporary ~/.cookiecutterrc file."""
    if project.COOKIECUTTERRC.exists():
        # Make backup
        project.COOKIECUTTERRC.rename(project.COOKIECUTTERRC.with_suffix(".bak"))

    # Create dir
    project.COOKIECUTTERRC.parent.mkdir(parents=True, exist_ok=True)

    # Create a temporary cookiecutterrc file (use different 'boolean' styles)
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
    # Write a temporary file
    with project.COOKIECUTTERRC.open("w") as f:
        yaml.dump(cookiecutterrc, f)

    # Read the updated file
    with project.COOKIECUTTERRC.open() as f:
        cookiecutterrc = yaml.safe_load(f)

    yield cookiecutterrc

    # Tear down
    if project.COOKIECUTTERRC.exists():
        project.COOKIECUTTERRC.unlink()
    if project.COOKIECUTTERRC.with_suffix(".bak").exists():
        # Restore backup
        project.COOKIECUTTERRC.with_suffix(".bak").rename(project.COOKIECUTTERRC)


# %% Test Functions o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


# scilaunch.configs
def test_configs():
    """Test create_config()."""
    assert Path(configs.path_to.templates.local.cookiecutterrc).exists()


# scilaunch.project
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


def test_check_booleans_in_cookiecutterrc(capsys, temp_cookiecutterrc):
    """Test check_booleans_in_cookiecutterrc()."""
    # Create a temporary cookiecutterrc file
    _ = temp_cookiecutterrc

    # Update boolean values
    project.check_booleans_in_cookiecutterrc()
    out, _ = capsys.readouterr()  # _ = err

    # Read the updated file
    with project.COOKIECUTTERRC.open() as f:
        cookiecutterrc = yaml.safe_load(f)

    # Check if boolean values are updated
    assert cookiecutterrc["default_context"]["init_git"] is False
    assert ".cookiecutterrc boolean default values ..." in out

    # Check in valid case
    cookiecutterrc["default_context"]["init_git"] = "invalid"
    with project.COOKIECUTTERRC.open("w") as f:
        yaml.dump(cookiecutterrc, f)

    with pytest.raises(TypeError, match="Invalid type for 'init_git':"):
        project.check_booleans_in_cookiecutterrc()


def test_check_choices_in_cookiecutterrc(temp_cookiecutterrc):
    """Test check_choices_in_cookiecutterrc()."""
    cookiecutterrc = temp_cookiecutterrc

    # Valid choice
    cookiecutterrc["default_context"]["package_manager"] = "uv"
    with project.COOKIECUTTERRC.open("w") as f:
        yaml.dump(cookiecutterrc, f)
    project.check_choices_in_cookiecutterrc()

    # Invalid choice
    cookiecutterrc["default_context"]["package_manager"] = "poetry"
    with project.COOKIECUTTERRC.open("w") as f:
        yaml.dump(cookiecutterrc, f)
    with pytest.raises(ValueError, match="Invalid value for 'package_manager': poetry"):
        project.check_choices_in_cookiecutterrc()

    # Notebook tool
    cookiecutterrc["default_context"]["package_manager"] = "pixi"
    cookiecutterrc["default_context"]["notebook"] = "jupyter"
    with project.COOKIECUTTERRC.open("w") as f:
        yaml.dump(cookiecutterrc, f)
    project.check_choices_in_cookiecutterrc()

    cookiecutterrc["default_context"]["notebook"] = "vscode"
    with project.COOKIECUTTERRC.open("w") as f:
        yaml.dump(cookiecutterrc, f)
    with pytest.raises(ValueError, match="Invalid value for 'notebook': vscode"):
        project.check_choices_in_cookiecutterrc()


def test_migrate_cookiecutterrc(capsys, temp_cookiecutterrc):
    """Test migrate_cookiecutterrc()."""
    _ = temp_cookiecutterrc  # contains the legacy key: create_conda_env: "y"

    project.migrate_cookiecutterrc()
    out, _ = capsys.readouterr()
    with project.COOKIECUTTERRC.open() as f:
        cookiecutterrc = yaml.safe_load(f)
    assert "create_conda_env" not in cookiecutterrc["default_context"]
    assert cookiecutterrc["default_context"]["package_manager"] == "conda"
    assert "'create_conda_env' is replaced by 'package_manager: conda'" in out

    # Nothing left to migrate
    project.migrate_cookiecutterrc()
    out, _ = capsys.readouterr()
    assert not out

    # create_conda_env: false -> key removed, the template's default package manager applies
    del cookiecutterrc["default_context"]["package_manager"]
    cookiecutterrc["default_context"]["create_conda_env"] = False
    with project.COOKIECUTTERRC.open("w") as f:
        yaml.dump(cookiecutterrc, f)
    project.migrate_cookiecutterrc()
    out, _ = capsys.readouterr()
    with project.COOKIECUTTERRC.open() as f:
        default_context = yaml.safe_load(f)["default_context"]
    assert "create_conda_env" not in default_context
    assert "package_manager" not in default_context
    assert "replaced by the template's default package manager" in out


def test_create_cookiecutterrc(capsys, temp_cookiecutterrc):
    """Test create_cookiecutterrc()."""
    # Create a temporary cookiecutterrc file
    _ = temp_cookiecutterrc

    # Test case when the .cookiecutterrc file is present
    project.create_cookiecutterrc(verbose=True)
    out, _ = capsys.readouterr()  # _ = err
    assert f"Using existing {project.COOKIECUTTERRC} to fill defaults." in out
    assert f"Updating {project.COOKIECUTTERRC} boolean default values" in out

    # Test case when no file is present
    # Remove .cookiecutterrc file temporarily
    project.COOKIECUTTERRC.unlink()  # if there was a file before, it will be restored in teardown

    project.create_cookiecutterrc(no_input=True)
    assert project.COOKIECUTTERRC.exists()


def test_create(temp_scilaunch_cache, capfd, monkeypatch):
    """Test create()."""
    scilaunch_cache, test_project_name = temp_scilaunch_cache
    monkeypatch.setenv("PWD", str(scilaunch_cache))  # the calling shell's working directory (used for the `cd` hint)

    project.create(
        out_dir=scilaunch_cache,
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
    assert (scilaunch_cache / test_project_name).exists()
    assert toml.load(scilaunch_cache / test_project_name / "pyproject.toml")["project"]["name"] == test_project_name
    # The template hook prints the next steps (output of a subprocess, hence capfd), starting with the `cd` hint
    out, _ = capfd.readouterr()
    cd_hint = f"cd {test_project_name}\033[0m"
    assert cd_hint in out
    assert out.index(cd_hint) < out.index("scilaunch clean")

    # `scilaunch clean` removes the note about the example files from README.md (the template hook and scilaunch
    # hash the note the same way), and the hook removed junk files copied from the template
    project_dir = scilaunch_cache / test_project_name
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
    out, _ = capsys.readouterr()
    assert "scilaunch stopped" in out


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
