"""Image-to-video via fal.ai Kling for Reels.

Reels beat feed posts for discovery in 2025 per community consensus — this
module turns a still we already generated into a 5s clip with subtle motion.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import fal_client
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import settings
from .generator import _download

# Kling 1.6 image-to-video is the fastest, best-quality option via fal.ai.
VIDEO_MODEL = "fal-ai/kling-video/v1.6/standard/image-to-video"


@dataclass
class GeneratedVideo:
    local_path: Path
    remote_url: str
    duration_s: int


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=3, min=5, max=60))
def _call_kling(image_url: str, prompt: str, duration_s: int) -> str:
    os.environ["FAL_KEY"] = settings.fal_key
    result = fal_client.subscribe(
        VIDEO_MODEL,
        arguments={
            "image_url": image_url,
            "prompt": prompt,
            "duration": str(duration_s),
            "aspect_ratio": "9:16",
        },
        with_logs=False,
    )
    video = result.get("video") or {}
    url = video.get("url")
    if not url:
        raise RuntimeError(f"kling returned no video: {result}")
    return url


def animate(
    image_url: str,
    motion_prompt: str = "gentle natural motion, subtle hair movement, soft smile, cinematic",
    duration_s: int = 5,
    output_dir: Path = Path("output/video"),
) -> GeneratedVideo:
    remote_url = _call_kling(image_url, motion_prompt, duration_s)
    output_dir.mkdir(parents=True, exist_ok=True)
    local = output_dir / f"reel_{abs(hash(remote_url)) % 10_000_000}.mp4"
    _download(remote_url, local)
    return GeneratedVideo(local_path=local, remote_url=remote_url, duration_s=duration_s)
