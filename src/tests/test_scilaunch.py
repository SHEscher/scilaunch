"""
Tests for scilaunch package.

Run with:

    pytest --cov --cov-report=html

The autouse fixture in `conftest.py` redirects `~/.cookiecutterrc` and the cookiecutter config to temporary folders.
"""

# %% Import
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import scilaunch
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


# scilaunch
def test_template_api():
    """Test that TEMPLATE_API is an integer above 1, the value the template assumes for scilaunch <= 0.3.1."""
    assert isinstance(scilaunch.TEMPLATE_API, int)
    assert scilaunch.TEMPLATE_API > 1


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


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_update_cookiecutterrc_keeps_line_endings(newline):
    """Test that a rewritten `.cookiecutterrc` keeps the line endings of the original file (on all platforms)."""
    write_rc(f"default_context:{newline}    full_name: Jane Doe{newline}    create_conda_env: true{newline}")
    project.update_cookiecutterrc()
    updated = project.COOKIECUTTERRC.read_bytes()
    assert b"package_manager: conda" in updated  # rewritten
    assert updated.count(newline.encode()) == updated.count(b"\n")  # every line break has the original ending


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
    assert "\n" not in out.strip()  # one line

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


def test_create_cookiecutterrc_quotes_values():
    """Test that names and emails with quotes, backslashes, and umlauts give valid YAML in `.cookiecutterrc`."""
    full_name = 'Ann "AJ" O\'Neil-M\u00fcller \\ PhD'
    email = "ann.o'neil@example.com"
    project.create_cookiecutterrc(no_input=True, extra_context={"full_name": full_name, "email": email})
    text = project.COOKIECUTTERRC.read_text(encoding="utf-8")
    default_context = yaml.safe_load(text)["default_context"]
    assert default_context["full_name"] == full_name
    assert default_context["email"] == email
    assert "M\u00fcller" in text  # readable, not escaped


# scilaunch.project: update of the local template clone
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def run_git(repo: Path, *args: str) -> str:
    """Run a git command in the given repository of a test and return its output."""
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)  # noqa: S603, S607
    return result.stdout.strip()


def commit_file(repo: Path, name: str) -> None:
    """Add and commit a file to the given repository of a test."""
    (repo / name).write_text(f"{name}\n", encoding="utf-8")
    run_git(repo, "add", name)
    run_git(repo, "commit", "--quiet", "-m", f"add {name}")


def head(repo: Path) -> str:
    """Return the commit of HEAD in the given repository of a test."""
    return run_git(repo, "rev-parse", "HEAD")


@pytest.fixture
def template_clone(tmp_path, monkeypatch):
    """
    Create a bare 'remote' template repository, a clone of it as local template, and a second clone to push from.

    Global and system git configs (e.g., commit signing) are ignored. `input()` fails unless a test replaces it.

    :return: local template clone, the other clone
    """
    global_config = tmp_path / "gitconfig"
    global_config.touch()
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    def no_input(prompt):
        msg = f"unexpected prompt: {prompt}"
        raise AssertionError(msg)

    monkeypatch.setattr("builtins.input", no_input)

    remote = tmp_path / "remote.git"
    run_git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(remote))
    clones = []
    for name in ["other", "research-project"]:
        clone = tmp_path / name
        run_git(tmp_path, "clone", "--quiet", str(remote), str(clone))
        run_git(clone, "config", "user.name", "Test Author")
        run_git(clone, "config", "user.email", "pytest@author.me")
        if not clones:  # the first clone fills the empty remote
            commit_file(clone, "README.md")
            run_git(clone, "push", "--quiet", "-u", "origin", "HEAD:main")
        clones.append(clone)
    other, template = clones
    return template, other


@needs_git
def test_update_local_template_up_to_date(template_clone, capsys):
    """Test that an up-to-date clone is left as it is without a prompt."""
    template, _ = template_clone
    before = head(template)
    project.update_local_template(template, verbose=True)
    assert "template is up-to-date." in capsys.readouterr().out
    assert head(template) == before


@needs_git
@pytest.mark.parametrize("answer", ["y", "n"])
def test_update_local_template_behind(template_clone, capsys, monkeypatch, answer):
    """Test that the update is offered for a clone that is behind, and fast-forwards it if accepted."""
    template, other = template_clone
    before = head(template)
    commit_file(other, "new.md")
    run_git(other, "push", "--quiet")
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or answer)

    project.update_local_template(template)
    out = capsys.readouterr().out
    assert len(prompts) == 1
    assert "(1 new commit(s) on origin/main)" in prompts[0]
    if answer == "y":
        assert head(template) == head(other)
        assert "Updated local version" in out
    else:
        assert head(template) == before
        assert "Using local version" in out


@needs_git
def test_update_local_template_ahead(template_clone, capsys):
    """Test that a clone with local commits only (e.g., the developer's clone) counts as up to date."""
    template, _ = template_clone
    commit_file(template, "local.md")
    before = head(template)
    project.update_local_template(template)
    assert not capsys.readouterr().out
    project.update_local_template(template, verbose=True)
    assert "up-to-date (with 1 local commit(s) that are not on origin/main)" in capsys.readouterr().out
    assert head(template) == before


@needs_git
def test_update_local_template_diverged(template_clone, capsys):
    """Test that a diverged clone is not updated, and the local version is used."""
    template, other = template_clone
    commit_file(template, "local.md")
    commit_file(other, "new.md")
    run_git(other, "push", "--quiet")
    before = head(template)
    project.update_local_template(template)
    out = capsys.readouterr().out
    assert "has 1 local commit(s) and lacks 1 commit(s) of origin/main" in out
    assert "Using local version" in out
    assert head(template) == before


@needs_git
def test_update_local_template_dirty(template_clone, capsys):
    """Test that a clone with uncommitted changes is not updated, and the local version is used."""
    template, other = template_clone
    commit_file(other, "new.md")
    run_git(other, "push", "--quiet")
    (template / "README.md").write_text("changed\n", encoding="utf-8")
    before = head(template)
    project.update_local_template(template)
    out = capsys.readouterr().out
    assert "has uncommitted changes" in out
    assert "Using local version" in out
    assert head(template) == before
    assert (template / "README.md").read_text(encoding="utf-8") == "changed\n"


@needs_git
def test_update_local_template_fails(template_clone, capsys, monkeypatch):
    """Test that a failed update reports git's message, and the local version is used."""
    template, other = template_clone
    commit_file(other, "new.md")
    run_git(other, "push", "--quiet")
    (template / "new.md").write_text("untracked\n", encoding="utf-8")  # would be overwritten by the update
    before = head(template)
    monkeypatch.setattr("builtins.input", lambda _prompt: "y")
    project.update_local_template(template)
    out = capsys.readouterr().out
    assert "Updating the 'research-project' template failed" in out
    assert "new.md" in out
    assert "Using local version" in out
    assert head(template) == before


@needs_git
def test_update_local_template_no_upstream(template_clone, capsys):
    """Test that a clone without upstream branch is used as it is."""
    template, _ = template_clone
    run_git(template, "branch", "--unset-upstream")
    project.update_local_template(template)
    out = capsys.readouterr().out
    assert "without an upstream branch" in out
    assert "Using local version" in out


@needs_git
@pytest.mark.parametrize("answer", ["y", "n"])
def test_update_local_template_fetch_fails(template_clone, tmp_path, capsys, monkeypatch, answer):
    """Test that a failed fetch asks whether to continue with the local version, and stops otherwise."""
    template, _ = template_clone
    run_git(template, "remote", "set-url", "origin", str(tmp_path / "missing.git"))
    monkeypatch.setattr("builtins.input", lambda _prompt: answer)
    if answer == "y":
        project.update_local_template(template)
    else:
        with pytest.raises(ScilaunchError, match="Unable to fetch data from the remote repository"):
            project.update_local_template(template)
    out = capsys.readouterr().out
    assert "missing.git" in out  # git's message
    assert ("Using local version" in out) == (answer == "y")


def test_update_local_template_without_git(tmp_path, capsys, monkeypatch):
    """Test that the update check is skipped without git, and no git command is started."""

    def no_subprocess(*_args, **_kwargs):
        msg = "no git command must be started"
        raise AssertionError(msg)

    monkeypatch.setattr(project.shutil, "which", lambda _cmd: None)
    monkeypatch.setattr(project.subprocess, "run", no_subprocess)
    project.update_local_template(tmp_path / "research-project", verbose=True)
    out = capsys.readouterr().out
    assert "git is not installed" in out
    assert "Using local version" in out


def test_create(temp_project_dir, tmp_path_factory, capfd, monkeypatch):
    """Test create()."""
    out_dir, test_project_name = temp_project_dir
    # The `cd` hint is relative to the working directory of scilaunch, which create() passes to the template hook.
    # PWD points elsewhere, as when scilaunch is started from another program with a different working directory.
    monkeypatch.chdir(out_dir)
    monkeypatch.setenv("PWD", str(tmp_path_factory.mktemp("unrelated")))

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
    assert "<!-- scilaunch:examples -->" in (project_dir / "README.md").read_text()
    assert not list(project_dir.rglob(".DS_Store"))
    assert not list(project_dir.rglob("__pycache__"))
    assert clean.clean(project_dir, yes=True) == 0
    assert "scilaunch:examples" not in (project_dir / "README.md").read_text()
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
    assert "scilaunch stopped (see above). No new project folder was left behind." in err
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


@pytest.mark.parametrize(
    ("args", "out_dir", "check_local_template"),
    [
        (["new", "PARENT"], "PARENT", True),
        (["new", "--no-template-check", "PARENT"], "PARENT", False),
        (["-o", "PARENT"], "PARENT", True),  # kept for scripts
        (["--out-dir", "PARENT"], "PARENT", True),
        (["--out_dir", "PARENT"], "PARENT", True),  # former spelling, kept as alias
        (["--no-template-check"], str(Path.cwd()), False),
        ([], str(Path.cwd()), True),
        (["new"], str(Path.cwd()), True),
    ],
)
def test_main_passes_options_to_create(monkeypatch, args, out_dir, check_local_template):
    """Test that main() passes the output directory and the template check option on to create()."""
    calls = []
    monkeypatch.setattr(main, "create", lambda **kwargs: calls.append(kwargs))
    monkeypatch.setattr(sys, "argv", ["scilaunch", *args])
    assert main.main() == 0
    assert calls == [{"out_dir": out_dir, "check_local_template": check_local_template, "verbose": False}]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["claen"], "Unknown command: 'claen'. Did you mean `scilaunch clean`?"),
        (["BrainAge"], "To create a project in the folder 'BrainAge', run `scilaunch new BrainAge`"),
        (["./clean"], "To create a project in the folder './clean', run `scilaunch new ./clean`"),
        (["-v", "clean"], "Put the command first, e.g., `scilaunch clean ...`."),
    ],
)
def test_main_rejects_unknown_words(capsys, monkeypatch, args, message):
    """Test that a word after `scilaunch` that is no command stops with a hint, instead of creating a project."""
    monkeypatch.setattr(main, "create", lambda **_kwargs: pytest.fail("create() must not run"))
    monkeypatch.setattr(sys, "argv", ["scilaunch", *args])
    assert main.main() == 2  # noqa: PLR2004
    assert message in capsys.readouterr().err


def test_main_no_suggestion_for_existing_folder(capsys, monkeypatch, tmp_path):
    """Test that an existing folder gets the hint for `scilaunch new`, but no suggestion of a similar command."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "news").mkdir()
    monkeypatch.setattr(sys, "argv", ["scilaunch", "news"])
    assert main.main() == 2  # noqa: PLR2004
    err = capsys.readouterr().err
    assert "Did you mean" not in err
    assert "run `scilaunch new news`" in err


def test_main_help_word(capsys, monkeypatch):
    """Test that `scilaunch help` prints the help (instead of creating a project in a folder 'help')."""
    monkeypatch.setattr(main, "create", lambda **_kwargs: pytest.fail("create() must not run"))
    monkeypatch.setattr(sys, "argv", ["scilaunch", "help"])
    assert main.main() == 0
    out = capsys.readouterr().out
    assert "scilaunch new [-h] [--no-template-check] [-v] [PARENT_DIR]" in out
    assert "\n  new         Create a research project structure in a parent folder" in out


def test_run_command_reports_os_errors(capsys):
    """Test that an OSError (e.g., no permission to write to the parent folder) stops without a traceback."""

    def no_permission():
        raise PermissionError(13, "Permission denied", "/read-only/project")

    assert main.run_command(no_permission) == 1
    assert "scilaunch stopped: [Errno 13] Permission denied: '/read-only/project'" in capsys.readouterr().err


def test_main_rejects_unknown_option(capsys, monkeypatch):
    """Test that main() stops with argparse's usage error on an unknown option, instead of ignoring it."""
    monkeypatch.setattr(main, "create", lambda **_kwargs: pytest.fail("create() must not run"))
    monkeypatch.setattr(sys, "argv", ["scilaunch", "--no-tempalte-check"])
    with pytest.raises(SystemExit) as exc_info:
        main.main()
    assert exc_info.value.code == 2  # noqa: PLR2004
    assert "unrecognized arguments: --no-tempalte-check" in capsys.readouterr().err


def test_main_clean_reports_invalid_manifest(tmp_path, capsys, monkeypatch):
    """Test that `scilaunch clean` reports an invalid `.scilaunch` file without a traceback."""
    (tmp_path / clean.MANIFEST_NAME).write_text("[[examples]\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["scilaunch", "clean", str(tmp_path)])
    assert main.main() == 1
    assert f"'{tmp_path / clean.MANIFEST_NAME}' is not valid TOML" in capsys.readouterr().err


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
