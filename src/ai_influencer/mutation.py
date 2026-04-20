"""Essence-preserving mutation of an inspiration record.

Goal: produce derivative content that any algorithm sees as a NEW post —
different location, outfit, palette, framing — while keeping the same
emotional hook, mood, pose category and rhetorical structure.

What is PRESERVED:
  - mood
  - hook_structure
  - pose_concept (general category, not literal pose)
  - duration_band

What is MUTATED:
  - scene_type (different location family)
  - outfit_concept (different garment family + colors)
  - lighting (shifted)
  - color_palette (analogous-shift)
  - camera angle and framing
  - caption text (same hook structure, new copy in persona voice)

The Scene that comes out is plug-compatible with our existing
`prompts.Scene` so the rest of the pipeline (lint → generate → moderate →
post) needs no changes.
"""

from __future__ import annotations

import json
import os
import random
import re
from dataclasses import dataclass

from anthropic import Anthropic

from .character import Character
from .config import settings
from .inspiration import InspirationRecord
from .linters import lint_caption, lint_prompt, sanitize_hashtags
from .prompts import (
    DISCLOSURE_PREFIX,
    HASHTAG_POOL_BY_CONTEXT,
    LOCATIONS,
    OUTFITS,
    POSES,
    Scene,
    _context_key,
    sample_scene,
)


@dataclass
class MutatedPost:
    scene: Scene
    caption: str
    motion_prompt: str
    inspired_by: str  # inspiration record id


MUTATION_SYSTEM = """You are a content-mutation engine for an AI influencer.
You are given:
  - a REFERENCE pattern (extracted from a viral video the operator liked)
  - a PERSONA voice bible
  - a CURATED LIST of allowed locations, outfits and poses (drawn from our
    safe-content catalog)

Produce a NEW post that:
  - PRESERVES the reference's mood, hook_structure and pose category.
  - MUTATES every surface feature so a perceptual-hash or CLIP-similarity
    detector would flag it as unrelated. Pick a DIFFERENT location family
    (don't reuse the reference's scene_type), DIFFERENT outfit family,
    DIFFERENT lighting and DIFFERENT camera framing.
  - Stays inside our safe-content rules: never bedrooms / bathrooms /
    bathtubs, never youth-coded language, never sexually-suggestive poses
    (no all-fours, no waistband-pull, no crotch focus).

OUTPUT JSON only:
{
  "location": "<MUST be picked verbatim from allowed_locations>",
  "outfit":   "<MUST be picked verbatim from allowed_outfits>",
  "pose":     "<MUST be picked verbatim from allowed_poses>",
  "mood":     "<short phrase, may inherit from reference>",
  "caption_body": "<1-2 sentences in persona voice; same hook_structure as reference; max 220 chars>",
  "motion_prompt": "<short cinematic motion description for image-to-video, e.g. 'gentle pan, soft hair movement, warm rim light'>"
}
"""


def _user_prompt(rec: InspirationRecord, character: Character) -> str:
    return json.dumps(
        {
            "reference_pattern": rec.pattern,
            "reference_caption": rec.caption[:300],
            "persona": {
                "name": character.name,
                "bio": character.bio,
                "voice": character.voice,
                "signature_hashtags": list(character.signature_hashtags),
            },
            "allowed_locations": LOCATIONS,
            "allowed_outfits": OUTFITS,
            "allowed_poses": POSES,
            "preserve": ["mood", "hook_structure", "pose_concept", "duration_band"],
            "mutate": ["scene_type", "outfit_concept", "lighting", "color_palette",
                       "camera.angle", "camera.framing"],
        }
    )


def _call_claude(rec: InspirationRecord, character: Character) -> dict:
    client = Anthropic(api_key=settings.anthropic_api_key)
    resp = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=600,
        system=MUTATION_SYSTEM,
        messages=[{"role": "user", "content": _user_prompt(rec, character)}],
    )
    text = "".join(
        b.text for b in resp.content if getattr(b, "type", "") == "text"
    ).strip()
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError(f"no JSON in mutation output: {text[:200]}")
    return json.loads(m.group(0))


def _enforce_curated(value: str, allowed: list[str], rng: random.Random) -> str:
    """If LLM drifted off the curated list, snap to a random valid option."""
    if value in allowed:
        return value
    return rng.choice(allowed)


def _build_caption(character: Character, scene: Scene, body: str) -> str:
    ctx_tags = HASHTAG_POOL_BY_CONTEXT[_context_key(scene.location)]
    sig = list(character.signature_hashtags)
    tags = sanitize_hashtags(sig + ctx_tags + ["aimodel", "virtualinfluencer"], limit=5)
    return f"{DISCLOSURE_PREFIX}\n\n{body.strip()[:220]}\n\n{' '.join('#' + t for t in tags)}"


def mutate(rec: InspirationRecord, character: Character) -> MutatedPost | None:
    """Returns a MutatedPost or None if the result fails any safety lint."""
    if not settings.anthropic_api_key:
        # No LLM available — fall back to a uniform random scene that at
        # least preserves the persona's hashtags.
        scene = sample_scene()
        body = "Found a new corner of the world."
        return MutatedPost(
            scene=scene,
            caption=_build_caption(character, scene, body),
            motion_prompt="gentle natural motion, subtle hair movement, soft smile, cinematic",
            inspired_by=rec.id,
        )

    try:
        out = _call_claude(rec, character)
    except Exception:
        return None

    rng = random.Random()
    location = _enforce_curated(out.get("location", ""), LOCATIONS, rng)
    outfit = _enforce_curated(out.get("outfit", ""), OUTFITS, rng)
    pose = _enforce_curated(out.get("pose", ""), POSES, rng)
    # Anti-clone: refuse if the mutation kept the reference's exact scene_type.
    ref_scene_type = (rec.pattern.get("scene_type") or "").lower()
    if ref_scene_type and ref_scene_type in location.lower():
        # Force a different location.
        alts = [l for l in LOCATIONS if ref_scene_type not in l.lower()]
        location = rng.choice(alts) if alts else location

    mood = (out.get("mood") or "candid and warm").strip()[:60]
    body = (out.get("caption_body") or "").strip()
    motion = (out.get("motion_prompt") or
              "gentle natural motion, subtle hair movement, soft smile, cinematic").strip()

    scene = Scene(location=location, outfit=outfit, pose=pose, mood=mood)

    # Final lint passes — better to drop than to post a flagged item.
    from .prompts import build_prompt
    if not lint_prompt(build_prompt(character, scene)).ok:
        return None
    caption = _build_caption(character, scene, body or "A new corner of the world.")
    if not lint_caption(caption).ok:
        return None

    return MutatedPost(scene=scene, caption=caption, motion_prompt=motion, inspired_by=rec.id)
