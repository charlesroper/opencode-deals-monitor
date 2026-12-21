"""Benchmark match report script tests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from factories import make_entry
from opencode_monitor.models import ModelEntry

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "benchmark_report.py"


def _run_report(public_dir: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PUBLIC_DIR": str(public_dir)}
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _entry(
    model_id: str,
    *,
    providers: list[str],
    arena_rating: float | None = None,
    epoch_eci: float | None = None,
    epoch_url: str | None = None,
    badges: list[str] | None = None,
) -> ModelEntry:
    return make_entry(
        key=model_id,
        id=model_id,
        name=model_id,
        providers=providers,
        go_allowance=None,
        go_plus_allowance=None,
        go_estimated_requests_per_5h=None,
        go_plus_estimated_requests_per_5h=None,
        badges=badges or [],
        arena_rating=arena_rating,
        arena_url="https://arena.ai/models/page" if arena_rating is not None else None,
        epoch_eci=epoch_eci,
        epoch_url=epoch_url,
    )


def test_report_covers_arena_and_epoch_eci_with_unmatched_models(tmp_path: Path) -> None:
    public_dir = tmp_path / "public"
    public_dir.mkdir()
    snapshot = {
        "models": {
            "go-scored": _entry(
                "go-scored",
                providers=["opencode-go"],
                arena_rating=1600.4,
                epoch_eci=150.2,
                epoch_url="https://epoch.ai/models/go-scored",
                badges=["New"],
            ),
            "go-missing": _entry(
                "go-missing",
                providers=["opencode-go"],
                epoch_url="https://epoch.ai/models/go-missing",
            ),
            "other": _entry("other", providers=["opencode"]),
        }
    }
    (public_dir / "deals.json").write_text(json.dumps(snapshot), encoding="utf-8")

    result = _run_report(public_dir)

    assert result.returncode == 0, result.stderr
    assert "Arena score matches" in result.stdout
    assert "  all tracked models: 3\n    with Arena score: 1" in result.stdout
    assert "  Go models: 2\n    with Arena score: 1" in result.stdout
    assert "  console Go models: 1\n    with Arena score: 1" in result.stdout
    assert "  unmatched opencode-go provider models: 1\n    go-missing" in result.stdout
    assert "  unmatched Go models: 1\n    go-missing" in result.stdout
    assert "Epoch ECI matches" in result.stdout
    assert "  all tracked models: 3\n    with Epoch ECI: 1" in result.stdout
    assert "  Go models: 2\n    with Epoch ECI: 1" in result.stdout
    assert "  console Go models: 1\n    with Epoch ECI: 1" in result.stdout
    assert "  verified Epoch AI page without Epoch ECI: 1\n    go-missing" in result.stdout
    assert "  unmatched opencode-go provider models: 1\n    go-missing" in result.stdout
    assert "  unmatched Go models: 1\n    go-missing" in result.stdout


def test_report_rejects_snapshot_without_benchmark_fields(tmp_path: Path) -> None:
    public_dir = tmp_path / "public"
    public_dir.mkdir()
    snapshot = {"models": {"legacy": {"id": "legacy", "providers": []}}}
    (public_dir / "deals.json").write_text(json.dumps(snapshot), encoding="utf-8")

    result = _run_report(public_dir)

    assert result.returncode != 0
    assert "benchmark fields" in result.stderr
    assert "opencode-monitor --force" in result.stderr
