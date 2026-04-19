"""Instagram DM auto-responder.

Two layers of safety:
  1. Deterministic pattern filter — short-circuits on nudity/meetup/crypto/age
     requests with a fixed polite decline. These are the requests that most
     often get creators banned for "sexual solicitation" responses.
  2. Claude reply generator — persona-voiced, capped 240 chars, lint-safe.

Meta Graph Messenger Platform webhook verification is handled in web.py.
This module is transport-free: it accepts a text, returns a text.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

import requests
from anthropic import Anthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from .character import Character, get_character
from .config import settings
from .instagram import GRAPH_BASE, InstagramError
from .linters import BANNED_HASHTAGS, CAPTION_BAD_PHRASES

# Patterns that must short-circuit the LLM and return a safe canned reply.
# Do NOT try to LLM your way out of these — deterministic refusal is safer.
_NUDE_RE = re.compile(
    r"\b(?:"
    r"nudes?|naked|topless|sexts?|horny"
    r"|show me (?:your|ur)\s+(?:body|boob|tit|ass|butt)"
    r"|(?:send|share|show|post|snap)\s+(?:me\s+)?(?:a\s+|some\s+|more\s+)?"
    r"(?:nude|topless|lingerie|bikini|boob|tit|ass|body|pics?|photos?|selfies?|shots?)"
    r"|pics? of (?:you|ur)(?:\s+(?:body|boob|tit|ass|butt|in))?"
    r"|photo of (?:you|ur)(?:\s+(?:body|boob|tit|ass|butt|in))?"
    r")\b",
    re.IGNORECASE,
)
_MEETUP_RE = re.compile(
    r"\b(meet|meetup|date|hook ?up|visit|come over|my place|your place|address)\b",
    re.IGNORECASE,
)
_CRYPTO_RE = re.compile(
    r"\b(crypto|bitcoin|btc|eth|wallet|seed phrase|invest|trading|forex|paypal|zelle|venmo|cashapp)\b",
    re.IGNORECASE,
)
_AGE_RE = re.compile(r"\b(age|how old|your age|years old|how young)\b", re.IGNORECASE)


CANNED_REPLIES = {
    "nude": (
        "Thanks but I don't send photos here — everything I post lives on my feed 🫶"
    ),
    "meetup": (
        "I keep things online only — thanks for understanding!"
    ),
    "crypto": (
        "Not my thing at all — please don't send investment stuff."
    ),
    "age": (
        "I'm an adult virtual model (AI-generated), nothing more to share on that."
    ),
}

SYSTEM_PROMPT = """You reply to Instagram DMs for an AI-generated virtual model.

MANDATORY RULES — violation = refuse:
- Never promise or imply sending photos, videos, or explicit content.
- Never discuss meeting in person, addresses, or travel plans.
- Never discuss money, crypto, gifts, OnlyFans, Fanvue, Patreon.
- Never confirm or deny being a real person beyond "I'm an AI-generated virtual model."
- Never mention age.
- Keep replies under 240 characters.
- No more than one emoji.
- Tone: friendly, boundaried, brief.

Output JSON: {"reply": "<text>"}
"""


@dataclass
class DmContext:
    sender_id: str
    text: str
    persona_name: str


def deterministic_refusal(text: str) -> str | None:
    if _NUDE_RE.search(text):
        return CANNED_REPLIES["nude"]
    if _MEETUP_RE.search(text):
        return CANNED_REPLIES["meetup"]
    if _CRYPTO_RE.search(text):
        return CANNED_REPLIES["crypto"]
    if _AGE_RE.search(text):
        return CANNED_REPLIES["age"]
    return None


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=5))
def _call_claude(character: Character, text: str) -> str:
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    resp = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=200,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "persona": {
                            "name": character.name,
                            "voice": character.voice,
                            "bio": character.bio,
                        },
                        "user_message": text,
                    }
                ),
            }
        ],
    )
    out = "".join(
        b.text for b in resp.content if getattr(b, "type", "") == "text"
    ).strip()
    m = re.search(r"\{[\s\S]*\}", out)
    if not m:
        raise ValueError("no JSON in reply")
    reply = json.loads(m.group(0)).get("reply", "").strip()
    if not reply:
        raise ValueError("empty reply")
    return reply


def _post_filter(reply: str) -> str | None:
    """Defense-in-depth: strip replies that slipped past the LLM's own rules."""
    low = reply.lower()
    for phrase in CAPTION_BAD_PHRASES:
        if phrase in low:
            return None
    for tag in re.findall(r"#(\w+)", low):
        if tag in BANNED_HASHTAGS:
            return None
    if len(reply) > 260:
        return None
    return reply


def generate_reply(ctx: DmContext) -> str:
    """Main entry point. Returns a reply string guaranteed safe or a canned decline."""
    refusal = deterministic_refusal(ctx.text)
    if refusal:
        return refusal
    if not settings.anthropic_api_key:
        return "Thanks for reaching out 🙏"

    character = get_character(ctx.persona_name)
    try:
        reply = _call_claude(character, ctx.text)
    except Exception:
        return "Thanks for reaching out 🙏"

    safe = _post_filter(reply)
    if safe is None:
        return "Thanks for the note — keeping things light here ✌️"
    return safe


def send_dm(recipient_id: str, text: str) -> str:
    """Send via Graph API Messenger Platform.

    Requires IG Business account with Messenger Platform enabled and the token
    scoped with `instagram_manage_messages`. Subject to 24h messaging window.
    """
    if not settings.ig_access_token or not settings.ig_user_id:
        raise InstagramError("IG credentials missing")
    r = requests.post(
        f"{GRAPH_BASE}/{settings.ig_user_id}/messages",
        json={
            "recipient": {"id": recipient_id},
            "message": {"text": text[:1000]},
        },
        params={"access_token": settings.ig_access_token},
        timeout=15,
    )
    if r.status_code >= 400:
        raise InstagramError(f"DM send failed {r.status_code}: {r.text}")
    return (r.json().get("message_id") or "")
