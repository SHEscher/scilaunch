"""
Tests for scilaunch.settings (`scilaunch config`).

All tests use a temporary `.cookiecutterrc` file (see the fixture `isolated_home` in conftest.py).

Run with:

    pytest src/tests/test_settings.py

"""

# %% Import
import sys

import pytest
import yaml
from scilaunch import main, rc, settings
from scilaunch.errors import ScilaunchError

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

RC = (
    "default_context:\n"
    "    full_name: Jane Doe\n"
    "    email: jane@example.org\n"
    "    package_manager: uvv\n"  # a typo
    "    init_git: true\n"
    "abbreviations:\n"
    "    gh: https://github.com/{0}.git\n"
)


@pytest.fixture
def rc_file():
    """Write a .cookiecutterrc file with a typo in package_manager (and no notebook), and return its path."""
    rc.COOKIECUTTERRC.write_text(RC, encoding="utf-8")
    return rc.COOKIECUTTERRC


def answers(monkeypatch, *replies):
    """Answer the next input() calls with the given replies."""
    replies = iter(replies)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(replies))


def read_rc():
    """Return the content of the .cookiecutterrc file."""
    return yaml.safe_load(rc.COOKIECUTTERRC.read_text(encoding="utf-8"))


def backup_path():
    """Return the path of the backup of the .cookiecutterrc file."""
    return rc.COOKIECUTTERRC.with_name(rc.COOKIECUTTERRC.name + rc.BACKUP_SUFFIX)


# %% Tests >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def test_list_marks_invalid_and_unset_values(rc_file, capsys):
    """Test that `scilaunch config --list` shows the values, marks the typo, and changes nothing."""
    before = rc_file.read_bytes()
    assert settings.config_main(["--list"]) == 1  # an invalid value is left
    out = capsys.readouterr().out
    assert "full_name        Jane Doe\n" in out
    assert "package_manager  uvv" in out
    assert "Choose one of: pixi, uv, conda, pip, none" in out
    assert "notebook         " in out
    assert "not set" in out
    assert rc_file.read_bytes() == before


def test_set_fixes_typo(rc_file, capsys):
    """Test that `scilaunch config KEY VALUE` fixes a value and keeps the other entries (with a backup)."""
    original = rc_file.read_bytes()
    assert settings.config_main(["package_manager", "uv"]) == 0
    assert "package_manager: uvv -> uv" in capsys.readouterr().out
    config = read_rc()
    assert config["default_context"]["package_manager"] == "uv"
    assert config["default_context"]["full_name"] == "Jane Doe"
    assert config["abbreviations"] == {"gh": "https://github.com/{0}.git"}
    assert backup_path().read_bytes() == original
    assert settings.list_settings() == 0


@pytest.mark.usefixtures("rc_file")
def test_set_converts_booleans():
    """Test that yes/no values are written as booleans."""
    assert settings.config_main(["init_git", "no"]) == 0
    assert read_rc()["default_context"]["init_git"] is False


def test_set_same_value_writes_nothing(rc_file, capsys):
    """Test that setting a value that is already set leaves the file as it is."""
    before = rc_file.read_bytes()
    assert settings.config_main(["full_name", "Jane Doe"]) == 0
    assert "already set" in capsys.readouterr().out
    assert rc_file.read_bytes() == before
    assert not backup_path().exists()


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("notebook", "marrimo", "Choose one of: marimo, jupyter"),
        ("init_git", "maybe", "Use yes or no"),
        ("color", "red", "Unknown key: 'color'"),
    ],
)
def test_set_rejects_invalid_input(rc_file, key, value, message):
    """Test that invalid values and unknown keys are rejected without changing the file."""
    before = rc_file.read_bytes()
    with pytest.raises(ScilaunchError, match=message):
        settings.config_main([key, value])
    assert rc_file.read_bytes() == before


@pytest.mark.usefixtures("rc_file")
def test_configure_asks_for_invalid_values(monkeypatch, capsys):
    """Test that Enter keeps valid values, an invalid value must be fixed, and an unset key can stay unset."""
    # full_name, email: keep; package_manager: Enter is refused (invalid), then a typo, then uv;
    # notebook: stays unset; init_git: keep
    answers(monkeypatch, "", "", "", "uvvv", "uv", "", "")
    assert settings.config_main([]) == 0
    out = capsys.readouterr().out
    assert "The current value is invalid. Invalid value for 'package_manager': 'uvv'" in out
    assert "Please enter a valid value" in out
    assert "package_manager: uvv -> uv" in out
    default_context = read_rc()["default_context"]
    assert default_context == {
        "full_name": "Jane Doe",
        "email": "jane@example.org",
        "package_manager": "uv",
        "init_git": True,
    }


def test_configure_without_changes_writes_nothing(rc_file, monkeypatch, capsys):
    """Test that keeping every value leaves the file as it is."""
    rc_file.write_text(RC.replace("uvv", "uv"), encoding="utf-8")
    before = rc_file.read_bytes()
    answers(monkeypatch, "", "", "", "", "")
    assert settings.config_main([]) == 0
    assert "Nothing changed" in capsys.readouterr().out
    assert rc_file.read_bytes() == before


def test_configure_creates_missing_file(monkeypatch):
    """Test that `scilaunch config` without a .cookiecutterrc file asks for all defaults like the first run."""
    called = []
    monkeypatch.setattr(rc, "create_cookiecutterrc", lambda: called.append(True))
    assert settings.config_main([]) == 0
    assert called == [True]


def test_path_prints_only_the_path(rc_file, capsys):
    """Test that `scilaunch config --path` prints just the path (for an editor), and changes nothing."""
    before = rc_file.read_bytes()
    assert settings.config_main(["--path"]) == 0
    captured = capsys.readouterr()
    assert captured.out == f"{rc_file}\n"
    assert captured.err == ""
    assert rc_file.read_bytes() == before


def test_path_without_file(capsys):
    """Test that --path also works before the file exists, with a hint on stderr."""
    assert settings.config_main(["-p"]) == 0
    captured = capsys.readouterr()
    assert captured.out == f"{rc.COOKIECUTTERRC}\n"
    assert "does not exist yet" in captured.err
    assert not rc.COOKIECUTTERRC.exists()


@pytest.mark.parametrize("argv", [["--path", "notebook"], ["--list", "--path"]])
def test_path_rejects_other_arguments(argv, capsys):
    """Test that --path takes no KEY and cannot be combined with --list."""
    with pytest.raises(SystemExit):
        settings.config_main(argv)
    assert "error" in capsys.readouterr().err


def test_list_and_set_need_file():
    """Test that --list and KEY VALUE stop with a hint if there is no .cookiecutterrc file yet."""
    for argv in (["--list"], ["notebook", "marimo"]):
        with pytest.raises(ScilaunchError, match="does not exist yet"):
            settings.config_main(argv)
    assert not rc.COOKIECUTTERRC.exists()


def test_set_keeps_line_endings_and_migrates():
    """Test that a CRLF file stays CRLF, and that create_conda_env is migrated on the first write."""
    rc.COOKIECUTTERRC.write_bytes(b"default_context:\r\n    create_conda_env: false\r\n")
    assert settings.config_main(["notebook", "marimo"]) == 0
    text = rc.COOKIECUTTERRC.read_bytes()
    assert b"\r\n" in text
    assert b"\n" not in text.replace(b"\r\n", b"")
    default_context = read_rc()["default_context"]
    assert default_context["package_manager"] == "none"
    assert default_context["notebook"] == "marimo"


@pytest.mark.usefixtures("rc_file")
def test_main_dispatches_config(monkeypatch, capsys):
    """Test that `scilaunch config` is dispatched from main(), and that wrong arguments are rejected."""
    monkeypatch.setattr(sys, "argv", ["scilaunch", "config", "notebook", "jupyter"])
    assert main.main() == 0
    assert read_rc()["default_context"]["notebook"] == "jupyter"

    monkeypatch.setattr(sys, "argv", ["scilaunch", "config", "notebook"])
    with pytest.raises(SystemExit) as exc:
        main.main()
    assert exc.value.code == 2  # noqa: PLR2004 (argparse's exit status for usage errors)
    assert "give a VALUE" in capsys.readouterr().err


def test_config_works_with_invalid_legacy_key(capsys):
    """Test that an invalid create_conda_env does not block `scilaunch config`, and package_manager replaces it."""
    rc.COOKIECUTTERRC.write_text("default_context:\n    create_conda_env: maybe\n", encoding="utf-8")
    assert settings.config_main(["--list"]) == 0
    assert "Set 'package_manager' instead" in capsys.readouterr().out
    assert settings.config_main(["package_manager", "uv"]) == 0
    assert read_rc()["default_context"]["package_manager"] == "uv"


def test_config_reports_migration(capsys):
    """Test that the migration of create_conda_env is listed, and reported when it is written."""
    rc.COOKIECUTTERRC.write_text("default_context:\n    create_conda_env: false\n", encoding="utf-8")
    assert settings.config_main(["--list"]) == 0
    assert "This is written to the file with the next change" in capsys.readouterr().out
    assert "package_manager" not in read_rc()["default_context"]
    assert settings.config_main(["notebook", "marimo"]) == 0
    out = capsys.readouterr().out
    assert "'create_conda_env: false' is now 'package_manager: none'" in out
    assert "notebook: (not set) -> marimo" in out


def test_config_rejects_empty_values(monkeypatch, capsys):
    """Test that empty (null) values are invalid, full_name must not be empty, and email may be empty."""
    rc.COOKIECUTTERRC.write_text("default_context:\n    full_name:\n    email:\n", encoding="utf-8")
    assert settings.config_main(["--list"]) == 1
    assert "has no value in the file" in capsys.readouterr().out
    with pytest.raises(ScilaunchError, match="must not be empty"):
        settings.config_main(["full_name", ""])
    assert settings.config_main(["email", ""]) == 0
    assert read_rc()["default_context"]["email"] == ""
    # guided: full_name must be entered (Enter is refused), the rest is kept or stays unset
    answers(monkeypatch, "", "Max Mustermann", "", "", "", "")
    assert settings.config_main([]) == 0
    assert read_rc()["default_context"]["full_name"] == "Max Mustermann"


@pytest.mark.usefixtures("rc_file")
@pytest.mark.parametrize("email", ["max@example", "max@example.c", "not an email"])
def test_config_rejects_invalid_email(email):
    """Test that email addresses are checked (as CITATION.cff expects them)."""
    with pytest.raises(ScilaunchError, match="Invalid email address"):
        settings.config_main(["email", email])


@pytest.mark.usefixtures("rc_file")
def test_config_hints_quotes(capsys):
    """Test the hint for a value with spaces that is not in quotes."""
    with pytest.raises(SystemExit):
        settings.config_main(["full_name", "Max", "Mustermann"])
    assert "Put a value with spaces in quotes" in capsys.readouterr().err


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END


@pytest.mark.parametrize(("key", "value"), [("full_name", "NAME LASTNAME"), ("email", "NAME@EXAMPLE.com")])
def test_placeholders_are_invalid(key, value):
    """Test that the placeholders of the `.cookiecutterrc` template are no valid defaults."""
    with pytest.raises(ScilaunchError, match="is still the placeholder"):
        rc.parse_value(key, value, rc.load_template_json())


def test_first_run_asks_again_for_placeholders(monkeypatch, capsys):
    """Test that the first run asks again for defaults that are still placeholders (e.g., after pressing Enter)."""
    text = (
        "default_context:\n    full_name: 'NAME LASTNAME'\n    email: 'max@example.org'\n"
        "    package_manager: uv\n    notebook: marimo\n    init_git: True\nabbreviations:\n    gh: x\n"
    )
    answers(monkeypatch, "", "Max Mustermann")  # Enter is refused: the placeholder cannot stay
    config = yaml.safe_load(rc.replace_placeholders(text))
    assert config["default_context"]["full_name"] == "Max Mustermann"
    assert config["default_context"]["email"] == "max@example.org"
    assert config["abbreviations"] == {"gh": "x"}
    assert "is still the placeholder 'NAME LASTNAME'" in capsys.readouterr().out
    assert rc.replace_placeholders(text.replace("NAME LASTNAME", "Max")) == text.replace("NAME LASTNAME", "Max")
