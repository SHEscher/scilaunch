"""
Checks of the local clone of the research-project template (skipped without one, e.g., in CI).

The three variants of the template carry their own hooks. These tests check that the parts they must share
stay identical.

Run with:
    pytest src/tests/test_template.py
"""

# %% Import
import re
from pathlib import Path

import pytest
from scilaunch.configs import path_to

# %% Set global vars & paths >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

TEMPLATE = Path(path_to.templates.local.research_project).expanduser()
VARIANTS = ["research-project-comprehensive", "research-project-lite", "research-project-no-python"]

# %% Tests >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


@pytest.mark.skipif(not TEMPLATE.is_dir(), reason="no local clone of the research-project template")
def test_protection_rules_are_the_same_in_all_variants():
    """Test that the git ignore rules that protect data and secrets are the same in the hooks of all variants."""
    blocks = {}
    for variant in VARIANTS:
        hook = (TEMPLATE / variant / "hooks/post_gen_project.py").read_text(encoding="utf-8")
        match = re.search(r'^LINES_TO_ADD_TO_GITIGNORE = """(.*?)"""', hook, re.MULTILINE | re.DOTALL)
        assert match, f"{variant}: no LINES_TO_ADD_TO_GITIGNORE in its post-generation hook"
        blocks[variant] = match.group(1)
    assert len(set(blocks.values())) == 1, "the protection rules differ between the variants"
