"""Cache detection and cleanup for pip, __pycache__, conda, etc."""

import os
import sys
import subprocess
import shutil
from pathlib import Path
from typing import List, Dict

from .utils import get_dir_size, format_size, permanently_delete


def find_pip_cache() -> Dict:
    """Find pip cache directory and its size."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "cache", "dir"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            cache_dir = Path(result.stdout.strip())
            if cache_dir.exists():
                size = get_dir_size(cache_dir)
                return {
                    "name": "pip cache",
                    "path": cache_dir,
                    "size": size,
                    "size_str": format_size(size),
                }
    except Exception:
        pass

    # Fallback: common pip cache locations
    candidates = []
    if sys.platform == "win32":
        appdata = os.environ.get("LOCALAPPDATA", "")
        candidates.append(Path(appdata) / "pip" / "cache")
    elif sys.platform == "darwin":
        candidates.append(Path.home() / "Library" / "Caches" / "pip")
    else:
        candidates.append(Path.home() / ".cache" / "pip")

    for candidate in candidates:
        if candidate.exists():
            size = get_dir_size(candidate)
            return {
                "name": "pip cache",
                "path": candidate,
                "size": size,
                "size_str": format_size(size),
            }

    return {}


def find_pycache_dirs(root: Path, max_depth: int = 8) -> List[Path]:
    """Find all __pycache__ directories under root."""
    results = []
    _walk_pycache(root, results, 0, max_depth)
    return results


def _walk_pycache(path: Path, results: list, depth: int, max_depth: int):
    if depth > max_depth:
        return
    try:
        for entry in os.scandir(path):
            if entry.is_dir(follow_symlinks=False):
                if entry.name == "__pycache__":
                    results.append(Path(entry.path))
                elif entry.name not in {".git", "node_modules"}:
                    _walk_pycache(Path(entry.path), results, depth + 1, max_depth)
    except (PermissionError, OSError):
        pass


def find_conda_cache() -> Dict:
    """Find conda package cache."""
    try:
        result = subprocess.run(
            ["conda", "info", "--json"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            import json
            data = json.loads(result.stdout)
            pkgs_dirs = data.get("pkgs_dirs", [])
            total_size = 0
            paths = []
            for d in pkgs_dirs:
                p = Path(d)
                if p.exists():
                    size = get_dir_size(p)
                    total_size += size
                    paths.append(p)
            if paths:
                return {
                    "name": "conda package cache",
                    "paths": paths,
                    "size": total_size,
                    "size_str": format_size(total_size),
                }
    except Exception:
        pass
    return {}


def scan_caches(scan_root: Path = None) -> List[Dict]:
    """Return all detected cache entries."""
    caches = []

    pip = find_pip_cache()
    if pip:
        caches.append(pip)

    if scan_root:
        pycache_dirs = find_pycache_dirs(scan_root)
        if pycache_dirs:
            total = sum(get_dir_size(p) for p in pycache_dirs)
            caches.append({
                "name": f"__pycache__ ({len(pycache_dirs)} dirs)",
                "paths": pycache_dirs,
                "size": total,
                "size_str": format_size(total),
            })

    conda = find_conda_cache()
    if conda:
        caches.append(conda)

    return caches


def clean_pip_cache() -> bool:
    """Clean pip cache via pip command."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "cache", "purge"],
            capture_output=True, text=True, timeout=30
        )
        return result.returncode == 0
    except Exception:
        return False


def clean_cache_entry(cache: Dict) -> int:
    """Clean a cache entry. Returns bytes freed."""
    freed = 0
    if "path" in cache:
        p = cache["path"]
        size = get_dir_size(p)
        if permanently_delete(p):
            freed += size
    if "paths" in cache:
        for p in cache["paths"]:
            size = get_dir_size(p)
            if permanently_delete(p):
                freed += size
    return freed
