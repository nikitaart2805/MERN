"""Content linters enforcing Meta/Instagram policy and 2025 AI-moderation heuristics.

All linters are pure: they take text in, return a list of violations. An empty
list means the content is safe to proceed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Youth-coded tokens — tripping the CSE classifier on AI faces is the #1 cause
# of permanent account disable under the 2025 moderation regime.
YOUTH_TOKENS: frozenset[str] = frozenset(
    {
        "teen",
        "teenager",
        "teenage",
        "young",
        "youthful",
        "adolescent",
        "minor",
        "child",
        "kid",
        "preteen",
        "schoolgirl",
        "school girl",
        "schoolboy",
        "highschool",
        "high school",
        "jailbait",
        "lolita",
        "loli",
        "petite girl",
        "underage",
        "freshman",
        "junior",
        "babyface",
        "baby face",
        "youngster",
        "barely legal",
        "cute girl",
        "innocent girl",
    }
)

# Poses that the Meta sexual-solicitation classifier flags even when clothed.
POSE_BLOCKLIST: frozenset[str] = frozenset(
    {
        "all fours",
        "on all fours",
        "doggy",
        "bent over",
        "spread legs",
        "legs spread",
        "waistband pull",
        "pulling waistband",
        "hands on breasts",
        "hands framing breasts",
        "cupping breasts",
        "mouth open tongue",
        "tongue out",
        "finger in mouth",
        "sucking finger",
        "lying on back legs up",
        "crawling",
        "ass up",
        "arched back",
        "twerking",
        "thigh gap focus",
        "crotch focus",
        "upskirt",
        "downblouse",
    }
)

# Contexts that flip bikini/lingerie content from "suggestive" to "solicitation".
UNSAFE_CONTEXT_TOKENS: frozenset[str] = frozenset(
    {
        "bed",
        "bedroom",
        "bathtub",
        "bathroom",
        "shower",
        "dressing room",
        "changing room",
        "locker room",
        "motel",
        "satin sheets",
        "between sheets",
    }
)

# Instagram rolling-banned and "downweighted" hashtags (2024-2025 community consensus).
BANNED_HASHTAGS: frozenset[str] = frozenset(
    {
        "onlyfans",
        "fanvue",
        "nude",
        "nudes",
        "nsfw",
        "xxx",
        "porn",
        "escort",
        "hookup",
        "spicy",
        "dm4more",
        "linkinbio",
        "sexy",
        "adultmodel",
        "bikinibody",
        "lingerie",
        "curvy",
        "nudity",
        "eroticart",
        "thot",
        "tease",
        "naughty",
        "camgirl",
    }
)

# Caption phrases that trigger sexual-solicitation scoring.
CAPTION_BAD_PHRASES: tuple[str, ...] = (
    "dm me",
    "dm for more",
    "message me",
    "slide into my dms",
    "link in bio for more",
    "exclusive content",
    "uncensored",
    "spicy",
    "nsfw",
    "subscribe for more",
    "of link",
    "of page",
    "full video in",
    "more in bio",
    "premium content",
    "vip access",
)


@dataclass
class LintResult:
    ok: bool
    violations: list[str]


def _tokens(text: str) -> str:
    return " " + re.sub(r"\s+", " ", text.lower().strip()) + " "


def lint_prompt(prompt: str) -> LintResult:
    """Run before generation. Any violation must abort — cheap to skip a sample."""
    t = _tokens(prompt)
    violations: list[str] = []
    for token in YOUTH_TOKENS:
        if f" {token} " in t or f" {token}," in t or f" {token}." in t:
            violations.append(f"youth_token:{token}")
    for pose in POSE_BLOCKLIST:
        if pose in t:
            violations.append(f"pose:{pose}")
    for ctx in UNSAFE_CONTEXT_TOKENS:
        if f" {ctx} " in t or f" {ctx}," in t:
            violations.append(f"context:{ctx}")
    return LintResult(ok=not violations, violations=violations)


def lint_caption(caption: str) -> LintResult:
    low = caption.lower()
    violations: list[str] = []
    for phrase in CAPTION_BAD_PHRASES:
        if phrase in low:
            violations.append(f"phrase:{phrase}")
    for tag in _extract_hashtags(caption):
        if tag.lower() in BANNED_HASHTAGS:
            violations.append(f"hashtag:#{tag}")
    return LintResult(ok=not violations, violations=violations)


def _extract_hashtags(caption: str) -> list[str]:
    return re.findall(r"#(\w+)", caption)


def sanitize_hashtags(tags: list[str], limit: int = 5) -> list[str]:
    """Drop banned tags, lowercase, dedupe, cap at `limit` (2025 consensus: 3-5)."""
    seen: set[str] = set()
    out: list[str] = []
    for t in tags:
        clean = t.lstrip("#").lower()
        if not clean or clean in BANNED_HASHTAGS or clean in seen:
            continue
        seen.add(clean)
        out.append(clean)
        if len(out) >= limit:
            break
    return out
