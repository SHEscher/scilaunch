"""
Top-level package for `scilaunch`.

`scilaunch` should be run via the command line:

    scilaunch PARENT/DIR


Alternatively, use Python's `-m` flag:

    python -m scilaunch.main PARENT/DIR

Follow the instructions in the terminal to set up the research project.
"""

__author__ = """Simon M. Hofmann"""
__version__ = "0.4.0"

# Raised whenever the research-project template starts to rely on a new scilaunch feature (scilaunch <= 0.3.1 count
# as 1). The template's pre-prompt hook stops with an update hint if this is lower than the value it requires.
TEMPLATE_API = 2
