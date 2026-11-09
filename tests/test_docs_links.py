"""The four entry documents must not rot.

A dead relative link in README / USER-GUIDE / DEVELOPMENT / WIKI is invisible to
every other test: the app still runs, the docs just stop being navigable. This
pins the check (``scripts/check-docs-links.py``) into the default test run, and
proves the checker can actually fail by running it against a sandbox with one
deliberately dead link.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ENTRY_DOCUMENTS = (
    "README.md",
    "WIKI.md",
    "docs/USER-GUIDE.md",
    "docs/DEVELOPMENT.md",
)


def test_entry_documents_exist_and_are_indexed():
    index = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    for name in ENTRY_DOCUMENTS:
        assert (ROOT / name).exists(), name
        assert Path(name).name in index, f"{name} is not registered in docs/README.md"


def test_docs_link_check_script_passes():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check-docs-links.py")],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=ROOT,
    )
    assert result.returncode == 0, result.stderr


def test_docs_link_check_script_actually_fails_on_a_dead_link(tmp_path):
    """A link checker that cannot fail is decoration, so prove it fails.

    Run the real script against a copy of the entry documents with one entry
    rewritten to link to a non-existent file. The sandbox is a full copy so the
    *presence* of the other targets does not decide the outcome: this test only
    cares that the injected dead link is reported instead of being tolerated.
    """
    sandbox = tmp_path / "repo"
    for name in ("README.md", "WIKI.md", "docs", "scripts"):
        source = ROOT / name
        target = sandbox / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target, ignore=shutil.ignore_patterns("optimization"))
        else:
            shutil.copy2(source, target)

    readme = sandbox / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8") + "\n[dead](docs/DOES-NOT-EXIST.md)\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [sys.executable, str(sandbox / "scripts" / "check-docs-links.py")],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=sandbox,
    )
    assert result.returncode == 1
    # The dead link this test injected is reported; and a checker that never
    # fails would have returned 0 above.
    assert any("DOES-NOT-EXIST" in line for line in result.stderr.splitlines())


def test_api_summary_covers_every_registered_v1_route():
    """``docs/api/openapi.md`` is the page a client author reads first.

    It is a curated summary, but "curated" must not mean "missing endpoints":
    a route added to ``primer3/web/api/v1/`` and left out of the table is an
    endpoint nobody can find. Compare against the source routers (not the
    mutable aggregate app router, which other tests replace during lifecycle
    tests) with path parameters normalised, so ``{id}`` and ``{genome_id}``
    compare equal.
    """

    def canon(path: str) -> str:
        return re.sub(r"\{[a-z_]+\}", "{x}", path)

    routes = {
        (match.group(1).upper(), canon("/api/v1" + match.group(2)))
        for module in (ROOT / "primer3" / "web" / "api" / "v1").glob("*.py")
        for match in re.finditer(
            r'@router\.(get|post|put|patch|delete)\("([^"]+)"', module.read_text(encoding="utf-8")
        )
    }
    assert routes, "no v1 routes discovered; the discovery pattern is stale"

    documented = {
        (match.group(1), canon(match.group(2)))
        for match in re.finditer(
            r"\| (GET|POST|PATCH|DELETE|PUT) \| `([^`]+)` \|",
            (ROOT / "docs" / "api" / "openapi.md").read_text(encoding="utf-8"),
        )
    }
    missing = sorted(routes - documented)
    assert missing == [], f"v1 routes missing from docs/api/openapi.md: {missing}"
