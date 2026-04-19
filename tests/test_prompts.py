from ai_influencer.character import get_character, list_characters
from ai_influencer.linters import lint_caption, lint_prompt
from ai_influencer.prompts import (
    DISCLOSURE_PREFIX,
    build_alt_text,
    build_caption,
    build_prompt,
    sample_scene,
)


def test_registry_has_three_personas():
    names = list_characters()
    assert len(names) >= 3
    for n in names:
        get_character(n)


def test_scene_sample_deterministic_with_seed():
    a = sample_scene(seed=7)
    b = sample_scene(seed=7)
    assert a == b


def test_built_prompt_is_lint_clean_for_every_persona():
    for name in list_characters():
        c = get_character(name)
        for seed in range(10):
            scene = sample_scene(seed=seed)
            prompt = build_prompt(c, scene)
            assert lint_prompt(prompt).ok, (name, seed, prompt)


def test_caption_shape_and_lint_clean():
    c = get_character("Aria")
    scene = sample_scene(seed=1)
    caption = build_caption(c, scene)
    first_line, rest = caption.split("\n", 1)
    assert first_line == DISCLOSURE_PREFIX
    # 3-5 hashtags only.
    tags = [t for t in caption.split() if t.startswith("#")]
    assert 3 <= len(tags) <= 5
    assert lint_caption(caption).ok


def test_alt_text_mentions_ai_and_adult():
    c = get_character("Nova")
    scene = sample_scene(seed=3)
    alt = build_alt_text(c, scene)
    assert "AI-generated" in alt
    assert "adult" in alt
