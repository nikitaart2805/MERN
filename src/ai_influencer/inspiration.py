"""Save reference videos (TikTok/Reels/Shorts) and extract semantic patterns.

Pipeline per URL:
  1. yt-dlp downloads the video + metadata.
  2. ffmpeg extracts 5 keyframes (one per ~20% of duration).
  3. Claude vision describes each frame and extracts a structured pattern.
  4. Pattern + metadata stored in inspiration.jsonl, keyframes kept on disk
     for the mutation step's perceptual-hash anti-clone check.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from anthropic import Anthropic

from . import paths
from .config import settings


def _store_path() -> Path:
    p = paths.data_root() / "inspiration.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _media_dir() -> Path:
    d = paths.data_root() / "inspiration"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class InspirationRecord:
    id: str
    url: str
    added_at: float
    title: str = ""
    caption: str = ""
    duration_s: float = 0.0
    keyframes: list[str] = field(default_factory=list)
    pattern: dict = field(default_factory=dict)


# ----- yt-dlp wrapper ------------------------------------------------------

def _download(url: str, out_dir: Path) -> dict:
    """Fetch video file + metadata via yt-dlp. Returns the metadata dict."""
    out_dir.mkdir(parents=True, exist_ok=True)
    template = str(out_dir / "video.%(ext)s")
    info_json = out_dir / "info.json"
    cmd = [
        "yt-dlp",
        "-f", "mp4/best",
        "--write-info-json",
        "--no-playlist",
        "-o", template,
        url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"yt-dlp failed: {res.stderr[-300:]}")
    # yt-dlp writes <name>.info.json next to the video; find it.
    candidates = list(out_dir.glob("*.info.json"))
    if candidates:
        info_json = candidates[0]
    return json.loads(info_json.read_text()) if info_json.exists() else {}


def _video_path(out_dir: Path) -> Path:
    for ext in ("mp4", "mkv", "webm", "mov"):
        for p in out_dir.glob(f"video.{ext}"):
            return p
    candidates = list(out_dir.glob("video.*"))
    if not candidates:
        raise RuntimeError("no downloaded video file found")
    return candidates[0]


def _extract_keyframes(video: Path, out_dir: Path, n: int = 5) -> list[Path]:
    """Extract `n` evenly spaced frames using ffmpeg."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not installed; required for keyframe extraction")
    duration = _probe_duration(video)
    times = [duration * (i + 1) / (n + 1) for i in range(n)]
    out_dir.mkdir(parents=True, exist_ok=True)
    paths_out: list[Path] = []
    for i, t in enumerate(times):
        out = out_dir / f"frame_{i:02d}.jpg"
        cmd = [
            "ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(video),
            "-frames:v", "1", "-q:v", "3", str(out),
        ]
        subprocess.run(cmd, capture_output=True, timeout=30, check=False)
        if out.exists():
            paths_out.append(out)
    return paths_out


def _probe_duration(video: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(video)],
        capture_output=True, text=True, timeout=15,
    )
    try:
        return float(res.stdout.strip())
    except (ValueError, AttributeError):
        return 0.0


# ----- Claude vision pattern extractor -------------------------------------

VISION_SYSTEM = """You analyze a short-form video for an AI influencer pipeline.
You will see 3-5 keyframes plus the caption. Extract structured ABSTRACT
patterns — never literal copies. Output JSON only.

JSON schema:
{
  "scene_type": "<short string: outdoor cafe / bedroom mirror / rooftop / car selfie / etc>",
  "outfit_concept": "<abstract: 'casual loungewear, light tones' — never brand names>",
  "lighting": "<warm directional / cool diffuse / neon / golden hour / etc>",
  "color_palette": ["<hex or name>", "<hex or name>", "<hex or name>"],
  "camera": {
    "angle": "<eye-level / low / high / dutch / over-shoulder>",
    "framing": "<close-up / medium / wide / full body>",
    "movement": "<static / pan / push-in / orbit / handheld>"
  },
  "pose_concept": "<abstract description of body pose and gesture>",
  "mood": "<one short phrase: 'relatable intimate' / 'playful confident' / etc>",
  "hook_structure": "<the rhetorical pattern: 'POV: + scenario' / 'list of N' / 'before/after' / 'question opener' / 'wordless visual'>",
  "duration_band": "<short 0-7s | medium 8-20s | long 21-60s>",
  "tags": ["<3-5 short keywords>"]
}
"""


def _call_vision(keyframes: list[Path], caption: str) -> dict:
    if not settings.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY required for inspiration extractor")
    client = Anthropic(api_key=settings.anthropic_api_key)

    content: list[dict] = []
    for kf in keyframes[:5]:
        b64 = base64.standard_b64encode(kf.read_bytes()).decode()
        content.append(
            {
                "type": "image",
                "source": {"type": "base64", "media_type": "image/jpeg", "data": b64},
            }
        )
    content.append({"type": "text", "text": f"Caption: {caption[:500]}"})

    resp = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=600,
        system=VISION_SYSTEM,
        messages=[{"role": "user", "content": content}],
    )
    text = "".join(
        b.text for b in resp.content if getattr(b, "type", "") == "text"
    ).strip()
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError(f"no JSON in vision output: {text[:200]}")
    return json.loads(m.group(0))


# ----- Public API ----------------------------------------------------------

def add(url: str) -> InspirationRecord:
    """Download URL, extract pattern, persist record."""
    rid = uuid.uuid4().hex[:12]
    work = _media_dir() / rid
    info = _download(url, work)
    video = _video_path(work)
    frames = _extract_keyframes(video, work, n=5)
    pattern = _call_vision(frames, info.get("description", "") or info.get("title", ""))

    rec = InspirationRecord(
        id=rid,
        url=url,
        added_at=time.time(),
        title=info.get("title", "")[:200],
        caption=(info.get("description") or "")[:1000],
        duration_s=float(info.get("duration") or _probe_duration(video)),
        keyframes=[str(p) for p in frames],
        pattern=pattern,
    )
    _append(rec)
    # Drop the video file — only keyframes are kept (anti-clone reference).
    try:
        video.unlink()
    except OSError:
        pass
    return rec


def _append(rec: InspirationRecord) -> None:
    with _store_path().open("a") as f:
        f.write(json.dumps(asdict(rec)) + "\n")


def list_all() -> list[InspirationRecord]:
    p = _store_path()
    if not p.exists():
        return []
    out: list[InspirationRecord] = []
    for line in p.read_text().splitlines():
        if not line.strip():
            continue
        try:
            data = json.loads(line)
            out.append(InspirationRecord(**data))
        except (json.JSONDecodeError, TypeError):
            continue
    return out


def remove(id_prefix: str) -> bool:
    p = _store_path()
    if not p.exists():
        return False
    kept: list[str] = []
    removed = False
    for line in p.read_text().splitlines():
        if not line.strip():
            continue
        try:
            data = json.loads(line)
            if data["id"].startswith(id_prefix):
                removed = True
                # Clean up keyframes folder
                folder = _media_dir() / data["id"]
                if folder.exists():
                    shutil.rmtree(folder, ignore_errors=True)
                continue
        except (json.JSONDecodeError, KeyError):
            pass
        kept.append(line)
    if removed:
        p.write_text("\n".join(kept) + ("\n" if kept else ""))
    return removed


def get(id_prefix: str) -> InspirationRecord | None:
    for r in list_all():
        if r.id.startswith(id_prefix):
            return r
    return None


def random_pick() -> InspirationRecord | None:
    import random
    items = list_all()
    return random.choice(items) if items else None
