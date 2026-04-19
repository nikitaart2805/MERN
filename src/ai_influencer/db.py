"""SQLite-backed post history and scene-dedup index.

DB is persona-scoped via paths.db_path() — each CHARACTER_NAME gets its own
history file, so personas don't poison each other's dedup window.
"""

from __future__ import annotations

import hashlib
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass

from . import paths

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    media_id TEXT UNIQUE,
    character TEXT NOT NULL,
    scene_hash TEXT NOT NULL,
    location TEXT,
    outfit TEXT,
    pose TEXT,
    caption TEXT,
    public_url TEXT,
    image_path TEXT,
    approved_id TEXT
);
CREATE INDEX IF NOT EXISTS ix_posts_scene_hash ON posts(scene_hash);
CREATE INDEX IF NOT EXISTS ix_posts_ts ON posts(ts);

CREATE TABLE IF NOT EXISTS insights (
    media_id TEXT PRIMARY KEY,
    fetched_at REAL NOT NULL,
    reach INTEGER,
    impressions INTEGER,
    likes INTEGER,
    comments INTEGER,
    saved INTEGER,
    raw_json TEXT
);
"""


@contextmanager
def _conn():
    conn = sqlite3.connect(paths.db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    with _conn() as c:
        c.executescript(SCHEMA)


def scene_hash(character_name: str, location: str, outfit: str, pose: str) -> str:
    raw = f"{character_name}|{location}|{outfit}|{pose}".lower()
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def scene_seen_recently(hash_: str, within_days: int = 14) -> bool:
    cutoff = time.time() - within_days * 86400
    with _conn() as c:
        row = c.execute(
            "SELECT 1 FROM posts WHERE scene_hash = ? AND ts > ? LIMIT 1",
            (hash_, cutoff),
        ).fetchone()
    return row is not None


@dataclass
class PostRecord:
    id: int
    ts: float
    media_id: str | None
    character: str
    scene_hash: str
    location: str
    outfit: str
    pose: str
    caption: str
    public_url: str | None
    image_path: str | None


def record_post(
    character: str,
    location: str,
    outfit: str,
    pose: str,
    caption: str,
    media_id: str | None,
    public_url: str | None,
    image_path: str | None,
    approved_id: str | None = None,
) -> int:
    init()
    h = scene_hash(character, location, outfit, pose)
    with _conn() as c:
        cur = c.execute(
            """INSERT INTO posts
               (ts, media_id, character, scene_hash, location, outfit, pose,
                caption, public_url, image_path, approved_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                time.time(),
                media_id,
                character,
                h,
                location,
                outfit,
                pose,
                caption,
                public_url,
                image_path,
                approved_id,
            ),
        )
        return cur.lastrowid


def recent_posts(limit: int = 20) -> list[PostRecord]:
    init()
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM posts ORDER BY ts DESC LIMIT ?", (limit,)
        ).fetchall()
    return [
        PostRecord(
            id=r["id"],
            ts=r["ts"],
            media_id=r["media_id"],
            character=r["character"],
            scene_hash=r["scene_hash"],
            location=r["location"] or "",
            outfit=r["outfit"] or "",
            pose=r["pose"] or "",
            caption=r["caption"] or "",
            public_url=r["public_url"],
            image_path=r["image_path"],
        )
        for r in rows
    ]


def posts_in_last_24h() -> int:
    init()
    cutoff = time.time() - 86400
    with _conn() as c:
        row = c.execute(
            "SELECT COUNT(*) AS n FROM posts WHERE ts > ? AND media_id IS NOT NULL",
            (cutoff,),
        ).fetchone()
    return int(row["n"])


def save_insights(
    media_id: str,
    reach: int | None,
    impressions: int | None,
    likes: int | None,
    comments: int | None,
    saved: int | None,
    raw_json: str,
) -> None:
    init()
    with _conn() as c:
        c.execute(
            """INSERT INTO insights
               (media_id, fetched_at, reach, impressions, likes, comments, saved, raw_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(media_id) DO UPDATE SET
                 fetched_at=excluded.fetched_at,
                 reach=excluded.reach,
                 impressions=excluded.impressions,
                 likes=excluded.likes,
                 comments=excluded.comments,
                 saved=excluded.saved,
                 raw_json=excluded.raw_json""",
            (media_id, time.time(), reach, impressions, likes, comments, saved, raw_json),
        )
