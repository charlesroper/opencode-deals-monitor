"""Repository-path checks for AGENTS.md navigation pointers."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_PREFIXES = (
    "src/",
    "tests/",
    "scripts/",
    "docs/",
    "data/",
    ".agents/",
    ".github/",
    ".githooks/",
)
ROOT_DOCS = {"AGENTS.md", "CHANGELOG.md", "CODING_STANDARDS.md", "GLOSSARY.md", "README.md"}


def _navigation_repo_paths() -> list[str]:
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    section = text.split("## Navigation pointers", 1)[1].split("\n## ", 1)[0]
    paths: list[str] = []
    for token in re.findall(r"`([^`\n]+)`", section):
        if "*" in token or "?" in token or " " in token:
            continue
        if token.startswith(REPO_PREFIXES) or token in ROOT_DOCS:
            paths.append(token)
    return paths


def test_agents_navigation_repo_paths_exist() -> None:
    paths = _navigation_repo_paths()
    assert paths, "expected repository paths in AGENTS.md navigation pointers"
    missing = [path for path in paths if not (ROOT / path).exists()]
    assert missing == [], f"AGENTS.md navigation points to missing paths: {missing}"
