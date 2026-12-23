"""scripts/release/publish.sh with a stand-in gh: create or take over a release (#240)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "release" / "publish.sh"
FAKE_GH = """#!/usr/bin/env bash
echo "$*" >> "$GH_LOG"
if [ "$1 $2" = "release view" ]; then exit "${GH_VIEW_EXIT:-1}"; fi
exit 0
"""
CHANGELOG = """# Änderungsprotokoll

## [Unveröffentlicht]

## [1.4.3] – 2026-12-23

### Oberfläche

- Neu.

## [1.4.2] – 2026-12-23

- Alt.
"""

# The publish job runs on Ubuntu; on Windows "bash" may be WSL or Git Bash with other paths.
pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None, reason="publish step runs on Linux"
)


def _run(tmp_path: Path, release_exists: bool, msi: bool = True) -> tuple[int, list[str], str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    dist = tmp_path / "dist-msi"
    dist.mkdir()
    if msi:
        (dist / "RouteRide-1.4.3-win-x64.msi").write_bytes(b"msi")
    log = tmp_path / "gh.log"
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "GH_LOG": str(log),
        "GH_VIEW_EXIT": "0" if release_exists else "1",
        "GITHUB_REPOSITORY": "owner/repo",
    }
    result = subprocess.run(  # noqa: S603
        ["bash", str(SCRIPT), "v1.4.3", "1.4.3", "dist-msi"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    calls = log.read_text().splitlines() if log.exists() else []
    return result.returncode, calls, result.stdout + result.stderr


def test_creates_the_release_when_none_exists(tmp_path: Path) -> None:
    code, calls, output = _run(tmp_path, release_exists=False)
    assert code == 0, output
    assert calls[0].startswith("release view v1.4.3")
    assert calls[1] == (
        "release create v1.4.3 dist-msi/RouteRide-1.4.3-win-x64.msi dist-msi/SHA256SUMS.txt "
        "--repo owner/repo --verify-tag --title RouteRide 1.4.3 --notes-file notes.md"
    )
    assert len(calls) == 2
    notes = (tmp_path / "notes.md").read_text(encoding="utf-8")
    assert "- Neu." in notes and "Alt." not in notes
    assert "RouteRide-1.4.3-win-x64.msi" in (tmp_path / "dist-msi" / "SHA256SUMS.txt").read_text()


def test_takes_over_a_release_made_by_hand(tmp_path: Path) -> None:
    code, calls, output = _run(tmp_path, release_exists=True)
    assert code == 0, output
    assert "existiert bereits" in output
    assert calls[1] == (
        "release upload v1.4.3 dist-msi/RouteRide-1.4.3-win-x64.msi dist-msi/SHA256SUMS.txt "
        "--repo owner/repo --clobber"
    )
    assert calls[2] == (
        "release edit v1.4.3 --repo owner/repo --verify-tag --title RouteRide 1.4.3 "
        "--notes-file notes.md --draft=false"
    )
    assert not any(call.startswith("release create") for call in calls)


def test_fails_without_msi_and_touches_no_release(tmp_path: Path) -> None:
    code, calls, output = _run(tmp_path, release_exists=False, msi=False)
    assert code != 0
    assert "Keine MSI" in output
    assert calls == []
