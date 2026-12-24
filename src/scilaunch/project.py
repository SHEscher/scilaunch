"""
Create a research project: update the local template clone, then run cookiecutter on the template.

The defaults for new projects in `~/.cookiecutterrc` are handled in `rc.py`.
"""

# %% Import
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from cookiecutter.hooks import run_pre_prompt_hook
from cookiecutter.main import cookiecutter

from scilaunch import rc
from scilaunch.common import ask_yes_no, run_git
from scilaunch.configs import path_to
from scilaunch.errors import ScilaunchError
from scilaunch.style import BLUE, GREEN, RED, RESET, UNDERLINE, YELLOW

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

FETCH_TIMEOUT = 10  # seconds to wait for the remote of the local template
# Variants of the research-project template (`scilaunch --variant`): their folders in the template
VARIANTS = {
    "comprehensive": "research-project-comprehensive",
    "lite": "research-project-lite",
    "no-python": "research-project-no-python",
}


# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def _git_message(result: subprocess.CompletedProcess) -> str:
    """Return the message of a failed git command."""
    return (result.stderr or result.stdout).strip() or f"git exited with code {result.returncode}"


def _fetch_template(template: Path) -> None:
    """
    Fetch the remote of the local template quietly; if that fails, ask whether to continue with the local version.

    :raises ScilaunchError: If the fetch fails and the user does not want to continue.
    """
    try:
        result = run_git(template, "fetch", "--quiet", timeout=FETCH_TIMEOUT)
    except subprocess.TimeoutExpired:
        reason = f"no answer within {FETCH_TIMEOUT} seconds"
    else:
        if result.returncode == 0:
            return
        reason = _git_message(result)
    msg = f"Unable to fetch data from the remote repository of the '{template.name}' template ({reason})."
    print(f"{RED}\n{msg}\nCheck your internet connection!{RESET}")
    if ask_yes_no(f"{YELLOW}Do you want to continue nonetheless [y/n]? {RESET}"):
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
    if run_git(template, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        print(
            f"{YELLOW}\nYour local version of the '{template.name}' template lacks {behind} commit(s) of {upstream}, "
            f"but has uncommitted changes, so scilaunch does not update it. Commit or stash them in {template}, "
            f"and update it with 'git pull --ff-only'.\n{use_local}"
        )
        return

    if not ask_yes_no(
        f"{YELLOW}\nYour local version of the '{template.name}' template is not up-to-date "
        f"({behind} new commit(s) on {upstream}).\nDo you want to update it now [y/n]: {RESET}"
    ):
        print(f"{YELLOW}\n{use_local}")
        return
    result = run_git(template, "merge", "--ff-only", "--quiet", "@{u}")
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

    result = run_git(template, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if result.returncode != 0:
        print(
            f"{YELLOW}\nCannot check for updates of the '{template.name}' template without an upstream branch "
            f"(git: {_git_message(result)}).\n{use_local}"
        )
        return
    upstream = result.stdout.strip()

    _fetch_template(template)  # asks whether to continue if the fetch fails

    result = run_git(template, "rev-list", "--left-right", "--count", "HEAD...@{u}")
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


def run_template(template: Path | str, variant: str | None, out_dir: str | Path, **kwargs) -> None:
    """
    Run cookiecutter on the template (or on one of its variants).

    Without a variant, cookiecutter asks for it (with `no_input`: the first one, the comprehensive variant).
    With a variant of a local template clone, the template's version check (its pre-prompt hook) runs first, as
    cookiecutter would run it, and the variant is created from the checked copy of the template.

    :param template: Local template clone (Path) or URL of the template.
    :param variant: Key of `VARIANTS` (None: ask).
    :param out_dir: Parent folder of the new project.
    :param kwargs: Keyword arguments passed to `cookiecutter` (e.g., `no_input`, `extra_context`).
    :raises ScilaunchError: If an answer is not one of the choices of a template variable.
    """
    try:
        if variant is None:
            cookiecutter(template=str(template), overwrite_if_exists=False, output_dir=str(out_dir), **kwargs)
            return
        if not isinstance(template, Path):  # remote template: cookiecutter clones it first
            cookiecutter(template=template, directory=VARIANTS[variant], output_dir=str(out_dir), **kwargs)
            return
        checked = Path(run_pre_prompt_hook(template))  # a temporary copy, if the template has a pre-prompt hook
        try:
            cookiecutter(template=str(checked), directory=VARIANTS[variant], output_dir=str(out_dir), **kwargs)
        finally:
            if checked != template:
                shutil.rmtree(checked.parent, ignore_errors=True)  # the temporary folder that holds the copy
    except ValueError as e:  # e.g., an answer (KEY=VALUE) that is not one of the choices of a template variable
        raise ScilaunchError(str(e)) from e


def create(
    out_dir: str | Path,
    create_cc_rc: bool = True,
    check_local_template: bool = True,
    verbose: bool = False,
    variant: str | None = None,
    **kwargs,
) -> None:
    """
    Create the research project structure based on the `research-project` template.

    :param out_dir: Path to the output directory.
    :type out_dir: str or pathlib.Path
    :param bool create_cc_rc: Whether to create the `.cookiecutterrc` file (on the first run). With `no_input`, a
        missing file is not created, and the questions of the first run are skipped too.
    :param bool check_local_template: Whether to check if the local template is up to date.
    :param bool verbose: Whether to print verbose output.
    :param variant: Variant of the template (a key of `VARIANTS`; None: ask).
    :param dict kwargs: Keyword arguments passed to `cookiecutter` (e.g., `no_input`, `extra_context`).
    """
    # Create the cookiecutterrc file (if not existing)
    if create_cc_rc and not (kwargs.get("no_input") and not rc.COOKIECUTTERRC.exists()):
        rc.create_cookiecutterrc(verbose=verbose)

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
    run_template(template, variant, out_dir, **kwargs)


# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
