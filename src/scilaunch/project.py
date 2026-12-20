"""Create a project module for `scilaunch`."""

# %% Import
from __future__ import annotations

import contextlib
import json
import os
import shutil
import tempfile
from pathlib import Path

import yaml
from cookiecutter.main import cookiecutter
from git import Repo
from git.exc import GitCommandError

from scilaunch.configs import path_to
from scilaunch.errors import ScilaunchError

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

COOKIECUTTERRC = Path.home() / ".cookiecutterrc"  # destination for the cookiecutterrc file
BACKUP_SUFFIX = ".scilaunch-backup"  # backup of the cookiecutterrc file before scilaunch rewrites it the first time


# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def _check_str_to_bool(val: str) -> bool | None:
    """
    Check whether the given string can be converted to a boolean.

    :param str val: String to be checked.
    :return: True if the string can be converted to a boolean, False otherwise.
    :rtype: bool
    """
    if val.lower() in {"n", "no", "false", "f", "0", "off"}:
        return False
    if val.lower() in {"y", "yes", "true", "t", "1", "on"}:
        return True
    return None


def _check_int_to_bool(val: float) -> bool | None:
    """
    Check whether the given integer can be converted to a boolean.

    :param int val: Integer to be checked.
    :return: True if the integer can be converted to a boolean, False otherwise.
    :rtype: bool
    """
    if val == 0:
        return False
    if val == 1:
        return True
    return None


def _to_bool(val: object) -> bool | None:
    """Convert a boolean written as string (e.g., "y", "no") or number (0, 1) to bool (None if not possible)."""
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return _check_str_to_bool(val)
    if isinstance(val, (int, float)):
        return _check_int_to_bool(val)
    return None


def _load_template_json() -> dict:
    """Load the `cookiecutter.json` file of the template for the `.cookiecutterrc` file."""
    with Path(path_to.templates.local.cookiecutterrc, "cookiecutter.json").open(encoding="utf-8") as f:
        return json.load(f)


def _read_cookiecutterrc() -> tuple[dict, bytes]:
    """
    Read the `.cookiecutterrc` file.

    :return: content of the file (an empty file gives an empty dict), and the original bytes of the file
    :raises ScilaunchError: if the file cannot be read, or it is no valid YAML mapping
    """
    fix = f"Fix or delete '{COOKIECUTTERRC}' (scilaunch then asks for your defaults again)."
    try:
        original = COOKIECUTTERRC.read_bytes()
        text = original.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        msg = f"'{COOKIECUTTERRC}' is not UTF-8 text ({e}).\nSave it with UTF-8 encoding."
        raise ScilaunchError(msg) from e
    except OSError as e:
        msg = f"Cannot read '{COOKIECUTTERRC}': {e}"
        raise ScilaunchError(msg) from e
    try:
        config = yaml.safe_load(text)
    except yaml.YAMLError as e:
        msg = f"'{COOKIECUTTERRC}' is not valid YAML:\n{e}\n{fix}"
        raise ScilaunchError(msg) from e
    if config is None:
        return {}, original
    if not isinstance(config, dict):
        msg = f"'{COOKIECUTTERRC}' must contain keys with values (such as 'default_context:'), not {config!r}.\n{fix}"
        raise ScilaunchError(msg)
    default_context = config.get("default_context")
    if default_context is not None and not isinstance(default_context, dict):
        msg = (
            f"'default_context' in '{COOKIECUTTERRC}' must contain keys with values (such as 'init_git: true'), "
            f"not {default_context!r}.\n{fix}"
        )
        raise ScilaunchError(msg)
    return config, original


def check_booleans_in_cookiecutterrc(default_context: dict, template: dict) -> list[str]:
    """
    Check the boolean values in the `default_context` of the `.cookiecutterrc` file.

    Booleans written as strings or numbers (e.g., "y", "no", 0) are replaced by `true` or `false`.
    Keys that are not set are fine: cookiecutter falls back to the template's defaults for them.

    :param dict default_context: `default_context` of the `.cookiecutterrc` file (updated in place).
    :param dict template: Content of the `cookiecutter.json` file of the `.cookiecutterrc` template.
    :return: Descriptions of the changes (empty if nothing changed).
    :raises ScilaunchError: If a value is no recognizable boolean.
    """
    changes = []
    for key, default_val in template.items():
        if not isinstance(default_val, bool) or key not in default_context:
            continue
        val = _to_bool(default_context[key])
        if val is None:
            msg = (
                f"Invalid value for '{key}' in '{COOKIECUTTERRC}': {default_context[key]!r}.\n"
                f"Set it to true or false under 'default_context', or remove the line to use the template's default."
            )
            raise ScilaunchError(msg)
        if not isinstance(default_context[key], bool):
            changes.append(f"'{key}: {default_context[key]}' -> '{key}: {str(val).lower()}'")
            default_context[key] = val
    return changes


def check_choices_in_cookiecutterrc(default_context: dict, template: dict) -> None:
    """
    Check that the `default_context` of the `.cookiecutterrc` file sets valid values for choice variables.

    Choice variables are, e.g., `package_manager` and `notebook`. Keys that are not set are fine.

    :param dict default_context: `default_context` of the `.cookiecutterrc` file.
    :param dict template: Content of the `cookiecutter.json` file of the `.cookiecutterrc` template.
    :raises ScilaunchError: If a value is not one of the choices.
    """
    for key, choices in template.items():
        if isinstance(choices, list) and key in default_context and default_context[key] not in choices:
            msg = (
                f"Invalid value for '{key}' in '{COOKIECUTTERRC}': {default_context[key]!r}.\n"
                f"Choose one of: {', '.join(choices)} (or remove the line to use the template's default)."
            )
            raise ScilaunchError(msg)


def migrate_cookiecutterrc(default_context: dict) -> list[str]:
    """
    Migrate outdated keys in the `default_context` of the `.cookiecutterrc` file.

    Since `scilaunch` 0.4.0, `package_manager` replaces `create_conda_env`:
    `create_conda_env: true` becomes `package_manager: conda`, and `false` becomes `package_manager: none`,
    since older versions of `scilaunch` set up no environment at all then.
    The migration only runs if `package_manager` is not set yet. The legacy key stays in the file,
    since older templates (and older versions of `scilaunch`) still read it, while cookiecutter ignores it otherwise.

    :param dict default_context: `default_context` of the `.cookiecutterrc` file (updated in place).
    :return: Descriptions of the changes (empty if nothing changed).
    :raises ScilaunchError: If `create_conda_env` needs to be migrated, but is no recognizable boolean.
    """
    if "create_conda_env" not in default_context or default_context.get("package_manager") is not None:
        return []

    create_conda_env = _to_bool(default_context["create_conda_env"])
    if create_conda_env is None:
        msg = (
            f"Invalid value for 'create_conda_env' in '{COOKIECUTTERRC}': {default_context['create_conda_env']!r}.\n"
            f"Add 'package_manager: <pixi|uv|conda|pip|none>' under 'default_context' (it replaces "
            f"'create_conda_env'), or set 'create_conda_env' to true or false."
        )
        raise ScilaunchError(msg)

    default_context["package_manager"] = "conda" if create_conda_env else "none"
    change = (
        f"'create_conda_env: {str(create_conda_env).lower()}' is now "
        f"'package_manager: {default_context['package_manager']}' (pixi, uv, conda, pip, or none)"
    )
    return [change]


def _write_atomically(path: Path, text: str) -> None:
    """
    Write a text file atomically (as UTF-8): first to a temporary file in the same folder, which then replaces it.

    If the path is a symlink (e.g., into a dotfiles repository), its target is replaced, so the link stays.
    """
    target = path.resolve()
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if target.exists():
            shutil.copymode(target, tmp)  # mkstemp creates files readable for the owner only
        Path(tmp).replace(target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _backup_cookiecutterrc(original: bytes) -> Path:
    """Save the original `.cookiecutterrc` file next to it, unless a backup exists (it is never overwritten)."""
    backup = COOKIECUTTERRC.with_name(COOKIECUTTERRC.name + BACKUP_SUFFIX)
    with contextlib.suppress(FileExistsError), backup.open("xb") as f:
        f.write(original)
    return backup


def update_cookiecutterrc() -> None:
    """
    Migrate and validate the existing `.cookiecutterrc` file in one pass.

    The file is only written if something changed: atomically, and after saving the original file
    next to it (once, see `BACKUP_SUFFIX`), since rewriting drops comments in the file.

    :raises ScilaunchError: If the file cannot be read or contains invalid values.
    """
    config, original = _read_cookiecutterrc()
    default_context = config.get("default_context") or {}  # without it, cookiecutter uses the template's defaults
    template = _load_template_json()

    changes = migrate_cookiecutterrc(default_context)
    changes += check_booleans_in_cookiecutterrc(default_context, template)
    check_choices_in_cookiecutterrc(default_context, template)
    if not changes:
        return

    backup = _backup_cookiecutterrc(original)
    _write_atomically(COOKIECUTTERRC, yaml.dump(config, sort_keys=False, indent=4, allow_unicode=True))
    print(f"\033[33m\nUpdated {COOKIECUTTERRC}: {'; '.join(changes)}. Your original file: {backup}\033[0m")


def create_cookiecutterrc(verbose: bool = False, **kwargs) -> None:
    """
    Create the `.cookiecutterrc` file, or migrate and validate the existing one.

    The `.cookiecutterrc` file is stored in the home directory "`~`"
    and contains default values for the `research-project` template.

    Fore more information on the `.cookiecutterrc` file, check out the `cookiecutter`
    [documentation](https://cookiecutter.readthedocs.io/en/stable/index.html).

    :param bool verbose: Whether to print verbose output.
    :param dict kwargs: Keyword arguments passed to `cookiecutter`.
    :raises ScilaunchError: If the existing file cannot be read or contains invalid values.
    """
    # Check whether the .cookiecutterrc file exists in the home directory
    if not COOKIECUTTERRC.exists():
        print(
            f"\033[34m\nSetting default values in {COOKIECUTTERRC} for your new projects. "
            f"This should be done only once ...\n\n"
            f"Note, except for the name and email, recommended defaults are in (*) "
            f"and can be confirmed with just pressing Enter\n\033[0m"
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            cookiecutter(template=path_to.templates.local.cookiecutterrc, output_dir=tmp_dir, **kwargs)
            rendered = Path(tmp_dir, _load_template_json()["_cache_dir"], COOKIECUTTERRC.name)
            text = rendered.read_text(encoding="utf-8")
        # The temporary folder can be on another file system, so the content is written instead of moving the file
        _write_atomically(COOKIECUTTERRC, text)

        # Report
        print(f"\033[32m\nCreated {COOKIECUTTERRC}\n\033[0m")
        print(text)
        print(
            f"\033[33m\nIf you want to revise your defaults settings at a later stage, "
            f"just edit the file: {COOKIECUTTERRC}.\n\033[0m"
        )

    else:
        update_cookiecutterrc()
        if verbose:
            print(f"\nUsing existing {COOKIECUTTERRC} to fill defaults.\n")


def is_git_repo_up_to_date(path) -> bool | None:
    """
    Check whether the local git repository at the given path is up to date.

    :param path: Path to the local git repository.
    :type path: str or pathlib.Path
    :return: True if the local git repository is up to date, False otherwise.
    :rtype: bool
    """
    repo = Repo(path)
    upstream = repo.remotes.origin
    try:
        upstream.fetch(kill_after_timeout=10)  # run git fetch to update the remote-tracking branches
    except GitCommandError as e:
        additional_err_msg = (
            "\033[31mUnable to fetch data from remote repository! Check your internet connection!\033[0m"
        )
        if _check_str_to_bool(
            input(additional_err_msg + "\033[33m\nDo you want to continue nonetheless [y/n]? \033[0m")
        ):
            return None
        raise GitCommandError(str(e) + additional_err_msg) from e
    return repo.head.commit == upstream.refs.main.commit


def create(
    out_dir: str | Path,
    create_cc_rc: bool = True,
    check_local_template: bool = True,
    verbose: bool = False,
    **kwargs,
) -> None:
    """
    Create the research project structure based on the `research-project` template.

    :param out_dir: Path to the output directory.
    :type out_dir: str or pathlib.Path
    :param bool create_cc_rc: Whether to create the `.cookiecutterrc` file.
    :param bool check_local_template: Whether to check if the local template is up to date.
    :param bool verbose: Whether to print verbose output.
    :param dict kwargs: Keyword arguments passed to `cookiecutter`.
    """
    # Create the cookiecutterrc file (if not existing)
    if create_cc_rc:
        create_cookiecutterrc(verbose=verbose)

    # Create the project
    print(f"\033[34m\nStart creating a new research project structure in {out_dir} ...\n\033[0m")
    template = Path(path_to.templates.local.research_project).expanduser()
    if not template.exists():
        template = path_to.templates.remote.research_project
    elif check_local_template:
        # Check whether the template is up to date
        if verbose:
            print(f"Checking whether '{template.name}' template is up-to-date ...")
        utd = is_git_repo_up_to_date(path=template)  # run git fetch
        if utd is None:
            print(f"\033[33m\nUsing local version of the '{template.name}' template.\n\033[0m")
        elif not utd:
            if _check_str_to_bool(
                input(
                    f"\033[33m\nYour local version of the '{template.name}' template is not up-to-date.\n"
                    f"Do you want to update it now [y/n]: \033[0m"
                )
            ):
                # Run git pull
                _ = Repo(template).remotes.origin.pull()
                print(f"\033[32m\nUpdated local version of the '{template.name}' template.\n\033[0m")
            else:
                print(f"\033[33m\nUsing local version of the '{template.name}' template.\n\033[0m")
        elif verbose:
            print(f"Your local version of the '{template.name}' template seems to be up-to-date.\n")
    else:
        print(f"\033[33m\nUsing local version of the '{template.name}' template.\n\033[0m")

    # Run cookiecutter on the template
    print("\033[4m\033[34m\nProvide information about your research project:\n\033[0m")
    # The template's post-generation hook ends with the next steps (starting with a `cd` into the project folder)
    cookiecutter(template=str(template), overwrite_if_exists=False, output_dir=str(out_dir), **kwargs)


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
