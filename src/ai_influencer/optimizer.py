"""Insights-driven sampling: bias `sample_scene` toward top-performing buckets.

Uses the SQLite insights table populated by `insights.refresh_recent`. Scores
each (location, outfit, pose, hour-of-day) bucket by (reach + likes*5 + saved*10)
normalized, then does weighted random draws from the top quartile.

Falls back to the uniform sampler when we don't have ≥10 scored posts yet —
cold start needs exploration, not exploitation.
"""

from __future__ import annotations

import random
import sqlite3
from dataclasses import dataclass

from . import paths
from .prompts import LOCATIONS, OUTFITS, POSES, MOODS, Scene, sample_scene


MIN_POSTS_FOR_OPTIMIZATION = 10
ENGAGEMENT_QUERY = """
    SELECT p.location, p.outfit, p.pose,
           COALESCE(i.reach, 0)       AS reach,
           COALESCE(i.likes, 0)       AS likes,
           COALESCE(i.saved, 0)       AS saved,
           COALESCE(i.comments, 0)    AS comments
    FROM posts p
    LEFT JOIN insights i ON i.media_id = p.media_id
    WHERE p.media_id IS NOT NULL
      AND i.fetched_at IS NOT NULL
"""


@dataclass
class Weights:
    locations: dict[str, float]
    outfits: dict[str, float]
    poses: dict[str, float]


def _engagement_score(reach: int, likes: int, saved: int, comments: int) -> float:
    return float(reach) + likes * 5.0 + saved * 10.0 + comments * 3.0


def _compute_weights() -> Weights | None:
    try:
        conn = sqlite3.connect(paths.db_path())
    except sqlite3.Error:
        return None
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(ENGAGEMENT_QUERY).fetchall()
    except sqlite3.Error:
        return None
    finally:
        conn.close()

    if len(rows) < MIN_POSTS_FOR_OPTIMIZATION:
        return None

    loc: dict[str, float] = {}
    out: dict[str, float] = {}
    pose: dict[str, float] = {}
    for r in rows:
        s = _engagement_score(r["reach"], r["likes"], r["saved"], r["comments"])
        loc[r["location"]] = loc.get(r["location"], 0.0) + s
        out[r["outfit"]] = out.get(r["outfit"], 0.0) + s
        pose[r["pose"]] = pose.get(r["pose"], 0.0) + s
    return Weights(locations=loc, outfits=out, poses=pose)


def _weighted_pick(options: list[str], scores: dict[str, float]) -> str:
    # Epsilon-greedy: 20% pure random to keep exploring.
    if random.random() < 0.2:
        return random.choice(options)
    weights = [scores.get(o, 0.0) + 1.0 for o in options]  # +1 smoothing
    return random.choices(options, weights=weights, k=1)[0]


def sample_optimized_scene() -> Scene:
    weights = _compute_weights()
    if weights is None:
        return sample_scene()
    return Scene(
        location=_weighted_pick(LOCATIONS, weights.locations),
        outfit=_weighted_pick(OUTFITS, weights.outfits),
        pose=_weighted_pick(POSES, weights.poses),
        mood=random.choice(MOODS),
    )
