"""Main module for scilaunch."""

# %% Import
import argparse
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

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

# Subcommands (a parent directory with one of these names must be given as, e.g., './clean' or via -o)
SUBCOMMANDS = {"clean": clean_main, "todo": todo_main, "readme": readme_main, "config": config_main, "add": add_main}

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
    return 0 if exit_code is None else exit_code


def main():
    """
    Run the main function of `scilaunch`.

    `scilaunch` should be run via the command line:

        scilaunch

    Optionally, set the output directory with the `-o` or `--out-dir` flag.
    Or just add the output directory without any flags.

        scilaunch PARENT/DIR

    If no target/output directory is set,
    the current working directory is used as the parent directory for the initialized research project.

    To skip the update check of the local template clone (e.g., when offline), run:

        scilaunch --no-template-check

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

    To create a project in a parent directory named like a command (e.g., 'clean'), run `scilaunch ./clean` or
    `scilaunch -o clean`.
    """
    # Subcommands: scilaunch clean, todo, readme, config, add
    if len(sys.argv) > 1 and sys.argv[1] in SUBCOMMANDS:
        return run_command(SUBCOMMANDS[sys.argv[1]], sys.argv[2:])

    # Parse arguments
    parser = argparse.ArgumentParser(
        prog="scilaunch",
        usage=(
            "%(prog)s [-h] [-o OUT_DIR] [--no-template-check] [-v] [-V] [PARENT_DIR]\n"
            "       %(prog)s clean [-h] [-l] [-y] [PROJECT_DIR]\n"
            "       %(prog)s todo [-h] [PROJECT_DIR]\n"
            "       %(prog)s readme [-h] [PROJECT_DIR]\n"
            "       %(prog)s config [-h] [-l | -p] [KEY VALUE]\n"
            "       %(prog)s add author [-h] [PROJECT_DIR]"
        ),
        # Subcommands are dispatched above (`scilaunch PARENT_DIR` must keep working), so list them here for the help
        description=(
            "Create a research project structure, or tidy up an existing one.\n\n"
            "commands:\n"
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
    parser.add_argument(
        "out",
        metavar="PARENT_DIR",
        type=str,
        nargs="?",
        default=Path.cwd(),
        help="Parent directory of the new project (default: current directory)",
    )
    parser.add_argument("-o", "--out-dir", type=str, help="Parent directory of the new project (same as PARENT_DIR)")
    parser.add_argument("--out_dir", dest="out_dir", type=str, help=argparse.SUPPRESS)  # former spelling
    parser.add_argument(
        "--no-template-check",
        action="store_true",
        help="Skip the update check of the local template clone (~/.cookiecutters/research-project)",
    )
    parser.add_argument("-v", "--verbose", action=argparse.BooleanOptionalAction, default=False, help="verbose output")
    parser.add_argument(
        "-V",
        "--version",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Display scilaunch version information",
    )

    FLAGS = parser.parse_args()

    if FLAGS.version:
        try:
            print("scilaunch", version("scilaunch"))
        except PackageNotFoundError:
            print("scilaunch (not installed)")
        return 0

    if FLAGS.out_dir:
        FLAGS.out = FLAGS.out_dir

    # cookiecutter logs a full traceback if a template hook fails; the hooks explain the reason themselves
    logging.getLogger("cookiecutter.hooks").setLevel(logging.CRITICAL)

    # Create a directory structure for a research project
    return run_command(
        create,
        out_dir=FLAGS.out,
        check_local_template=not FLAGS.no_template_check,
        verbose=FLAGS.verbose,
    )


# %% __main__  >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

if __name__ == "__main__":
    # Run main
    sys.exit(main())

# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
