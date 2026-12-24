"""
The defaults for new projects in `~/.cookiecutterrc`, the global configuration of `scilaunch` (and cookiecutter).

`scilaunch` creates the file on its first run (asking for the defaults), checks it before each new project, and
migrates outdated keys. `scilaunch config` shows and changes the defaults (see `settings.py`).
Rewriting the file drops its comments, so the original file is saved next to it the first time (see `BACKUP_SUFFIX`).
"""

# %% Import
from __future__ import annotations

import contextlib
import json
import tempfile
from pathlib import Path

import yaml
from cookiecutter.main import cookiecutter

from scilaunch.common import check_email, to_bool, write_atomically
from scilaunch.configs import path_to
from scilaunch.errors import ScilaunchError
from scilaunch.style import BLUE, GREEN, RED, RESET, YELLOW

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

COOKIECUTTERRC = Path.home() / ".cookiecutterrc"  # destination for the cookiecutterrc file
BACKUP_SUFFIX = ".scilaunch-backup"  # backup of the cookiecutterrc file before scilaunch rewrites it the first time


# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def setting_keys(template: dict) -> list[str]:
    """Return the keys that `scilaunch config` can set (the public variables of the `.cookiecutterrc` template)."""
    return [key for key in template if not key.startswith("_")]


def parse_value(key: str, value: object, template: dict) -> object:
    """
    Convert a value for `key` to the type of the template's default, and check it.

    :param key: Key in `default_context` (see `setting_keys`).
    :param value: Value to check (e.g., typed by the user).
    :param template: Content of the `cookiecutter.json` file of the `.cookiecutterrc` template.
    :return: The checked value (booleans as bool, other values as str).
    :raises ScilaunchError: If the value is not valid for the key.
    """
    if value is None:
        msg = f"'{key}' has no value in the file (it is empty)."
        raise ScilaunchError(msg)
    default = template[key]
    if isinstance(default, bool):
        val = to_bool(value)
        if val is None:
            msg = f"Invalid value for '{key}': {value!r}. Use yes or no (or true or false)."
            raise ScilaunchError(msg)
        return val
    if isinstance(default, list):
        if value not in default:
            msg = f"Invalid value for '{key}': {value!r}. Choose one of: {', '.join(default)}."
            raise ScilaunchError(msg)
        return value
    text = str(value).strip()
    if text and text == str(default):
        msg = f"'{key}' is still the placeholder {text!r}. Enter your own value."
        raise ScilaunchError(msg)
    if key == "email":
        return check_email(text)  # may be empty: then the projects get no email
    if not text:
        msg = f"'{key}' must not be empty."
        raise ScilaunchError(msg)
    return text


def is_valid(key: str, value: object, template: dict) -> bool:
    """Check whether a value is valid for `key` (see `parse_value`)."""
    try:
        parse_value(key, value, template)
    except ScilaunchError:
        return False
    return True


def show_value(value: object) -> str:
    """Return a value as it is written in `.cookiecutterrc` (e.g., `true` for True)."""
    return str(value).lower() if isinstance(value, bool) else str(value)


def template_default(key: str, template: dict) -> str:
    """Return the template's default of a key (the first choice of a choice variable)."""
    default = template[key]
    return show_value(default[0] if isinstance(default, list) else default)


def allowed_values(key: str, template: dict) -> str:
    """Return the allowed values of a key for prompts and listings (empty for free text)."""
    default = template[key]
    if isinstance(default, bool):
        return "yes/no"
    if isinstance(default, list):
        return ", ".join(default)
    return ""


def ask_setting(key: str, default_context: dict, template: dict) -> object:
    """
    Ask for the default of one key. Enter keeps the current value, unless it is invalid.

    :return: the new (checked) value, or the current value if it is kept
    """
    current = default_context.get(key)
    valid = key in default_context and is_valid(key, current, template)
    allowed = allowed_values(key, template)
    shown = (
        show_value(current)
        if key in default_context
        else f"not set, template default: {template_default(key, template)}"
    )
    prompt = f"{key}" + (f" ({allowed})" if allowed else "") + f" [{shown}]: "
    if key in default_context and not valid:
        try:
            parse_value(key, current, template)
        except ScilaunchError as e:
            print(f"{RED}  The current value is invalid. {e}{RESET}")
    while True:
        answer = input(prompt).strip()
        if not answer:
            if valid or key not in default_context:
                return current
            print(f"{RED}  Please enter a valid value.{RESET}")
            continue
        try:
            return parse_value(key, answer, template)
        except ScilaunchError as e:
            print(f"{RED}  {e}{RESET}")


def load_template_json() -> dict:
    """Load the `cookiecutter.json` file of the template for the `.cookiecutterrc` file."""
    with Path(path_to.templates.local.cookiecutterrc, "cookiecutter.json").open(encoding="utf-8") as f:
        return json.load(f)


def read_cookiecutterrc() -> tuple[dict, bytes]:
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
        val = to_bool(default_context[key])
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

    create_conda_env = to_bool(default_context["create_conda_env"])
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


def backup_cookiecutterrc(original: bytes) -> Path:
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
    config, original = read_cookiecutterrc()
    default_context = config.get("default_context") or {}  # without it, cookiecutter uses the template's defaults
    template = load_template_json()

    changes = migrate_cookiecutterrc(default_context)
    changes += check_booleans_in_cookiecutterrc(default_context, template)
    check_choices_in_cookiecutterrc(default_context, template)
    if not changes:
        return

    backup = backup_cookiecutterrc(original)
    newline = "\r\n" if b"\r\n" in original else "\n"
    write_atomically(COOKIECUTTERRC, yaml.dump(config, sort_keys=False, indent=4, allow_unicode=True), newline)
    print(f"{YELLOW}\nUpdated {COOKIECUTTERRC}: {'; '.join(changes)}. Your original file: {backup}{RESET}")


def replace_placeholders(text: str) -> str:
    """
    Ask again for defaults that are still the template's placeholders (e.g., the name `NAME LASTNAME`).

    :param text: Content of the new `.cookiecutterrc` file, as rendered from its template.
    :return: The content with the answers (unchanged if no placeholder is left).
    """
    config = yaml.safe_load(text)
    default_context = config.get("default_context") or {}
    template = load_template_json()
    changed = False
    for key in setting_keys(template):
        if key in default_context and not is_valid(key, default_context[key], template):
            default_context[key] = ask_setting(key, default_context, template)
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
            rendered = Path(tmp_dir, load_template_json()["_cache_dir"], COOKIECUTTERRC.name)
            text = rendered.read_text(encoding="utf-8")
        if not kwargs.get("no_input"):
            text = replace_placeholders(text)
        # The temporary folder can be on another file system, so the content is written instead of moving the file
        write_atomically(COOKIECUTTERRC, text)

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


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
