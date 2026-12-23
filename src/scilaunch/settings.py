"""
Show and change the default values for new projects in `~/.cookiecutterrc`, the global configuration of `scilaunch`.

    scilaunch config              go through the defaults (Enter keeps a value)
    scilaunch config --list       show the keys and values of the defaults
    scilaunch config --path       print the path of the file (e.g., to edit it: `nano "$(scilaunch config --path)"`)
    scilaunch config KEY VALUE    set one default (e.g., `scilaunch config notebook marimo`)

Only the defaults that `scilaunch` asks for when it creates `~/.cookiecutterrc` can be set
(e.g., the author name and the package manager). Other entries in the file (e.g., `abbreviations`) stay as they are.
Rewriting the file drops its comments, so the original file is saved next to it the first time (see `BACKUP_SUFFIX`).
"""

# %% Import
from __future__ import annotations

import argparse
import sys

import yaml

from scilaunch import project
from scilaunch.add import check_email
from scilaunch.errors import ScilaunchError
from scilaunch.style import BLUE, GREEN, GREY, RED, RESET, YELLOW

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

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
        val = project._to_bool(value)  # noqa: SLF001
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


def load_settings() -> tuple[dict, bytes, list[str]]:
    """
    Read `.cookiecutterrc`, and migrate outdated keys (e.g., `create_conda_env`) in memory.

    An invalid outdated key does not stop `scilaunch config`, since setting `package_manager` replaces it.

    :return: content of the file (with a `default_context` table), its original bytes, and the migrations
    :raises ScilaunchError: If the file does not exist or cannot be read.
    """
    if not project.COOKIECUTTERRC.exists():
        msg = (
            f"'{project.COOKIECUTTERRC}' does not exist yet. Run `scilaunch config` (or create a project with "
            f"`scilaunch`) to set your defaults."
        )
        raise ScilaunchError(msg)
    config, original = project._read_cookiecutterrc()  # noqa: SLF001
    if config.get("default_context") is None:
        config["default_context"] = {}
    try:
        migrated = project.migrate_cookiecutterrc(config["default_context"])
    except ScilaunchError:
        migrated = []
        print(
            f"{YELLOW}The outdated key 'create_conda_env' has an invalid value. Set 'package_manager' instead "
            f"(e.g., `scilaunch config package_manager uv`), which replaces it.{RESET}\n"
        )
    return config, original, migrated


def save_settings(config: dict, original: bytes, changes: list[str]) -> None:
    """
    Write `.cookiecutterrc` (atomically, keeping its line endings), after saving the original file once.

    :param config: Content to write.
    :param original: Original bytes of the file (for the backup and its line endings).
    :param changes: Descriptions of the changes, for the report.
    """
    backup = project._backup_cookiecutterrc(original)  # noqa: SLF001
    newline = "\r\n" if b"\r\n" in original else "\n"
    text = yaml.dump(config, sort_keys=False, indent=4, allow_unicode=True)
    project._write_atomically(project.COOKIECUTTERRC, text, newline)  # noqa: SLF001
    print(f"{GREEN}\nUpdated {project.COOKIECUTTERRC}: {'; '.join(changes)}.{RESET}")
    print(f"{GREY}Your original file: {backup}{RESET}")


def list_settings() -> int:
    """Print the defaults for new projects (and mark invalid values)."""
    config, _, migrated = load_settings()
    template = project._load_template_json()  # noqa: SLF001
    default_context = config["default_context"]
    print(f"{BLUE}Defaults for new projects in {project.COOKIECUTTERRC}:{RESET}\n")
    keys = setting_keys(template)
    width = max(len(key) for key in keys)
    invalid = []
    for key in keys:
        if key not in default_context:
            print(f"    {key:<{width}}  {GREY}(not set: the template's default applies){RESET}")
            continue
        value = default_context[key]
        line = f"    {key:<{width}}  {show_value(value)}"
        try:
            parse_value(key, value, template)
        except ScilaunchError as e:
            invalid.append(key)
            line += f"  {RED}({e}){RESET}"
        print(line)
    for change in migrated:
        print(f"\n{GREY}Note: {change}. This is written to the file with the next change.{RESET}")
    print("\nChange a default with `scilaunch config KEY VALUE`, or go through all of them with `scilaunch config`.")
    return 1 if invalid else 0


def set_setting(key: str, value: str) -> int:
    """Set one default for new projects (`scilaunch config KEY VALUE`)."""
    config, original, migrated = load_settings()
    template = project._load_template_json()  # noqa: SLF001
    keys = setting_keys(template)
    if key not in keys:
        msg = f"Unknown key: {key!r}. scilaunch config can set: {', '.join(keys)}."
        raise ScilaunchError(msg)
    new = parse_value(key, value, template)
    default_context = config["default_context"]
    if key in default_context and default_context[key] == new and type(default_context[key]) is type(new):
        print(f"{GREEN}'{key}' is already set to '{show_value(new)}'.{RESET}")
        return 0
    old = show_value(default_context[key]) if key in default_context else "(not set)"
    default_context[key] = new
    save_settings(config, original, [*migrated, f"{key}: {old} -> {show_value(new)}"])
    return 0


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


def configure() -> int:
    """Go through the defaults for new projects one by one (`scilaunch config`)."""
    if not project.COOKIECUTTERRC.exists():
        project.create_cookiecutterrc()  # asks for all defaults, the same way as the first `scilaunch` run
        return 0
    config, original, migrated = load_settings()
    template = project._load_template_json()  # noqa: SLF001
    default_context = config["default_context"]
    print(f"{BLUE}Defaults for new projects in {project.COOKIECUTTERRC} (press Enter to keep a value):{RESET}\n")
    changes = []
    for key in setting_keys(template):
        new = ask_setting(key, default_context, template)
        if new is None and key not in default_context:
            continue  # stays unset
        if key not in default_context or default_context[key] != new or type(default_context[key]) is not type(new):
            old = show_value(default_context[key]) if key in default_context else "(not set)"
            changes.append(f"{key}: {old} -> {show_value(new)}")
            default_context[key] = new
    if not changes:
        print(f"\n{GREEN}Nothing changed.{RESET}")
        return 0
    save_settings(config, original, [*migrated, *changes])
    return 0


def build_config_parser() -> argparse.ArgumentParser:
    """Build the argument parser for `scilaunch config`."""
    parser = argparse.ArgumentParser(
        prog="scilaunch config",
        description=(
            "Show and change the default values for new projects in ~/.cookiecutterrc "
            "(without arguments: go through them one by one)."
        ),
    )
    parser.add_argument("key", nargs="?", metavar="KEY", help="Default to set (e.g., package_manager)")
    parser.add_argument("value", nargs="?", metavar="VALUE", help="New value (e.g., uv)")
    show = parser.add_mutually_exclusive_group()
    show.add_argument("-l", "--list", action="store_true", help="Show the keys and values of the defaults (read-only)")
    show.add_argument(
        "-p", "--path", action="store_true", help="Print the path of the file, e.g., to edit it in a text editor"
    )
    return parser


def print_path() -> int:
    """Print the path of `.cookiecutterrc` (only the path on stdout, so it can be passed to an editor)."""
    print(project.COOKIECUTTERRC)
    if not project.COOKIECUTTERRC.exists():
        print(f"{YELLOW}The file does not exist yet. Run `scilaunch config` to create it.{RESET}", file=sys.stderr)
    return 0


def config_main(argv: list[str] | None = None) -> int:
    """Run `scilaunch config` from the command line (exits with status 2 on wrong arguments)."""
    parser = build_config_parser()
    args, unknown = parser.parse_known_args(argv)
    if unknown and args.value is not None:
        parser.error(
            f"unrecognized arguments: {' '.join(unknown)}\n"
            'Put a value with spaces in quotes, e.g., `scilaunch config full_name "Max Mustermann"`.'
        )
    if unknown:
        parser.error(
            f"unrecognized arguments: {' '.join(unknown)}\n"
            "To create a project in a folder named 'config', run `scilaunch new config`."
        )
    if args.list or args.path:
        if args.key is not None:
            parser.error(f"--{'list' if args.list else 'path'} takes no KEY or VALUE")
        return list_settings() if args.list else print_path()
    if args.key is not None:
        if args.value is None:
            parser.error("give a VALUE for the KEY (e.g., `scilaunch config notebook marimo`), or use --list")
        return set_setting(args.key, args.value)
    return configure()


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
