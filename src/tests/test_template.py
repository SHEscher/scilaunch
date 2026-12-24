"""
Checks of the local clone of the research-project template (skipped without one, e.g., in CI).

The three variants of the template share their hook code in `shared/hooks_common.py` (template 3.2 and newer).
These tests check that the protection rules live there, and that the variant hooks use them instead of copies.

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
SHARED = "shared/hooks_common.py"  # hook code of all variants

# %% Tests >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o


@pytest.mark.skipif(not (TEMPLATE / SHARED).is_file(), reason="no local template clone with shared hook code")
def test_protection_rules_are_shared_by_all_variants():
    """Test that the git ignore rules that protect data and secrets live once, in the shared hook code."""
    shared = (TEMPLATE / SHARED).read_text(encoding="utf-8")
    match = re.search(r'^LINES_TO_ADD_TO_GITIGNORE = """(.*?)"""', shared, re.MULTILINE | re.DOTALL)
    assert match, f"no LINES_TO_ADD_TO_GITIGNORE in {SHARED}"
    rules = match.group(1).splitlines()
    for rule in ["data/**", "organization/**", "results/**", "code/configs/_*.toml", ".scilaunch.examples"]:
        assert rule in rules, rule
    assert ".scilaunch" not in rules  # the project file is committed (only the list of example files is local)
    for variant in VARIANTS:
        hook = (TEMPLATE / variant / "hooks/post_gen_project.py").read_text(encoding="utf-8")
        assert "LINES_TO_ADD_TO_GITIGNORE" not in hook, f"{variant}: has its own copy of the protection rules"
        assert "hooks_common" in hook, f"{variant}: does not use the shared hook code"
