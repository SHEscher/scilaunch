"""Main module for scilaunch."""

# %% Import
import argparse
import logging
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from cookiecutter.exceptions import CookiecutterException, FailedHookException

from scilaunch.clean import clean_main, is_valid_clean_invocation
from scilaunch.project import create

# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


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

    To review and delete the example files of a project in stages, run (see `scilaunch clean --help`):

        scilaunch clean [PROJECT_DIR]
    """
    # Subcommand: scilaunch clean (a parent directory named 'clean' can be given as './clean' or via -o,
    # or any args not recognized by `clean` fall through to normal project creation with 'clean' as PARENT_DIR)
    if sys.argv[1:2] == ["clean"] and is_valid_clean_invocation(sys.argv[2:]):
        return clean_main(sys.argv[2:])

    # Parse arguments
    parser = argparse.ArgumentParser(description="Create a research project structure.")
    parser.add_argument("out", type=str, nargs="?", help="Target parent / output directory", default=Path.cwd())
    parser.add_argument("-o", "--out_dir", type=str, help="Target parent / output directory")
    parser.add_argument("-v", "--verbose", action=argparse.BooleanOptionalAction, default=False, help="verbose output")
    parser.add_argument(
        "-V",
        "--version",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Display scilaunch version information",
    )

    # Extract arguments with flags
    FLAGS, _ = parser.parse_known_args()
    # We use this to allow for both positional and flag arguments (since we just have this one argument)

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
    try:
        create(out_dir=FLAGS.out, verbose=FLAGS.verbose)
    except FailedHookException:
        # The template hook has printed the reason already (e.g., a missing package manager)
        print("\033[31m\nscilaunch stopped (see above). The incomplete project folder was removed.\033[0m\n")
        return 1
    except CookiecutterException as e:
        print(f"\033[31m\nscilaunch stopped: {e}\033[0m\n")
        return 1

    return 0


# %% __main__  >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

if __name__ == "__main__":
    # Run main
    sys.exit(main())

# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
