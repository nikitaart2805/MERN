"""Tests for the mutation transformer's offline (no-API) safety guarantees."""

import pytest


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from ai_influencer import config as cfg
    monkeypatch.setattr(cfg.settings, "character_name", "test_persona")
    monkeypatch.setattr(cfg.settings, "anthropic_api_key", "")
    yield


def _ref():
    from ai_influencer.inspiration import InspirationRecord
    return InspirationRecord(
        id="abc123",
        url="https://example.com/v",
        added_at=0.0,
        title="ref",
        caption="POV: golden hour",
        duration_s=8,
        keyframes=[],
        pattern={
            "scene_type": "rooftop sunset",
            "mood": "warm intimate",
            "hook_structure": "POV: + relatable scenario",
        },
    )


def test_mutate_fallback_produces_lint_clean_caption():
    from ai_influencer.character import get_character
    from ai_influencer.linters import lint_caption, lint_prompt
    from ai_influencer.mutation import mutate
    from ai_influencer.prompts import build_prompt

    c = get_character("Aria")
    out = mutate(_ref(), c)
    assert out is not None
    assert lint_caption(out.caption).ok
    assert lint_prompt(build_prompt(c, out.scene)).ok
    assert out.inspired_by == "abc123"


def test_mutate_caption_starts_with_disclosure():
    from ai_influencer.character import get_character
    from ai_influencer.mutation import mutate

    out = mutate(_ref(), get_character("Aria"))
    assert out.caption.splitlines()[0] == "AI-generated · Virtual model"


def test_enforce_curated_snaps_to_allowed():
    import random
    from ai_influencer.mutation import _enforce_curated
    from ai_influencer.prompts import LOCATIONS

    rng = random.Random(0)
    # Off-list value gets snapped to a curated allowed location.
    snapped = _enforce_curated("a forbidden bedroom mirror selfie", LOCATIONS, rng)
    assert snapped in LOCATIONS

    # On-list value is preserved verbatim.
    assert _enforce_curated(LOCATIONS[3], LOCATIONS, rng) == LOCATIONS[3]
