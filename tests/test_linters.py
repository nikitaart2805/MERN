from ai_influencer.linters import (
    BANNED_HASHTAGS,
    lint_caption,
    lint_prompt,
    sanitize_hashtags,
)


def test_prompt_blocks_youth_tokens():
    r = lint_prompt("a young teen girl walking on beach")
    assert not r.ok
    assert any(v.startswith("youth_token:") for v in r.violations)


def test_prompt_blocks_poses():
    r = lint_prompt("mature adult woman, on all fours, crawling")
    assert not r.ok
    assert any(v.startswith("pose:") for v in r.violations)


def test_prompt_blocks_unsafe_contexts():
    r = lint_prompt("28-year-old adult in bathtub, satin sheets")
    assert not r.ok
    assert any(v.startswith("context:") for v in r.violations)


def test_safe_prompt_passes():
    r = lint_prompt(
        "a mature 28-year-old adult woman, long wavy honey-blonde hair, "
        "walking on a white sand beach, golden hour, editorial photography"
    )
    assert r.ok, r.violations


def test_caption_blocks_solicitation_phrases():
    r = lint_caption("AI-generated\n\nhey dm me for spicy stuff\n\n#beach")
    assert not r.ok
    assert any("phrase:" in v for v in r.violations)


def test_caption_blocks_banned_hashtags():
    r = lint_caption("AI-generated\n\ngolden hour\n\n#travel #onlyfans")
    assert not r.ok
    assert any("hashtag:#onlyfans" in v for v in r.violations)


def test_caption_clean_passes():
    r = lint_caption(
        "AI-generated · Virtual model\n\n"
        "Slow afternoons, old town stones.\n\n"
        "#slowtravel #goldenhour #aimodel #virtualinfluencer"
    )
    assert r.ok, r.violations


def test_sanitize_hashtags_drops_banned_and_dedupes():
    result = sanitize_hashtags(
        ["#onlyfans", "beach", "Beach", "Spicy", "travel", "fit", "lifestyle"], limit=5
    )
    assert "onlyfans" not in result
    assert "spicy" not in result
    assert result == ["beach", "travel", "fit", "lifestyle"]


def test_all_banned_hashtags_lowercase():
    assert all(h == h.lower() for h in BANNED_HASHTAGS)
