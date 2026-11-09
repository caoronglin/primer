"""pnpm version must have exactly one source of truth (frontend/package.json)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _package_manager_pin() -> str:
    pkg = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    pm = pkg.get("packageManager", "")
    match = re.fullmatch(r"pnpm@(\d+\.\d+\.\d+)", pm)
    assert match, f"packageManager must be an exact pnpm@X.Y.Z pin, got {pm!r}"
    return match.group(1)


def test_pnpm_version_script_matches_package_manager():
    out = subprocess.run(
        ["bash", "scripts/pnpm-version.sh"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert out.stdout.strip() == _package_manager_pin()


def test_installers_do_not_hardcode_a_pnpm_version():
    """Every npm install -g pnpm must derive the version from the helper."""
    pin = _package_manager_pin()
    files = [
        ".cnb.yml",
        ".github/workflows/quality-baseline.yml",
        ".github/workflows/build-desktop.yml",
        "scripts/cloud-dev-setup.sh",
        "scripts/build-portable.sh",
        "scripts/build-portable-macos.sh",
    ]
    for rel in files:
        text = (ROOT / rel).read_text(encoding="utf-8")
        # A literal pnpm@X.Y.Z in an install command is a second source of truth.
        assert not re.search(r"npm\s+install\s+-g\s+pnpm@\d", text), (
            f"{rel} pins pnpm directly; use $(bash scripts/pnpm-version.sh)"
        )
        # The pin may appear in prose comments, but never as install argument.
        for line in text.splitlines():
            if "npm install -g pnpm" in line:
                assert "pnpm-version.sh" in line or "PRIMER_PNPM_VERSION" in line, (
                    f"{rel}: installer does not derive the version: {line.strip()}"
                )
    assert pin  # keep the pin referenced so a broken pin fails loudly above


def test_pnpm_version_script_is_pure_shell_no_node_needed(tmp_path):
    """The helper must work before node exists (cloud-dev bootstrap loop)."""
    import json
    import os
    import shutil

    scripts = tmp_path / "scripts"
    frontend = tmp_path / "frontend"
    scripts.mkdir()
    frontend.mkdir()
    shutil.copy(ROOT / "scripts" / "pnpm-version.sh", scripts / "pnpm-version.sh")
    (frontend / "package.json").write_text(
        json.dumps({"packageManager": "pnpm@12.14.0"}), encoding="utf-8"
    )

    # Strip node/npm from PATH: only coreutils remain. A node-dependent helper
    # would exit 127 here, yielding an empty pin and a pnpm@latest install.
    env = {**os.environ, "PATH": "/usr/bin:/bin"}
    out = subprocess.run(
        ["bash", "scripts/pnpm-version.sh"],
        cwd=tmp_path, capture_output=True, text=True, check=True, env=env,
    )
    assert out.stdout.strip() == "12.14.0"


def test_pnpm_version_script_rejects_non_exact_pin(tmp_path):
    """A range / prerelease / missing pin must fail, never fall through."""
    import json
    import os
    import shutil

    scripts = tmp_path / "scripts"
    frontend = tmp_path / "frontend"
    scripts.mkdir()
    frontend.mkdir()
    shutil.copy(ROOT / "scripts" / "pnpm-version.sh", scripts / "pnpm-version.sh")
    pkg = frontend / "package.json"
    env = {**os.environ, "PATH": "/usr/bin:/bin"}

    for bad in [
        "pnpm@^12.14.0", "pnpm@12.14", "pnpm@12.14.0-beta.1",
        "pnpm@latest", "npm@10.0.0", "",
    ]:
        pkg.write_text(json.dumps({"packageManager": bad}), encoding="utf-8")
        out = subprocess.run(
            ["bash", "scripts/pnpm-version.sh"],
            cwd=tmp_path, capture_output=True, text=True, env=env,
        )
        assert out.returncode != 0, f"{bad!r} should be rejected, got {out.stdout!r}"
        assert out.stdout.strip() == "", f"{bad!r} emitted a version: {out.stdout!r}"
