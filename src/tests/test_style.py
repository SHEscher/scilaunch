"""Tests for the colours of the terminal output (`scilaunch.style`)."""

# %% Import
import io
import sys

import pytest
from scilaunch import style

# %% Tests >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


class _Terminal(io.StringIO):
    """Fake standard output of a terminal."""

    def isatty(self) -> bool:
        """Pretend to be a terminal."""
        return True


@pytest.mark.parametrize(
    ("terminal", "no_color", "expected"),
    [(True, None, True), (True, "1", False), (False, None, False), (True, "", True)],
)
def test_use_colour(monkeypatch, terminal, no_color, expected):
    """Test that colours are used only on a terminal, and not if NO_COLOR is set (to a non-empty value)."""
    monkeypatch.setattr(sys, "stdout", _Terminal() if terminal else io.StringIO())
    if no_color is None:
        monkeypatch.delenv("NO_COLOR", raising=False)
    else:
        monkeypatch.setenv("NO_COLOR", no_color)
    assert style.use_colour() is expected


def test_no_colours_in_tests():
    """Test that the output under pytest (not a terminal) has no colour codes."""
    assert (style.BLUE, style.RESET) == ("", "")
