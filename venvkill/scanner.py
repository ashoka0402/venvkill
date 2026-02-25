"""Scanner engine for detecting Python virtual environments."""

import os
import sys
import subprocess
from pathlib import Path
from typing import Generator, List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

# Directories to always skip
SKIP_DIRS = {
    ".git", "node_modules", ".svn", "__pycache__",
    "proc", "sys", "dev", "run",
}

ENV_NAMES = {
    "venv", ".venv", "env", ".env", "virtualenv",
    "__pypackages__", ".virtualenvs",
}


def is_python_env(path: Path) -> Optional[str]:
    """
    Check if a directory is a Python virtual environment.
    Returns env type string or None.
    """
    # Standard venv detection
    if (path / "pyvenv.cfg").exists():
        cfg_text = ""
        try:
            cfg_text = (path / "pyvenv.cfg").read_text(errors="ignore")
        except OSError:
            pass
        if "poetry" in cfg_text.lower():
            return "poetry"
        return "venv"

    # Conda detection
    if (path / "conda-meta").is_dir():
        return "conda"

    # Pipenv detection (Pipfile in parent)
    if (path / "Pipfile").exists() or (path.parent / "Pipfile").exists():
        if (path / "bin" / "python").exists() or (path / "Scripts" / "python.exe").exists():
            return "pipenv"

    # Generic: has python executable
    has_python = (
        (path / "bin" / "python").exists()
        or (path / "bin" / "python3").exists()
        or (path / "Scripts" / "python.exe").exists()
        or (path / "Scripts" / "python3.exe").exists()
    )
    if has_python:
        return "venv"

    return None


def scan_path(
    root: Path,
    deep: bool = False,
    max_depth: int = 6,
    _current_depth: int = 0,
) -> Generator[dict, None, None]:
    """
    Recursively scan a path for Python environments.
    Yields dicts with path and type info.
    """
    if _current_depth > max_depth:
        return

    try:
        entries = list(os.scandir(root))
    except (PermissionError, OSError):
        return

    for entry in entries:
        if not entry.is_dir(follow_symlinks=False):
            continue

        name = entry.name
        path = Path(entry.path)

        if name in SKIP_DIRS:
            continue

        # Check if it's an env
        env_type = is_python_env(path)
        if env_type:
            yield {"path": path, "type": env_type}
            # Don't scan inside environments unless deep
            if not deep:
                continue

        # Recurse
        if deep or name in ENV_NAMES or _current_depth < 4:
            yield from scan_path(
                path, deep=deep, max_depth=max_depth,
                _current_depth=_current_depth + 1
            )


def find_conda_envs() -> List[dict]:
    """Detect conda environments via conda CLI."""
    envs = []
    try:
        result = subprocess.run(
            ["conda", "env", "list", "--json"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            import json
            data = json.loads(result.stdout)
            for env_path in data.get("envs", []):
                p = Path(env_path)
                if p.exists() and p != Path(sys.prefix):
                    envs.append({"path": p, "type": "conda"})
    except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
        pass
    return envs


def find_poetry_envs() -> List[dict]:
    """Detect poetry environments via poetry CLI."""
    envs = []
    try:
        result = subprocess.run(
            ["poetry", "env", "list", "--full-path"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            for line in result.stdout.strip().splitlines():
                path_str = line.strip().split()[0]
                p = Path(path_str)
                if p.exists():
                    envs.append({"path": p, "type": "poetry"})
    except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
        pass
    return envs


def scan(
    paths: List[Path],
    deep: bool = False,
    project_only: bool = False,
    include_conda: bool = True,
    include_poetry: bool = True,
    progress_callback=None,
) -> List[dict]:
    """
    Main scan function. Returns list of environment dicts.
    Each dict: {path, type}
    """
    found = {}

    def add_env(env: dict):
        key = str(env["path"].resolve())
        if key not in found:
            found[key] = env

    max_depth = 2 if project_only else 6

    # Parallel scan across root paths
    with ThreadPoolExecutor(max_workers=min(len(paths), 4)) as executor:
        futures = {
            executor.submit(
                list,
                scan_path(p, deep=deep, max_depth=max_depth)
            ): p
            for p in paths
        }
        for future in as_completed(futures):
            try:
                for env in future.result():
                    add_env(env)
                    if progress_callback:
                        progress_callback(env)
            except Exception:
                pass

    # Additional sources
    if include_conda:
        for env in find_conda_envs():
            add_env(env)

    if include_poetry:
        for env in find_poetry_envs():
            add_env(env)

    return list(found.values())
