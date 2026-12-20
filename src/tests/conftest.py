"""Shared fixtures for the tests of `scilaunch`."""

# %% Import
import pytest
import yaml
from scilaunch import project

# %% Fixtures >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


@pytest.fixture(autouse=True)
def isolated_home(tmp_path_factory, monkeypatch):
    """
    Keep all tests away from the user's files in the home folder.

    `scilaunch` writes `~/.cookiecutterrc`, and cookiecutter reads it and writes replay files to
    `~/.cookiecutter_replay`. Both are redirected to temporary folders. HOME stays as it is, since `test_create`
    reads the local template clone in `~/.cookiecutters/research-project`.
    """
    home = tmp_path_factory.mktemp("home")  # separate from tmp_path, which tests use as project folder
    monkeypatch.setattr(project, "COOKIECUTTERRC", home / ".cookiecutterrc")

    config = home / "cookiecutter_config.yaml"
    config.write_text(
        yaml.dump({"replay_dir": str(home / "replay"), "cookiecutters_dir": str(home / "cookiecutters")}),
        encoding="utf-8",
    )
    monkeypatch.setenv("COOKIECUTTER_CONFIG", str(config))
    return home


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
