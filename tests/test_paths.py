import pytest


@pytest.fixture(autouse=True)
def _chdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    yield


def test_paths_are_scoped_per_persona(monkeypatch):
    from ai_influencer import config as cfg
    from ai_influencer import paths

    monkeypatch.setattr(cfg.settings, "character_name", "Aria")
    aria_db = paths.db_path()
    aria_state = paths.state_path()

    monkeypatch.setattr(cfg.settings, "character_name", "Nova")
    nova_db = paths.db_path()
    nova_state = paths.state_path()

    assert aria_db != nova_db
    assert aria_state != nova_state
    assert "aria" in str(aria_db)
    assert "nova" in str(nova_db)


def test_db_is_isolated_between_personas(monkeypatch, tmp_path):
    from ai_influencer import config as cfg
    from ai_influencer import db

    monkeypatch.setattr(cfg.settings, "character_name", "Aria")
    db.init()
    db.record_post("Aria", "beach", "dress", "standing", "c", "m1", "u", "p")
    assert db.posts_in_last_24h() == 1

    monkeypatch.setattr(cfg.settings, "character_name", "Nova")
    db.init()
    # Nova has her own DB → 0 posts.
    assert db.posts_in_last_24h() == 0
