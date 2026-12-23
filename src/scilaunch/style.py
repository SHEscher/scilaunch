"""
Colours for the terminal output of `scilaunch`.

The output is coloured only on a terminal, and not if the environment variable NO_COLOR is set
(see https://no-color.org). So a pipe or a log file gets plain text.
"""

# %% Import
import os
import sys

# %% Functions >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


def use_colour() -> bool:
    """Return whether the output gets colours: only on a terminal, and not if NO_COLOR is set (to any value)."""
    if os.environ.get("NO_COLOR"):
        return False
    isatty = getattr(sys.stdout, "isatty", None)
    return bool(isatty and isatty())


# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

_CODES = {
    "BLUE": "\033[34m",
    "GREEN": "\033[32m",
    "YELLOW": "\033[33m",
    "RED": "\033[31m",
    "GREY": "\033[90m",
    "UNDERLINE": "\033[4m",
    "RESET": "\033[0m",
}
_ON = use_colour()
BLUE, GREEN, YELLOW, RED, GREY, UNDERLINE, RESET = (code if _ON else "" for code in _CODES.values())

# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
