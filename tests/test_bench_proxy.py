"""scripts/bench_proxy.py runs end to end with tiny numbers."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("cryptography")

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bench_proxy.py"


def test_bench_proxy_json():
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--calls", "20", "--concurrency", "2", "--json"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 0, out.stderr
    result = json.loads(out.stdout)
    for mode in ("direct", "proxy"):
        assert result[mode]["calls"] == 20
        assert result[mode]["calls_per_s"] > 0
    assert "added_p50_ms" in result["proxy"]
