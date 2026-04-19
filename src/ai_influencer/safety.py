"""Operational safety: kill-switch, warm-up guard, quiet hours, posting rate."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import settings


@dataclass
class SafetyVerdict:
    ok: bool
    reason: str | None = None


def kill_switch_engaged() -> bool:
    return Path(settings.kill_switch_file).exists()


def engage_kill_switch(reason: str, hours: int = 72) -> None:
    """Write a pause marker. Scheduler refuses to post until file is deleted or
    its `until` timestamp passes. Used on the first Meta warning to stop
    strike compounding."""
    until = datetime.now(timezone.utc) + timedelta(hours=hours)
    Path(settings.kill_switch_file).write_text(
        f"until={until.isoformat()}\nreason={reason}\n"
    )


def kill_switch_expired() -> bool:
    path = Path(settings.kill_switch_file)
    if not path.exists():
        return True
    try:
        for line in path.read_text().splitlines():
            if line.startswith("until="):
                until = datetime.fromisoformat(line.removeprefix("until="))
                if datetime.now(timezone.utc) >= until:
                    return True
    except Exception:
        return False
    return False


def _now_local() -> datetime:
    return datetime.now(ZoneInfo(settings.timezone))


def in_quiet_hours(now: datetime | None = None) -> bool:
    now = now or _now_local()
    start = settings.quiet_hours_start
    end = settings.quiet_hours_end
    h = now.hour
    if start <= end:
        return start <= h < end
    return h >= start or h < end


def in_warmup() -> bool:
    if not settings.account_created_at:
        return False
    try:
        created = datetime.fromisoformat(settings.account_created_at)
    except ValueError:
        return False
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) < created + timedelta(days=settings.warmup_days)


def preflight() -> SafetyVerdict:
    """Single gate called before every generation+post cycle."""
    if kill_switch_engaged() and not kill_switch_expired():
        return SafetyVerdict(False, "kill_switch engaged")
    if in_warmup():
        return SafetyVerdict(
            False, f"account in warmup ({settings.warmup_days} days after creation)"
        )
    if in_quiet_hours():
        return SafetyVerdict(
            False,
            f"quiet hours ({settings.quiet_hours_start:02d}:00-"
            f"{settings.quiet_hours_end:02d}:00 {settings.timezone})",
        )
    return SafetyVerdict(True)


def jitter_seconds(max_seconds: int = 1800) -> float:
    """Return a random 0..max delay (default 30 min) to break cron patterns."""
    import random
    return random.random() * max_seconds


def sleep_jitter(max_seconds: int = 1800) -> None:
    time.sleep(jitter_seconds(max_seconds))
