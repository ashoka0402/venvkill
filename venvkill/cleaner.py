"""Safe deletion engine for venvkill."""

import tempfile
from pathlib import Path
from typing import List, Tuple

from .utils import safe_move_to_trash, permanently_delete, format_size

# Trash folder inside user's temp
TRASH_DIR = Path(tempfile.gettempdir()) / "venvkill_trash"


def preview_deletion(envs: List[dict]) -> Tuple[int, str]:
    """Return (total_bytes, human_readable) that would be freed."""
    total = sum(e.get("size", 0) for e in envs)
    return total, format_size(total)


def delete_env(env: dict, dry_run: bool = False, force: bool = False) -> Tuple[bool, str]:
    """
    Delete a single environment.
    - dry_run: just report, don't delete
    - force: skip trash, permanently delete immediately
    Returns (success, message).
    """
    path: Path = env["path"]
    size_str = env.get("size_str", "?")

    if not path.exists():
        return False, f"Path no longer exists: {path}"

    if dry_run:
        return True, f"[DRY RUN] Would delete {path} ({size_str})"

    if force:
        ok = permanently_delete(path)
        if ok:
            return True, f"Permanently deleted {path} ({size_str})"
        return False, f"Failed to delete {path}"
    else:
        ok = safe_move_to_trash(path, TRASH_DIR)
        if ok:
            return True, f"Moved to trash: {path} ({size_str})"
        return False, f"Failed to move {path} to trash"


def delete_envs(
    envs: List[dict],
    dry_run: bool = False,
    force: bool = False,
) -> List[Tuple[dict, bool, str]]:
    """
    Delete multiple environments.
    Returns list of (env, success, message).
    """
    results = []
    for env in envs:
        ok, msg = delete_env(env, dry_run=dry_run, force=force)
        results.append((env, ok, msg))
    return results


def auto_clean(
    envs: List[dict],
    days_threshold: int = 180,
    dry_run: bool = False,
    force: bool = False,
) -> List[Tuple[dict, bool, str]]:
    """Auto-clean environments unused beyond threshold."""
    targets = [e for e in envs if e.get("days_unused", 0) >= days_threshold]
    return delete_envs(targets, dry_run=dry_run, force=force)


def empty_trash() -> Tuple[int, str]:
    """Permanently delete everything in the venvkill trash."""
    if not TRASH_DIR.exists():
        return 0, "0 B"
    size = sum(
        f.stat().st_size for f in TRASH_DIR.rglob("*") if f.is_file()
    )
    permanently_delete(TRASH_DIR)
    return size, format_size(size)
