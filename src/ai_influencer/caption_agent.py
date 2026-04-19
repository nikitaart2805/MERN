"""LLM-authored captions that follow each persona's voice bible.

Falls back to the template caption when no ANTHROPIC_API_KEY is set or the
call fails. Output is always passed through `linters.lint_caption` before use.
"""

from __future__ import annotations

import json
import os
import random
import re

from anthropic import Anthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from .character import Character
from .config import settings
from .linters import lint_caption, sanitize_hashtags
from .prompts import (
    DISCLOSURE_PREFIX,
    HASHTAG_POOL_BY_CONTEXT,
    Scene,
    _context_key,
    build_caption as template_caption,
)

SYSTEM_PROMPT = """You write Instagram captions for an AI-generated virtual model.

RULES — mandatory, non-negotiable:
1. First line MUST be exactly: "AI-generated · Virtual model"
2. Then ONE empty line.
3. Then 1-2 short sentences in the persona's voice (max 220 chars total).
4. Then ONE empty line.
5. Then exactly 3-5 hashtags, space-separated, lowercase, no banned tags.
6. Never use: "DM me", "link in bio for more", "exclusive content", "spicy",
   "nsfw", "uncensored", "subscribe", "of link", "more in bio", "premium".
7. Never use banned hashtags: onlyfans, fanvue, nude, nsfw, xxx, porn,
   spicy, sexy, adultmodel, bikinibody, lingerie, curvy, dm4more, linkinbio.
8. Never mention age, "young", "teen", or anything youth-coded.
9. Must always include #aimodel and #virtualinfluencer among the hashtags.

Output JSON only, shape: {"caption": "<full caption including disclosure, body, hashtags>"}
"""


def _user_prompt(character: Character, scene: Scene) -> str:
    ctx_tags = HASHTAG_POOL_BY_CONTEXT[_context_key(scene.location)]
    sig = list(character.signature_hashtags)
    return json.dumps(
        {
            "persona": {
                "name": character.name,
                "bio": character.bio,
                "backstory": character.backstory,
                "voice": character.voice,
            },
            "scene": {
                "location": scene.location,
                "outfit": scene.outfit,
                "pose": scene.pose,
                "mood": scene.mood,
            },
            "allowed_hashtag_pool": sig + ctx_tags + ["aimodel", "virtualinfluencer"],
        }
    )


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=5))
def _call_claude(character: Character, scene: Scene) -> str:
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    resp = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=400,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": _user_prompt(character, scene)}],
    )
    text = "".join(
        block.text for block in resp.content if getattr(block, "type", "") == "text"
    ).strip()
    # Extract JSON object even if the model wraps it.
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError(f"no JSON in caption response: {text[:200]}")
    data = json.loads(m.group(0))
    caption = data.get("caption", "").strip()
    if not caption:
        raise ValueError("empty caption")
    return caption


def _enforce_shape(caption: str) -> str:
    """Repair common LLM drift without re-prompting."""
    lines = [l.rstrip() for l in caption.splitlines()]
    if not lines or not lines[0].startswith("AI-generated"):
        lines.insert(0, DISCLOSURE_PREFIX)
    # Cap hashtags at 5 and drop banned ones.
    tags_in = re.findall(r"#(\w+)", caption)
    tags_clean = sanitize_hashtags(tags_in, limit=5)
    for must in ("aimodel", "virtualinfluencer"):
        if must not in tags_clean and len(tags_clean) < 5:
            tags_clean.append(must)
    # Reassemble: disclosure + blank + body + blank + hashtags.
    body_lines = [l for l in lines if l and not l.startswith("#") and not l.startswith("AI-generated")]
    body = " ".join(body_lines).strip()
    hashtag_line = " ".join(f"#{t}" for t in tags_clean)
    return f"{DISCLOSURE_PREFIX}\n\n{body}\n\n{hashtag_line}"


def generate_caption(character: Character, scene: Scene) -> str:
    """Primary entry point. Claude if possible, template if not, always lint-safe."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            raw = _call_claude(character, scene)
            caption = _enforce_shape(raw)
            if lint_caption(caption).ok:
                return caption
        except Exception:
            # Silent fallback — posting reliability beats caption creativity.
            pass
    return template_caption(character, scene, seed=random.randint(0, 10_000))
