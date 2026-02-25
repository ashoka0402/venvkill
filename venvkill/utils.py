"""Utility functions for venvkill."""

import os
import shutil
from pathlib import Path
from datetime import datetime


def get_dir_size(path: Path) -> int:
    """Recursively calculate directory size in bytes."""
    total = 0
    try:
        for entry in os.scandir(path):
            try:
                if entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
                elif entry.is_dir(follow_symlinks=False):
                    total += get_dir_size(Path(entry.path))
            except (PermissionError, OSError):
                continue
    except (PermissionError, OSError):
        pass
    return total


def format_size(size_bytes: int) -> str:
    """Format bytes to human-readable string."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def get_last_modified(path: Path) -> datetime:
    """Get last modified timestamp of a directory."""
    try:
        stat = path.stat()
        return datetime.fromtimestamp(stat.st_mtime)
    except OSError:
        return datetime.now()


def days_since(dt: datetime) -> int:
    """Return days elapsed since a given datetime."""
    return (datetime.now() - dt).days


def safe_move_to_trash(path: Path, trash_dir: Path) -> bool:
    """Move directory to trash folder safely."""
    try:
        trash_dir.mkdir(parents=True, exist_ok=True)
        dest = trash_dir / path.name
        # Handle name collisions
        counter = 1
        while dest.exists():
            dest = trash_dir / f"{path.name}_{counter}"
            counter += 1
        shutil.move(str(path), str(dest))
        return True
    except (OSError, shutil.Error):
        return False


def permanently_delete(path: Path) -> bool:
    """Permanently delete a directory."""
    try:
        shutil.rmtree(path)
        return True
    except OSError:
        return False
