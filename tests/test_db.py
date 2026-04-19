import pytest


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from ai_influencer import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init()
    yield


def test_scene_hash_deterministic():
    from ai_influencer import db
    h1 = db.scene_hash("Aria", "beach", "white dress", "standing")
    h2 = db.scene_hash("Aria", "beach", "white dress", "standing")
    assert h1 == h2
    h3 = db.scene_hash("Aria", "beach", "white dress", "walking")
    assert h1 != h3


def test_record_and_detect_recent_scene():
    from ai_influencer import db
    h = db.scene_hash("Aria", "beach", "white dress", "standing")
    assert not db.scene_seen_recently(h)
    db.record_post(
        character="Aria",
        location="beach",
        outfit="white dress",
        pose="standing",
        caption="x",
        media_id="m1",
        public_url="http://x",
        image_path="/tmp/a.jpg",
    )
    assert db.scene_seen_recently(h)


def test_posts_in_last_24h_counts_only_published():
    from ai_influencer import db
    db.record_post("Aria", "a", "b", "c", "x", None, None, None)  # queued only
    db.record_post("Aria", "a2", "b", "c", "x", "m1", "u", "p")  # published
    db.record_post("Aria", "a3", "b", "c", "x", "m2", "u", "p")  # published
    assert db.posts_in_last_24h() == 2


def test_insights_upsert():
    from ai_influencer import db
    db.save_insights("m1", reach=100, impressions=200, likes=10,
                     comments=1, saved=2, raw_json="{}")
    db.save_insights("m1", reach=150, impressions=300, likes=20,
                     comments=2, saved=3, raw_json="{}")
    # Should not raise; PRIMARY KEY upsert works.
