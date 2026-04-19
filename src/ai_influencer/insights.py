"""Pull post insights from Meta Graph API and persist them into SQLite."""

from __future__ import annotations

import json

import requests

from . import db
from .config import settings
from .instagram import GRAPH_BASE, InstagramError


METRICS = ["reach", "impressions", "likes", "comments", "saved"]


def fetch_insights(media_id: str) -> dict:
    if not settings.ig_access_token:
        raise InstagramError("IG_ACCESS_TOKEN not configured")
    r = requests.get(
        f"{GRAPH_BASE}/{media_id}/insights",
        params={
            "metric": ",".join(METRICS),
            "access_token": settings.ig_access_token,
        },
        timeout=20,
    )
    if r.status_code >= 400:
        raise InstagramError(f"insights {r.status_code}: {r.text}")
    return r.json()


def refresh_recent(limit: int = 20) -> int:
    updated = 0
    for post in db.recent_posts(limit=limit):
        if not post.media_id:
            continue
        try:
            payload = fetch_insights(post.media_id)
        except InstagramError:
            continue
        values: dict[str, int | None] = {m: None for m in METRICS}
        for entry in payload.get("data", []):
            name = entry.get("name")
            vals = entry.get("values") or []
            if name in values and vals:
                values[name] = int(vals[0].get("value", 0))
        db.save_insights(
            media_id=post.media_id,
            reach=values["reach"],
            impressions=values["impressions"],
            likes=values["likes"],
            comments=values["comments"],
            saved=values["saved"],
            raw_json=json.dumps(payload),
        )
        updated += 1
    return updated
