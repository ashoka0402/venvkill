"""Tests for venvkill."""

import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timedelta

import pytest

# Ensure package is importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from venvkill.utils import get_dir_size, format_size, days_since
from venvkill.scorer import compute_score
from venvkill.analyzer import is_broken, get_package_count
from venvkill.cleaner import preview_deletion


# ---------------------------------------------------------------------------
# Utils tests
# ---------------------------------------------------------------------------

def test_format_size_bytes():
    assert format_size(500) == "500.0 B"

def test_format_size_kb():
    assert "KB" in format_size(2048)

def test_format_size_mb():
    assert "MB" in format_size(2 * 1024 * 1024)

def test_format_size_gb():
    assert "GB" in format_size(2 * 1024 ** 3)

def test_get_dir_size_empty(tmp_path):
    assert get_dir_size(tmp_path) == 0

def test_get_dir_size_with_files(tmp_path):
    (tmp_path / "file.txt").write_bytes(b"x" * 1000)
    assert get_dir_size(tmp_path) == 1000

def test_days_since_now():
    assert days_since(datetime.now()) == 0

def test_days_since_past():
    past = datetime.now() - timedelta(days=10)
    assert days_since(past) == 10


# ---------------------------------------------------------------------------
# Scorer tests
# ---------------------------------------------------------------------------

def make_env(size_gb=0.0, days_unused=0, broken=False):
    return {
        "size_gb": size_gb,
        "days_unused": days_unused,
        "broken": broken,
    }

def test_score_zero():
    env = make_env()
    assert compute_score(env) == 0.0

def test_score_size():
    env = make_env(size_gb=1.0)
    assert compute_score(env) == 3.0  # 1 * 3

def test_score_days():
    env = make_env(days_unused=30)
    assert compute_score(env) == 1.0  # 30/30

def test_score_broken():
    env = make_env(broken=True)
    assert compute_score(env) == 5.0

def test_score_combined():
    env = make_env(size_gb=2.0, days_unused=60, broken=True)
    expected = (2.0 * 3) + (60 / 30) + 5
    assert compute_score(env) == round(expected, 2)

def test_score_higher_for_large_broken():
    small = make_env(size_gb=0.1)
    large_broken = make_env(size_gb=5.0, broken=True)
    assert compute_score(large_broken) > compute_score(small)


# ---------------------------------------------------------------------------
# Analyzer tests
# ---------------------------------------------------------------------------

def _make_fake_venv(tmp_path: Path, broken=False) -> Path:
    """Create a minimal fake venv structure."""
    venv = tmp_path / "testvenv"
    venv.mkdir()
    (venv / "pyvenv.cfg").write_text("version = 3.10.0\n")
    if not broken:
        if sys.platform == "win32":
            scripts = venv / "Scripts"
            scripts.mkdir()
            (scripts / "python.exe").write_bytes(b"fake")
        else:
            bin_dir = venv / "bin"
            bin_dir.mkdir()
            (bin_dir / "python").write_bytes(b"fake")
    # Add a fake site-packages with one dist-info
    lib = venv / "lib" / "python3.10" / "site-packages"
    lib.mkdir(parents=True)
    (lib / "somepackage-1.0.dist-info").mkdir()
    return venv

def test_is_broken_when_missing_exe(tmp_path):
    venv = _make_fake_venv(tmp_path, broken=True)
    assert is_broken(venv) is True

def test_is_not_broken_with_exe(tmp_path):
    venv = _make_fake_venv(tmp_path, broken=False)
    # Our fake exe is a real file (not a symlink), so not broken
    assert is_broken(venv) is False

def test_get_package_count(tmp_path):
    venv = _make_fake_venv(tmp_path)
    count = get_package_count(venv)
    assert count == 1


# ---------------------------------------------------------------------------
# Cleaner tests
# ---------------------------------------------------------------------------

def test_preview_deletion():
    envs = [{"size": 1024}, {"size": 2048}]
    total, size_str = preview_deletion(envs)
    assert total == 3072
    assert "KB" in size_str or "B" in size_str


# ---------------------------------------------------------------------------
# Scanner tests
# ---------------------------------------------------------------------------

def test_scan_finds_venv(tmp_path):
    from venvkill.scanner import scan

    # Create a fake venv
    venv = tmp_path / "myvenv"
    venv.mkdir()
    (venv / "pyvenv.cfg").write_text("version = 3.11.0\n")
    if sys.platform == "win32":
        (venv / "Scripts").mkdir()
        (venv / "Scripts" / "python.exe").write_bytes(b"x")
    else:
        (venv / "bin").mkdir()
        (venv / "bin" / "python").write_bytes(b"x")

    results = scan(
        [tmp_path],
        deep=True,
        include_conda=False,
        include_poetry=False,
    )
    paths = [r["path"] for r in results]
    assert venv in paths


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
