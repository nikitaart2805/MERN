"""Lightweight JSON-backed runtime state — LoRA URL, last-post info, counters."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

STATE_PATH = Path("state.json")


@dataclass
class AppState:
    lora_url: str = ""
    lora_trigger: str = ""
    lora_trained_at: float = 0.0
    last_post_ts: float = 0.0
    last_media_id: str = ""
    posts_today: dict = field(default_factory=dict)  # {"YYYY-MM-DD": count}


def load() -> AppState:
    if not STATE_PATH.exists():
        return AppState()
    try:
        data = json.loads(STATE_PATH.read_text())
        return AppState(**data)
    except (json.JSONDecodeError, TypeError):
        return AppState()


def save(state: AppState) -> None:
    STATE_PATH.write_text(json.dumps(asdict(state), indent=2))
