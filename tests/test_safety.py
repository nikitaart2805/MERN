import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from ai_influencer import config as cfg
    # Point kill-switch to tmp cwd.
    monkeypatch.setattr(cfg.settings, "kill_switch_file", ".kill_switch")
    yield


def test_preflight_ok_by_default(monkeypatch):
    from ai_influencer import safety
    monkeypatch.setattr(safety, "in_quiet_hours", lambda *_: False)
    monkeypatch.setattr(safety, "in_warmup", lambda: False)
    assert safety.preflight().ok


def test_killswitch_blocks(monkeypatch):
    from ai_influencer import safety
    monkeypatch.setattr(safety, "in_quiet_hours", lambda *_: False)
    monkeypatch.setattr(safety, "in_warmup", lambda: False)
    safety.engage_kill_switch("test", hours=1)
    v = safety.preflight()
    assert not v.ok
    assert "kill_switch" in v.reason
    Path(".kill_switch").unlink()


def test_warmup_blocks_when_account_fresh(monkeypatch):
    from ai_influencer import config as cfg
    from ai_influencer import safety
    fresh = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    monkeypatch.setattr(cfg.settings, "account_created_at", fresh)
    monkeypatch.setattr(cfg.settings, "warmup_days", 21)
    monkeypatch.setattr(safety, "in_quiet_hours", lambda *_: False)
    v = safety.preflight()
    assert not v.ok
    assert "warmup" in v.reason


def test_quiet_hours_block():
    from ai_influencer import safety
    # Simulate 3 AM in the configured timezone.
    now = datetime(2026, 4, 19, 3, 0, tzinfo=timezone.utc)
    assert safety.in_quiet_hours(now)


def test_jitter_within_bounds():
    from ai_influencer import safety
    for _ in range(100):
        j = safety.jitter_seconds(max_seconds=1800)
        assert 0 <= j < 1800
