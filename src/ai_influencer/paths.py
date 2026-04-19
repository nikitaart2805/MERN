"""Persona-scoped filesystem paths.

Running 3+ personas in parallel is a widely-cited ban-risk hedge, but only
works when their state never leaks into each other: separate DB, separate
state, separate queue, separate output directory. All path lookups in the
codebase go through this module so switching CHARACTER_NAME transparently
switches every on-disk namespace.
"""

from __future__ import annotations

import re
from pathlib import Path

from .config import settings


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]", "_", name.lower())


def active_persona_slug() -> str:
    return _slug(settings.character_name or "default")


def data_root() -> Path:
    root = Path("data") / active_persona_slug()
    root.mkdir(parents=True, exist_ok=True)
    return root


def db_path() -> Path:
    return data_root() / "history.db"


def state_path() -> Path:
    return data_root() / "state.json"


def queue_root() -> Path:
    root = data_root() / "queue"
    root.mkdir(parents=True, exist_ok=True)
    return root


def output_root() -> Path:
    root = data_root() / "output"
    root.mkdir(parents=True, exist_ok=True)
    return root


def kill_switch_path() -> Path:
    return data_root() / ".kill_switch"
