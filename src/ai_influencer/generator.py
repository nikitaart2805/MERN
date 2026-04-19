import os
from dataclasses import dataclass
from pathlib import Path

import fal_client
import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from .character import Character
from .config import settings
from .prompts import Scene, build_prompt

# Flux.1 dev with PuLID — identity-preserving face generation
FAL_MODEL = "fal-ai/flux-pulid"


@dataclass
class GeneratedImage:
    prompt: str
    local_path: Path
    remote_url: str
    scene: Scene


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=30))
def _call_fal(prompt: str, negative_prompt: str, reference_image_url: str) -> str:
    if not settings.fal_key:
        raise RuntimeError("FAL_KEY not configured")
    os.environ["FAL_KEY"] = settings.fal_key

    result = fal_client.subscribe(
        FAL_MODEL,
        arguments={
            "prompt": prompt,
            "negative_prompt": negative_prompt,
            "reference_image_url": reference_image_url,
            "image_size": "portrait_4_3",
            "num_inference_steps": 28,
            "guidance_scale": 4.0,
            "id_weight": 1.0,
            "true_cfg": 1.0,
            "enable_safety_checker": True,
        },
        with_logs=False,
    )
    images = result.get("images") or []
    if not images:
        raise RuntimeError(f"fal.ai returned no images: {result}")
    return images[0]["url"]


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)


def generate(character: Character, scene: Scene, output_dir: Path) -> GeneratedImage:
    if not character.reference_image_url and not settings.character_reference_image_url:
        raise RuntimeError(
            "Character reference image URL is required for identity consistency. "
            "Set CHARACTER_REFERENCE_IMAGE_URL in .env"
        )
    ref_url = character.reference_image_url or settings.character_reference_image_url
    prompt = build_prompt(character, scene)
    remote_url = _call_fal(prompt, character.negative_prompt, ref_url)

    filename = f"{character.name.lower()}_{abs(hash(prompt)) % 10_000_000}.jpg"
    local_path = output_dir / filename
    _download(remote_url, local_path)

    return GeneratedImage(
        prompt=prompt,
        local_path=local_path,
        remote_url=remote_url,
        scene=scene,
    )
