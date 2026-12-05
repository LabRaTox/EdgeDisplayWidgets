"""The assistant skill in skills/edge-dash-widget stays true to the code.

Its template has to pass its own checks, and the files it points at have to
exist, so the instructions do not drift from the repository.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "edge-dash-widget"
TEMPLATE = SKILL / "template"

_spec = importlib.util.spec_from_file_location("skill_checks", SKILL / "checks" / "test_plugin.py")
assert _spec and _spec.loader
checks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checks)


@pytest.fixture
def folder() -> Path:
    return TEMPLATE


test_manifest = checks.test_manifest
test_view_imports_edgedash_and_subscribes_to_its_modules = \
    checks.test_view_imports_edgedash_and_subscribes_to_its_modules
test_texts_complete_and_in_own_space = checks.test_texts_complete_and_in_own_space
test_installs_loads_and_answers = checks.test_installs_loads_and_answers


def test_frontmatter_names_the_folder():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    head = text.split("---")[1]
    assert re.search(r"^name: edge-dash-widget$", head, re.M)
    description = re.search(r"^description: (.+)$", head, re.M)
    assert description and len(description.group(1)) <= 1024


def test_paths_in_the_skill_exist():
    """Every repository path in backticks. plugin-sources/ is local only and left out."""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8") + (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    roots = ("backend/", "shell/", "frontend/", "docs/", "widgets/", "skills/", "tests/", "examples/")
    for path in re.findall(r"`([a-z_./-]+)`", text):
        if not path.startswith(roots) or "<" in path or "my-widget" in path:
            continue
        assert (ROOT / path.rstrip("/")).exists(), path


def test_skill_is_reachable_for_claude_code():
    link = ROOT / ".claude" / "skills" / "edge-dash-widget"
    assert link.is_symlink() and (link / "SKILL.md").is_file()
