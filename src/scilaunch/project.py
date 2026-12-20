"""Create a project module for `scilaunch`."""

# %% Import
from __future__ import annotations

import json
from pathlib import Path

import yaml
from cookiecutter.main import cookiecutter
from git import Repo
from git.exc import GitCommandError

from scilaunch.configs import path_to

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

COOKIECUTTERRC = Path.home() / ".cookiecutterrc"  # destination for the cookiecutterrc file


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


def check_booleans_in_cookiecutterrc() -> None:
    """Check the validity of the `.cookiecutterrc` file."""
    # Read .cookiecutterrc file (YAML)
    with COOKIECUTTERRC.open() as f:
        cookiecutterrc = yaml.safe_load(f)

    # Read the cookiecutter.json file (JSON)
    with Path(path_to.templates.local.cookiecutterrc, "cookiecutter.json").open() as f:
        cookiecutter_json = json.load(f)

    # Check whether the cookiecutterrc file has the correct boolean types
    updated = False
    for key, default_val in cookiecutter_json.items():
        if isinstance(default_val, bool):
            crc_val = cookiecutterrc["default_context"].get(key)
            if isinstance(crc_val, bool):
                continue

            # Overwrite "n" -> False and "y" -> True
            if isinstance(crc_val, str):
                crc_val = _check_str_to_bool(crc_val)
            if isinstance(crc_val, int):
                crc_val = _check_int_to_bool(crc_val)
            if not isinstance(crc_val, bool):
                msg = (
                    f"Invalid type for '{key}': {crc_val} of type {type(crc_val)}."
                    f"\nPlease check '{COOKIECUTTERRC}' and fill with valid boolean value."
                )
                raise TypeError(msg)

            # Set updated boolean default value
            cookiecutterrc["default_context"][key] = default_val if crc_val is None else crc_val
            updated = True

    # Write the updated .cookiecutterrc file (YAML)
    if updated:
        print(f"\033[33m\nUpdating {COOKIECUTTERRC} boolean default values ...\033[0m")
        with COOKIECUTTERRC.open("w") as f:
            yaml.dump(cookiecutterrc, f, sort_keys=False, indent=4)


def check_choices_in_cookiecutterrc() -> None:
    """Check that the `.cookiecutterrc` file sets valid values for choice variables (e.g., `package_manager`)."""
    with COOKIECUTTERRC.open() as f:
        cookiecutterrc = yaml.safe_load(f)

    with Path(path_to.templates.local.cookiecutterrc, "cookiecutter.json").open() as f:
        cookiecutter_json = json.load(f)

    for key, choices in cookiecutter_json.items():
        if not isinstance(choices, list):
            continue
        crc_val = cookiecutterrc["default_context"].get(key)
        if crc_val is not None and crc_val not in choices:
            msg = (
                f"Invalid value for '{key}': {crc_val}."
                f"\nPlease check '{COOKIECUTTERRC}' and choose one of: {', '.join(choices)}."
            )
            raise ValueError(msg)


def migrate_cookiecutterrc() -> None:
    """
    Migrate outdated keys in the `.cookiecutterrc` file.

    Since `scilaunch` 0.4.0, `package_manager` replaces `create_conda_env`:
    `create_conda_env: true` becomes `package_manager: conda`. For `false`, the key is only removed,
    since it rather meant "no conda" than "no environment", so the template's default package manager applies.
    """
    with COOKIECUTTERRC.open() as f:
        cookiecutterrc = yaml.safe_load(f)

    default_context = cookiecutterrc.get("default_context", {})
    if "create_conda_env" not in default_context:
        return

    create_conda_env = default_context.pop("create_conda_env")
    if isinstance(create_conda_env, str):
        create_conda_env = _check_str_to_bool(create_conda_env)
    elif isinstance(create_conda_env, (int, float)) and not isinstance(create_conda_env, bool):
        create_conda_env = _check_int_to_bool(create_conda_env)
    if create_conda_env:
        default_context.setdefault("package_manager", "conda")
        replacement = f"'package_manager: {default_context['package_manager']}'"
    else:
        replacement = "the template's default package manager"

    print(
        f"\033[33m\nUpdating {COOKIECUTTERRC}: 'create_conda_env' is replaced by {replacement}.\n"
        f"To set your own default, add 'package_manager: <pixi|uv|conda|pip|none>' under 'default_context' "
        f"in this file.\033[0m"
    )
    with COOKIECUTTERRC.open("w") as f:
        yaml.dump(cookiecutterrc, f, sort_keys=False, indent=4)


def create_cookiecutterrc(verbose: bool = False, **kwargs) -> None:
    """
    Create the `.cookiecutterrc` file.

    The `.cookiecutterrc` file is stored in the home directory "`~`"
    and contains default values for the `research-project` template.

    Fore more information on the `.cookiecutterrc` file, check out the `cookiecutter`
    [documentation](https://cookiecutter.readthedocs.io/en/stable/index.html).

    :param bool verbose: Whether to print verbose output.
    :param dict kwargs: Keyword arguments passed to `cookiecutter`.
    """
    # Check whether the .cookiecutterrc file exists in the home directory
    if not COOKIECUTTERRC.exists():
        # Create cookiecutterrc file
        # Create cache dir
        cache_dir = Path.home() / ".cache/scilaunch"
        cache_dir.mkdir(parents=True, exist_ok=True)

        print(
            f"\033[34m\nSetting default values in {COOKIECUTTERRC} for your new projects. "
            f"This should be done only once ...\n\n"
            f"Note, except for the name and email, recommended defaults are in (*) "
            f"and can be confirmed with just pressing Enter\n\033[0m"
        )
        cookiecutter(template=path_to.templates.local.cookiecutterrc, output_dir=str(cache_dir), **kwargs)

        # Move file to the home directory
        # Read cache dir from JSON
        with Path(path_to.templates.local.cookiecutterrc, "cookiecutter.json").open() as f:
            cache_dir = cache_dir / json.load(f).get("_cache_dir")
        (cache_dir / COOKIECUTTERRC.name).rename(COOKIECUTTERRC)

        # Remove cache dir
        cache_dir.rmdir()

        # Report
        print(f"\033[32m\nCreated {COOKIECUTTERRC}\n\033[0m")

        # Print content
        with COOKIECUTTERRC.open() as f:
            print(f.read())

        print(
            f"\033[33m\nIf you want to revise your defaults settings at a later stage, "
            f"just edit the file: {COOKIECUTTERRC}.\n\033[0m"
        )

    else:
        migrate_cookiecutterrc()
        check_booleans_in_cookiecutterrc()
        check_choices_in_cookiecutterrc()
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
