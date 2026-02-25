"""Metadata analyzer for Python virtual environments."""

import os
import sys
import configparser
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any

from .utils import get_dir_size, get_last_modified, days_since, format_size


def read_pyvenv_cfg(path: Path) -> Dict[str, str]:
    """Parse pyvenv.cfg for metadata."""
    cfg_path = path / "pyvenv.cfg"
    data = {}
    if not cfg_path.exists():
        return data
    try:
        text = cfg_path.read_text(errors="ignore")
        for line in text.splitlines():
            if "=" in line:
                key, _, val = line.partition("=")
                data[key.strip().lower()] = val.strip()
    except OSError:
        pass
    return data


def get_python_version(path: Path, env_type: str) -> str:
    """Extract Python version from environment."""
    # Try pyvenv.cfg
    cfg = read_pyvenv_cfg(path)
    if "version" in cfg:
        return cfg["version"]
    if "python-version" in cfg:
        return cfg["python-version"]

    # Try running python binary
    python_exe = _find_python_exe(path)
    if python_exe:
        try:
            import subprocess
            result = subprocess.run(
                [str(python_exe), "--version"],
                capture_output=True, text=True, timeout=5
            )
            out = (result.stdout + result.stderr).strip()
            if out.startswith("Python "):
                return out.split()[1]
        except Exception:
            pass

    return "unknown"


def _find_python_exe(path: Path) -> Optional[Path]:
    """Find Python executable in environment."""
    candidates = [
        path / "bin" / "python",
        path / "bin" / "python3",
        path / "Scripts" / "python.exe",
        path / "Scripts" / "python3.exe",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def is_broken(path: Path) -> bool:
    """Check if a virtual environment is broken (missing interpreter)."""
    python_exe = _find_python_exe(path)
    if python_exe is None:
        return True

    # Check if it's a valid executable (not a dead symlink)
    if python_exe.is_symlink():
        target = python_exe.resolve()
        if not target.exists():
            return True

    return False


def get_package_count(path: Path) -> int:
    """Count installed packages via site-packages."""
    site_packages = _find_site_packages(path)
    if not site_packages:
        return 0
    count = 0
    try:
        for entry in os.scandir(site_packages):
            if entry.name.endswith(".dist-info") or entry.name.endswith(".egg-info"):
                count += 1
    except OSError:
        pass
    return count


def get_site_packages_size(path: Path) -> int:
    """Get site-packages directory size."""
    sp = _find_site_packages(path)
    if not sp:
        return 0
    return get_dir_size(sp)


def _find_site_packages(path: Path) -> Optional[Path]:
    """Find site-packages directory."""
    # Common locations
    candidates = [
        path / "lib",
        path / "Lib",
    ]
    for lib in candidates:
        if not lib.exists():
            continue
        # Traverse one level for python version dir
        try:
            for entry in os.scandir(lib):
                sp = Path(entry.path) / "site-packages"
                if sp.is_dir():
                    return sp
        except OSError:
            pass
        sp = lib / "site-packages"
        if sp.is_dir():
            return sp
    return None


def analyze(env: dict) -> dict:
    """
    Analyze a detected environment dict {path, type}.
    Returns enriched dict with all metadata.
    """
    path: Path = env["path"]
    env_type: str = env["type"]

    size = get_dir_size(path)
    last_modified = get_last_modified(path)
    last_accessed_ts = None
    try:
        last_accessed_ts = datetime.fromtimestamp(path.stat().st_atime)
    except OSError:
        last_accessed_ts = last_modified

    days_unused = days_since(last_modified)
    broken = is_broken(path)
    python_version = get_python_version(path, env_type)
    package_count = get_package_count(path)
    site_packages_size = get_site_packages_size(path)

    return {
        "path": path,
        "type": env_type,
        "size": size,
        "size_str": format_size(size),
        "size_gb": size / (1024 ** 3),
        "python_version": python_version,
        "package_count": package_count,
        "site_packages_size": site_packages_size,
        "site_packages_size_str": format_size(site_packages_size),
        "last_modified": last_modified,
        "last_accessed": last_accessed_ts,
        "days_unused": days_unused,
        "broken": broken,
        "inactive": days_unused > 90,
    }
