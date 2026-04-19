"""Lightweight JSON-backed runtime state — LoRA URL, last-post info, counters.

State is persona-scoped: each CHARACTER_NAME gets its own file on disk.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from . import paths


@dataclass
class AppState:
    lora_url: str = ""
    lora_trigger: str = ""
    lora_trained_at: float = 0.0
    last_post_ts: float = 0.0
    last_media_id: str = ""
    posts_today: dict = field(default_factory=dict)


def load() -> AppState:
    p = paths.state_path()
    if not p.exists():
        return AppState()
    try:
        data = json.loads(p.read_text())
        return AppState(**data)
    except (json.JSONDecodeError, TypeError):
        return AppState()


def save(state: AppState) -> None:
    paths.state_path().write_text(json.dumps(asdict(state), indent=2))
