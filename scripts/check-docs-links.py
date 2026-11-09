#!/usr/bin/env python3
"""Fail when a relative Markdown link in the entry documents points nowhere.

The documentation set is a graph, and the four entry documents (README, user
guide, development guide, wiki home) are what a newcomer actually lands on. A
renamed or deleted target turns those into dead ends that no test noticed, so
this script walks their links instead of trusting the index.

Scope is deliberately small: an explicit seed list of entry documents plus the
sibling docs they link to are checked for *existence* (not anchors). Everything
under ``docs/optimization/`` is evidence history and is only checked when a
seeded document links into it.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SEEDS = (
    "README.md",
    "WIKI.md",
    "AGENTS.md",
    "SECURITY.md",
    "docs/README.md",
    "docs/USER-GUIDE.md",
    "docs/DEVELOPMENT.md",
    "docs/user-guide/primer-design.md",
    "docs/user-guide/genome-promoter.md",
    "docs/api/openapi.md",
    "docs/operations/ci-cd.md",
    "docs/operations/development.md",
)

# Inline links and images: [text](target) / ![alt](target)
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
# Bare paths written as inline code, e.g. `docs/USER-GUIDE.md`
CODE_PATH_RE = re.compile(r"`((?:docs|scripts|frontend|primer3|tests)/[A-Za-z0-9_./-]+\.(?:md|py|js|jsx|yml|yaml|sh|json))`")

SKIP_PREFIXES = ("http://", "https://", "mailto:", "#", "/")

# A path mentioned together with a removal verb is history, not a live reference.
REMOVED_RE = re.compile(r"已删除|已移除|删除|移除|removed|deleted|gone")


def relative_targets(text: str) -> set[str]:
    targets: set[str] = set()
    for match in LINK_RE.finditer(text):
        target = match.group(1)
        if target.startswith(SKIP_PREFIXES):
            continue
        targets.add(target.split("#", 1)[0])
    return {target for target in targets if target}


def code_paths(text: str) -> set[str]:
    return {
        match.group(1)
        for match in CODE_PATH_RE.finditer(text)
        if not match.group(1).startswith(SKIP_PREFIXES)
    }


def main() -> int:
    problems: list[str] = []
    for seed in SEEDS:
        path = ROOT / seed
        if not path.exists():
            problems.append(f"seed document is missing: {seed}")
            continue
        text = path.read_text(encoding="utf-8")
        for target in sorted(relative_targets(text)):
            resolved = (path.parent / target).resolve()
            if not resolved.exists():
                problems.append(f"{seed}: link target does not exist: {target}")
        for target in sorted(code_paths(text)):
            if not (ROOT / target).exists():
                # Prose also names files that were deliberately deleted ("the old
                # `frontend/package-lock.json` is gone"), so past-tense mentions are
                # not evidence of a broken reference.
                line = next((ln for ln in text.splitlines() if f"`{target}`" in ln), "")
                if REMOVED_RE.search(line):
                    continue
                problems.append(f"{seed}: referenced path does not exist: {target}")

    if problems:
        print("Documentation link check failed:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    print(f"Documentation links OK ({len(SEEDS)} entry documents).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
