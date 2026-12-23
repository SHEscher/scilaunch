"""Main module for scilaunch."""

# %% Import
import argparse
import difflib
import logging
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from cookiecutter.exceptions import CookiecutterException, FailedHookException

from scilaunch.add import add_main
from scilaunch.clean import clean_main
from scilaunch.errors import ScilaunchError
from scilaunch.project import create
from scilaunch.readme import readme_main
from scilaunch.settings import config_main
from scilaunch.style import RED, RESET
from scilaunch.todo import todo_main

# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def _print_error(msg: str) -> None:
    """Print an error message in red to stderr."""
    print(f"{RED}\n{msg}{RESET}\n", file=sys.stderr)


def run_command(command, *args, **kwargs) -> int:
    """
    Run a `scilaunch` command, and report known errors without a traceback.

    :param command: Function to run (e.g., `create` or `clean_main`).
    :param args: Positional arguments passed to the command.
    :param kwargs: Keyword arguments passed to the command.
    :return: Exit code (0: success, 1: error, 130: stopped by the user with Ctrl+C).
    """
    try:
        exit_code = command(*args, **kwargs)
    except FailedHookException:
        # The template hook has printed the reason already (e.g., a missing package manager). A failing pre-prompt
        # hook stops before the project folder exists, and cookiecutter removes the folder if a later hook fails.
        _print_error("scilaunch stopped (see above). No new project folder was left behind.")
        return 1
    except (CookiecutterException, ScilaunchError) as e:
        _print_error(f"scilaunch stopped: {e}")
        return 1
    except KeyboardInterrupt:
        _print_error("scilaunch was stopped.")
        return 130
    except EOFError:  # a prompt got no input (e.g., stdin was closed)
        _print_error("scilaunch stopped: no input for a prompt.")
        return 1
    except OSError as e:  # e.g., no permission to write to the parent folder
        _print_error(f"scilaunch stopped: {e}")
        return 1
    return 0 if exit_code is None else exit_code


def build_create_parser(new: bool = False) -> argparse.ArgumentParser:
    """
    Build the argument parser for creating a project: plain `scilaunch` (in the current folder) or `scilaunch new`.

    :param new: Whether to build the parser of `scilaunch new` (with a PARENT_DIR) instead of plain `scilaunch`.
    """
    if new:
        parser = argparse.ArgumentParser(
            prog="scilaunch new", description="Create a research project structure in a parent folder."
        )
        parser.add_argument(
            "out",
            metavar="PARENT_DIR",
            type=str,
            nargs="?",
            default=str(Path.cwd()),
            help="Parent folder of the new project (created if missing; default: current folder)",
        )
    else:
        parser = argparse.ArgumentParser(
            prog="scilaunch",
            usage=(
                "%(prog)s [-h] [--no-template-check] [-v] [-V]\n"
                "       %(prog)s new [-h] [--no-template-check] [-v] [PARENT_DIR]\n"
                "       %(prog)s clean [-h] [-l] [-y] [PROJECT_DIR]\n"
                "       %(prog)s todo [-h] [PROJECT_DIR]\n"
                "       %(prog)s readme [-h] [PROJECT_DIR]\n"
                "       %(prog)s config [-h] [-l | -p] [KEY VALUE]\n"
                "       %(prog)s add author [-h] [PROJECT_DIR]"
            ),
            # The commands are dispatched in main(), so they are listed here for the help
            description=(
                "Create a research project structure in the current folder, or run one of the commands.\n\n"
                "commands:\n"
                "  new         Create a research project structure in a parent folder\n"
                "              (see: scilaunch new --help)\n"
                "  clean       Review and delete the example files of a project in stages\n"
                "              (see: scilaunch clean --help)\n"
                "  todo        List the open TODOs that the template left in a project\n"
                "              (see: scilaunch todo --help)\n"
                "  readme      List the README sections of a project that still need text\n"
                "              (see: scilaunch readme --help)\n"
                "  config      Show or change your defaults for new projects in ~/.cookiecutterrc\n"
                "              (see: scilaunch config --help)\n"
                "  add author  Add an author to a project (CITATION.cff, pyproject.toml, README.md)\n"
                "              (see: scilaunch add author --help)"
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        # Kept for scripts: same as `scilaunch new OUT_DIR`
        parser.add_argument("-o", "--out-dir", dest="out", default=str(Path.cwd()), help=argparse.SUPPRESS)
        parser.add_argument("--out_dir", dest="out", help=argparse.SUPPRESS)  # former spelling
    parser.add_argument(
        "--no-template-check",
        action="store_true",
        help="Skip the update check of the local template clone (~/.cookiecutters/research-project)",
    )
    parser.add_argument("-v", "--verbose", action=argparse.BooleanOptionalAction, default=False, help="verbose output")
    if not new:
        parser.add_argument(
            "-V",
            "--version",
            action=argparse.BooleanOptionalAction,
            default=False,
            help="Display scilaunch version information",
        )
    return parser


def run_create(flags: argparse.Namespace) -> int:
    """Create a project with the parsed options of `scilaunch` or `scilaunch new`."""
    # cookiecutter logs a full traceback if a template hook fails; the hooks explain the reason themselves
    logging.getLogger("cookiecutter.hooks").setLevel(logging.CRITICAL)
    return run_command(
        create,
        out_dir=flags.out,
        check_local_template=not flags.no_template_check,
        verbose=flags.verbose,
    )


def new_main(argv: list[str] | None = None) -> int:
    """Run `scilaunch new [PARENT_DIR]` from the command line."""
    return run_create(build_create_parser(new=True).parse_args(argv))


# The commands after `scilaunch` (plain `scilaunch` creates a project in the current folder)
COMMANDS = {
    "new": new_main,
    "clean": clean_main,
    "todo": todo_main,
    "readme": readme_main,
    "config": config_main,
    "add": add_main,
}


def unknown_command_message(word: str) -> str:
    """Return the error message for a word after `scilaunch` that is no command (e.g., a typo or a folder)."""
    if word in COMMANDS:
        return f"Put the command first, e.g., `scilaunch {word} ...`."
    msg = f"Unknown command: '{word}'."
    close = difflib.get_close_matches(word, COMMANDS, n=1)
    if close and not Path(word).exists():
        msg += f" Did you mean `scilaunch {close[0]}`?"
    return msg + f"\nTo create a project in the folder '{word}', run `scilaunch new {word}` (see `scilaunch -h`)."


def main(argv: list[str] | None = None) -> int:
    """
    Run the main function of `scilaunch`.

    `scilaunch` should be run via the command line. To create a research project in the current folder, run:

        scilaunch

    To create it in another parent folder, run:

        scilaunch new PARENT/DIR

    To skip the update check of the local template clone (e.g., when offline), add `--no-template-check`.

    To review and delete the example files of a project in stages, run (see `scilaunch clean --help`):

        scilaunch clean [PROJECT_DIR]

    To list the open TODOs that the template left in a project (marked with `TODO(scilaunch)`), run:

        scilaunch todo [PROJECT_DIR]

    To list the README sections that still need text (marked with `scilaunch:placeholder`), run:

        scilaunch readme [PROJECT_DIR]

    To show or change your default values for new projects (e.g., after a typo), stored in `~/.cookiecutterrc`, run:

        scilaunch config [--list | --path] [KEY VALUE]

    To add an author to a project (CITATION.cff, pyproject.toml, README.md), run:

        scilaunch add author [PROJECT_DIR]

    Any other word after `scilaunch` (e.g., a typo of a command) stops with an error.

    :param argv: Command line arguments (default: `sys.argv[1:]`).
    :return: Exit code (see `run_command`; 2 for usage errors).
    """
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in COMMANDS:
        return run_command(COMMANDS[argv[0]], argv[1:])

    parser = build_create_parser()
    if argv and argv[0] == "help":
        parser.print_help()
        return 0
    flags, unknown = parser.parse_known_args(argv)
    words = [arg for arg in unknown if not arg.startswith("-")]
    if words:
        _print_error(unknown_command_message(words[0]))
        return 2
    if unknown:
        parser.error(f"unrecognized arguments: {' '.join(unknown)}")

    if flags.version:
        try:
            print("scilaunch", version("scilaunch"))
        except PackageNotFoundError:
            print("scilaunch (not installed)")
        return 0

    # Create a directory structure for a research project
    return run_create(flags)


# %% __main__  >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

if __name__ == "__main__":
    # Run main
    sys.exit(main())

# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
