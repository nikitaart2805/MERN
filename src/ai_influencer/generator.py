import os
from dataclasses import dataclass, field
from pathlib import Path

import fal_client
import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from . import state
from .character import Character
from .config import settings
from .prompts import Scene, build_prompt

# Three inference paths — picked based on state.json.
#   1. LoRA path (preferred): fal-ai/flux-lora with trained character LoRA.
#   2. PuLID-only (bootstrap): fal-ai/flux-pulid with reference face.
# LoRA wins on quality per 2025-26 community consensus; PuLID is the fallback
# until the character LoRA has been trained.
LORA_MODEL = "fal-ai/flux-lora"
PULID_MODEL = "fal-ai/flux-pulid"
FACE_DETAILER_MODEL = "fal-ai/face-detailer"


@dataclass
class GeneratedImage:
    prompt: str
    local_path: Path
    remote_url: str
    scene: Scene
    warnings: list[str] = field(default_factory=list)


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=30))
def _call_lora(prompt: str, negative: str, lora_url: str) -> str:
    os.environ["FAL_KEY"] = settings.fal_key
    result = fal_client.subscribe(
        LORA_MODEL,
        arguments={
            "prompt": prompt,
            "negative_prompt": negative,
            "loras": [{"path": lora_url, "scale": 0.9}],
            "image_size": "portrait_4_3",
            "num_inference_steps": 28,
            "guidance_scale": 3.5,
            "enable_safety_checker": True,
        },
        with_logs=False,
    )
    images = result.get("images") or []
    if not images:
        raise RuntimeError(f"fal.ai LoRA returned no images: {result}")
    return images[0]["url"]


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=30))
def _call_pulid(prompt: str, negative: str, reference_url: str) -> str:
    os.environ["FAL_KEY"] = settings.fal_key
    result = fal_client.subscribe(
        PULID_MODEL,
        arguments={
            "prompt": prompt,
            "negative_prompt": negative,
            "reference_image_url": reference_url,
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
        raise RuntimeError(f"fal.ai PuLID returned no images: {result}")
    return images[0]["url"]


def _detail_face(image_url: str) -> str:
    """Final polish pass — detailer sharpens face without drifting identity."""
    os.environ["FAL_KEY"] = settings.fal_key
    try:
        result = fal_client.subscribe(
            FACE_DETAILER_MODEL,
            arguments={"image_url": image_url},
            with_logs=False,
        )
        url = (result.get("image") or {}).get("url") or image_url
        return url
    except Exception:
        # Detailer is best-effort — a failure here shouldn't block posting.
        return image_url


def generate(
    character: Character,
    scene: Scene,
    output_dir: Path,
    detail: bool = True,
) -> GeneratedImage:
    if not settings.fal_key:
        raise RuntimeError("FAL_KEY not configured")

    s = state.load()
    prompt = build_prompt(character, scene)

    if s.lora_url:
        # LoRA path — inject trigger token so the model recognizes the identity.
        trigger = s.lora_trigger or "ohwx"
        prompt_lora = f"photo of {trigger}, {prompt}"
        remote_url = _call_lora(prompt_lora, character.negative_prompt, s.lora_url)
    else:
        ref = character.reference_image_url or settings.character_reference_image_url
        if not ref:
            raise RuntimeError(
                "No trained LoRA and no CHARACTER_REFERENCE_IMAGE_URL — "
                "run `influencer train-lora` or set a reference image."
            )
        remote_url = _call_pulid(prompt, character.negative_prompt, ref)

    if detail:
        remote_url = _detail_face(remote_url)

    filename = f"{character.name.lower()}_{abs(hash(prompt)) % 10_000_000}.jpg"
    local_path = output_dir / filename
    _download(remote_url, local_path)

    return GeneratedImage(
        prompt=prompt,
        local_path=local_path,
        remote_url=remote_url,
        scene=scene,
    )
