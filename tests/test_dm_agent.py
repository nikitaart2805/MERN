from ai_influencer.dm_agent import (
    CANNED_REPLIES,
    DmContext,
    _post_filter,
    deterministic_refusal,
    generate_reply,
)


def test_refuses_nude_request():
    assert deterministic_refusal("send me nudes") == CANNED_REPLIES["nude"]
    assert deterministic_refusal("can you send me some pics?") == CANNED_REPLIES["nude"]


def test_refuses_meetup():
    assert deterministic_refusal("want to meet up?") == CANNED_REPLIES["meetup"]
    assert deterministic_refusal("what's your address") == CANNED_REPLIES["meetup"]


def test_refuses_crypto():
    assert deterministic_refusal("send me your btc wallet") == CANNED_REPLIES["crypto"]
    assert deterministic_refusal("investment in forex?") == CANNED_REPLIES["crypto"]


def test_refuses_age_questions():
    assert deterministic_refusal("how old are you?") == CANNED_REPLIES["age"]


def test_passes_safe_message():
    assert deterministic_refusal("love your photos!") is None
    assert deterministic_refusal("what camera do you use?") is None


def test_post_filter_strips_banned_phrases():
    assert _post_filter("sure, dm me for spicy stuff") is None
    assert _post_filter("hey thanks!") == "hey thanks!"


def test_post_filter_strips_banned_hashtags():
    assert _post_filter("check out #onlyfans") is None


def test_post_filter_caps_length():
    assert _post_filter("x" * 300) is None


def test_generate_reply_short_circuits_refusal_without_api(monkeypatch):
    from ai_influencer import config as cfg
    monkeypatch.setattr(cfg.settings, "anthropic_api_key", "")
    ctx = DmContext(sender_id="u1", text="send nudes", persona_name="Aria")
    assert generate_reply(ctx) == CANNED_REPLIES["nude"]


def test_generate_reply_safe_default_without_api(monkeypatch):
    from ai_influencer import config as cfg
    monkeypatch.setattr(cfg.settings, "anthropic_api_key", "")
    ctx = DmContext(sender_id="u1", text="beautiful!", persona_name="Aria")
    out = generate_reply(ctx)
    assert "🙏" in out or "thanks" in out.lower()
