"""Telegram push notifier — best-effort alerts for ops events.

Events that matter:
  - New item queued for approval (with image preview).
  - Kill-switch engaged (policy warning from Meta).
  - Daily cap hit.
"""

from __future__ import annotations

from pathlib import Path

import requests

from .config import settings


def _configured() -> bool:
    return bool(settings.telegram_bot_token and settings.telegram_chat_id)


def send_text(text: str) -> None:
    if not _configured():
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            data={
                "chat_id": settings.telegram_chat_id,
                "text": text[:4000],
                "parse_mode": "Markdown",
                "disable_web_page_preview": "true",
            },
            timeout=10,
        )
    except requests.RequestException:
        pass


def send_photo(image_path: Path, caption: str) -> None:
    if not _configured():
        return
    try:
        with image_path.open("rb") as f:
            requests.post(
                f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendPhoto",
                data={
                    "chat_id": settings.telegram_chat_id,
                    "caption": caption[:1000],
                },
                files={"photo": f},
                timeout=30,
            )
    except (OSError, requests.RequestException):
        pass


def notify_queued(image_path: Path, queue_id: str, caption_preview: str) -> None:
    send_photo(
        image_path,
        f"*Review needed* `{queue_id}`\n\n{caption_preview[:300]}",
    )


def notify_killswitch(reason: str) -> None:
    send_text(f"*KILL SWITCH ENGAGED*\n\n{reason}\n\n72h pause. Check `.kill_switch`.")


def notify_posted(media_id: str, public_url: str) -> None:
    send_text(f"Posted `{media_id}`\n{public_url}")
