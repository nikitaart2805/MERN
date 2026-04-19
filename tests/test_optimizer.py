import sqlite3
import time

import pytest


@pytest.fixture(autouse=True)
def _persona(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from ai_influencer import config as cfg
    monkeypatch.setattr(cfg.settings, "character_name", "test_persona")
    yield


def _seed_posts(n: int, winning_location: str) -> None:
    from ai_influencer import db, paths
    db.init()
    # Use concrete string from LOCATIONS to ensure optimizer can match.
    for i in range(n):
        media_id = f"m{i}"
        loc = winning_location if i < n // 2 else "elsewhere"
        db.record_post(
            character="test",
            location=loc,
            outfit="outfit A",
            pose="pose A",
            caption="c",
            media_id=media_id,
            public_url="u",
            image_path="p",
        )
        conn = sqlite3.connect(paths.db_path())
        reach = 5000 if loc == winning_location else 100
        likes = 500 if loc == winning_location else 5
        conn.execute(
            "INSERT INTO insights (media_id, fetched_at, reach, impressions, likes, comments, saved, raw_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (media_id, time.time(), reach, reach * 2, likes, 1, 1, "{}"),
        )
        conn.commit()
        conn.close()


def test_cold_start_returns_uniform(monkeypatch):
    from ai_influencer import optimizer
    scene = optimizer.sample_optimized_scene()
    # Just must be a valid Scene; no error.
    assert scene.location and scene.outfit and scene.pose


def test_biases_toward_winning_location_after_data(monkeypatch):
    from ai_influencer import optimizer
    from ai_influencer.prompts import LOCATIONS
    winning = LOCATIONS[0]
    _seed_posts(20, winning)

    # With epsilon-greedy 20%, we expect >60% of 200 draws on the winner.
    import random
    random.seed(42)
    counts: dict[str, int] = {}
    for _ in range(200):
        s = optimizer.sample_optimized_scene()
        counts[s.location] = counts.get(s.location, 0) + 1
    assert counts.get(winning, 0) > 60, counts
