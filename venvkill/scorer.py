"""Scoring engine — computes deletion priority score for environments."""

from typing import List


def compute_score(env: dict) -> float:
    """
    Deletion priority score formula:
        score = (size_in_gb * 3) + (days_unused / 30) + (broken_flag * 5)

    Higher score = higher deletion priority.
    """
    size_score = env.get("size_gb", 0) * 3
    inactive_score = env.get("days_unused", 0) / 30
    broken_score = 5 if env.get("broken", False) else 0
    return round(size_score + inactive_score + broken_score, 2)


def score_all(envs: List[dict]) -> List[dict]:
    """Compute scores for all environments and sort by score descending."""
    for env in envs:
        env["score"] = compute_score(env)
    return sorted(envs, key=lambda e: e["score"], reverse=True)
