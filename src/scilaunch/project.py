"""Create a project module for `scilaunch`."""

# %% Import
from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml
from cookiecutter.main import cookiecutter

from scilaunch.configs import path_to
from scilaunch.errors import ScilaunchError
from scilaunch.style import BLUE, GREEN, RED, RESET, UNDERLINE, YELLOW

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

COOKIECUTTERRC = Path.home() / ".cookiecutterrc"  # destination for the cookiecutterrc file
BACKUP_SUFFIX = ".scilaunch-backup"  # backup of the cookiecutterrc file before scilaunch rewrites it the first time
FETCH_TIMEOUT = 10  # seconds to wait for the remote of the local template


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
                f"Set it to true or false under 'default_context' (e.g., with `scilaunch config {key} true`), "
                f"or remove the line to use the template's default."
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
                f"Choose one of: {', '.join(choices)} (e.g., with `scilaunch config {key} {choices[0]}`), "
                f"or remove the line to use the template's default."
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


def _write_atomically(path: Path, text: str, newline: str = "\n") -> None:
    """
    Write a text file atomically (as UTF-8): first to a temporary file in the same folder, which then replaces it.

    If the path is a symlink (e.g., into a dotfiles repository), its target is replaced, so the link stays.

    :param path: File to write.
    :param text: Text to write (with LF line breaks).
    :param newline: Line ending in the file (LF or CRLF), the same on all platforms (no translation on Windows).
    """
    target = path.resolve()
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=newline) as f:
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
    It keeps the line endings of the original file (e.g., for a file in a dotfiles repository shared across systems).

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
    newline = "\r\n" if b"\r\n" in original else "\n"
    _write_atomically(COOKIECUTTERRC, yaml.dump(config, sort_keys=False, indent=4, allow_unicode=True), newline)
    print(f"{YELLOW}\nUpdated {COOKIECUTTERRC}: {'; '.join(changes)}. Your original file: {backup}{RESET}")


def _replace_placeholders(text: str) -> str:
    """
    Ask again for defaults that are still the template's placeholders (e.g., the name `NAME LASTNAME`).

    :param text: Content of the new `.cookiecutterrc` file, as rendered from its template.
    :return: The content with the answers (unchanged if no placeholder is left).
    """
    from scilaunch import settings  # noqa: PLC0415 (settings imports this module)

    config = yaml.safe_load(text)
    default_context = config.get("default_context") or {}
    template = _load_template_json()
    changed = False
    for key in settings.setting_keys(template):
        if key in default_context and not settings.is_valid(key, default_context[key], template):
            default_context[key] = settings.ask_setting(key, default_context, template)
            changed = True
    return yaml.dump(config, sort_keys=False, indent=4, allow_unicode=True) if changed else text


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
            f"{BLUE}\nSetting default values in {COOKIECUTTERRC} for your new projects. "
            f"This should be done only once ...\n\n"
            f"Note, except for the name and email, recommended defaults are in (*) "
            f"and can be confirmed with just pressing Enter\n{RESET}"
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            cookiecutter(template=path_to.templates.local.cookiecutterrc, output_dir=tmp_dir, **kwargs)
            rendered = Path(tmp_dir, _load_template_json()["_cache_dir"], COOKIECUTTERRC.name)
            text = rendered.read_text(encoding="utf-8")
        if not kwargs.get("no_input"):
            text = _replace_placeholders(text)
        # The temporary folder can be on another file system, so the content is written instead of moving the file
        _write_atomically(COOKIECUTTERRC, text)

        # Report
        print(f"{GREEN}\nCreated {COOKIECUTTERRC}\n{RESET}")
        print(text)
        print(
            f"{YELLOW}\nTo change your defaults later, run `scilaunch config` "
            f"(or edit the file: {COOKIECUTTERRC}).\n{RESET}"
        )

    else:
        update_cookiecutterrc()
        if verbose:
            print(f"\nUsing existing {COOKIECUTTERRC} to fill defaults.\n")


def _git(repo: Path, *args: str, timeout: float | None = None) -> subprocess.CompletedProcess:
    """Run a git command in the given repository and capture its output (git must be installed)."""
    return subprocess.run(  # noqa: S603
        ["git", "-C", str(repo), *args],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},  # fail instead of waiting for credentials
    )


def _git_message(result: subprocess.CompletedProcess) -> str:
    """Return the message of a failed git command."""
    return (result.stderr or result.stdout).strip() or f"git exited with code {result.returncode}"


def _fetch_template(template: Path) -> None:
    """
    Fetch the remote of the local template quietly; if that fails, ask whether to continue with the local version.

    :raises ScilaunchError: If the fetch fails and the user does not want to continue.
    """
    try:
        result = _git(template, "fetch", "--quiet", timeout=FETCH_TIMEOUT)
    except subprocess.TimeoutExpired:
        reason = f"no answer within {FETCH_TIMEOUT} seconds"
    else:
        if result.returncode == 0:
            return
        reason = _git_message(result)
    msg = f"Unable to fetch data from the remote repository of the '{template.name}' template ({reason})."
    print(f"{RED}\n{msg}\nCheck your internet connection!{RESET}")
    if _check_str_to_bool(input(f"{YELLOW}Do you want to continue nonetheless [y/n]? {RESET}")):
        print(f"{YELLOW}\nUsing local version of the '{template.name}' template.\n{RESET}")
        return
    raise ScilaunchError(msg)


def _offer_update(template: Path, upstream: str, ahead: int, behind: int) -> None:
    """
    Offer to fast-forward the local template clone, which is behind its upstream branch.

    No update is offered if the clone has local commits or uncommitted changes. If the update fails, git's message is
    shown. In these cases, the local version is used as it is.
    """
    use_local = f"Using local version of the '{template.name}' template.\n{RESET}"
    if ahead:
        print(
            f"{YELLOW}\nYour local version of the '{template.name}' template has {ahead} local commit(s) and lacks "
            f"{behind} commit(s) of {upstream}, so scilaunch does not update it. Merge or rebase it yourself in "
            f"{template}.\n{use_local}"
        )
        return
    # Untracked files do not block the update: git refuses to fast-forward if it would overwrite them
    if _git(template, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        print(
            f"{YELLOW}\nYour local version of the '{template.name}' template lacks {behind} commit(s) of {upstream}, "
            f"but has uncommitted changes, so scilaunch does not update it. Commit or stash them in {template}, "
            f"and update it with 'git pull --ff-only'.\n{use_local}"
        )
        return

    if not _check_str_to_bool(
        input(
            f"{YELLOW}\nYour local version of the '{template.name}' template is not up-to-date "
            f"({behind} new commit(s) on {upstream}).\nDo you want to update it now [y/n]: {RESET}"
        )
    ):
        print(f"{YELLOW}\n{use_local}")
        return
    result = _git(template, "merge", "--ff-only", "--quiet", "@{u}")
    if result.returncode != 0:
        print(f"{YELLOW}\nUpdating the '{template.name}' template failed:\n{_git_message(result)}\n{use_local}")
        return
    print(f"{GREEN}\nUpdated local version of the '{template.name}' template.\n{RESET}")


def update_local_template(template: Path, verbose: bool = False) -> None:
    """
    Check whether the local git clone of the template is behind its upstream branch, and offer to update it.

    The update is a fast-forward only, offered if the clone has neither local commits nor uncommitted changes.
    A clone with local commits that is not behind counts as up to date. In all other cases (e.g., without git,
    without upstream branch, or if the update fails), the local version is used as it is.

    :param template: Path to the local git clone of the template.
    :param bool verbose: Whether to print verbose output.
    :raises ScilaunchError: If the fetch fails and the user does not want to continue with the local version.
    """
    use_local = f"Using local version of the '{template.name}' template.\n{RESET}"
    if shutil.which("git") is None:
        print(f"{YELLOW}\ngit is not installed, so scilaunch cannot check for updates of the template. {use_local}")
        return
    if verbose:
        print(f"Checking whether '{template.name}' template is up-to-date ...")

    result = _git(template, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if result.returncode != 0:
        print(
            f"{YELLOW}\nCannot check for updates of the '{template.name}' template without an upstream branch "
            f"(git: {_git_message(result)}).\n{use_local}"
        )
        return
    upstream = result.stdout.strip()

    _fetch_template(template)  # asks whether to continue if the fetch fails

    result = _git(template, "rev-list", "--left-right", "--count", "HEAD...@{u}")
    try:
        ahead, behind = (int(n) for n in result.stdout.split())
    except ValueError:
        print(
            f"{YELLOW}\nCannot compare the '{template.name}' template with {upstream} "
            f"(git: {_git_message(result)}).\n{use_local}"
        )
        return

    if behind:
        _offer_update(template, upstream, ahead, behind)
    elif verbose:
        local_commits = f" (with {ahead} local commit(s) that are not on {upstream})" if ahead else ""
        print(f"Your local version of the '{template.name}' template is up-to-date{local_commits}.\n")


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
    print(f"{BLUE}\nStart creating a new research project structure in {out_dir} ...\n{RESET}")
    template = Path(path_to.templates.local.research_project).expanduser()
    if not template.exists():
        template = path_to.templates.remote.research_project
    elif check_local_template:
        update_local_template(template, verbose=verbose)
    else:
        print(f"{YELLOW}\nUsing local version of the '{template.name}' template.\n{RESET}")

    # Run cookiecutter on the template
    print(f"{UNDERLINE}{BLUE}\nProvide information about your research project:\n{RESET}")
    # The template's post-generation hook ends with the next steps (starting with a `cd` into the project folder).
    # It runs inside the new project folder, so it gets the caller's folder for the `cd` hint (the environment
    # variable PWD is stale if scilaunch was started from another program with a different working directory).
    kwargs["extra_context"] = {"_caller_dir": str(Path.cwd()), **(kwargs.get("extra_context") or {})}
    cookiecutter(template=str(template), overwrite_if_exists=False, output_dir=str(out_dir), **kwargs)


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
