"""Character LoRA bootstrap and training on fal.ai.

Flow:
  1. Generate N bootstrap images via PuLID using the reference face.
  2. Zip images + captions.
  3. Upload zip to fal.ai storage.
  4. Kick off `fal-ai/flux-lora-fast-training` (~$2 / 2 min).
  5. Persist the returned LoRA file URL into state.json.

The trained LoRA becomes the production path; PuLID stays as a final face-lock
refinement. See research digest: LoRA (rank 32, 20-30 imgs) + PuLID is the
2025-26 consensus stack.
"""

from __future__ import annotations

import os
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import fal_client
from rich.console import Console
from tenacity import retry, stop_after_attempt, wait_exponential

from . import state
from .character import Character, get_character
from .config import settings
from .generator import _download
from .prompts import sample_scene, build_prompt

console = Console()

BOOTSTRAP_MODEL = "fal-ai/flux-pulid"
TRAIN_MODEL = "fal-ai/flux-lora-fast-training"


@dataclass
class BootstrapImage:
    path: Path
    caption: str


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=30))
def _gen_bootstrap(character: Character, prompt: str, out: Path) -> Path:
    os.environ["FAL_KEY"] = settings.fal_key
    ref = character.reference_image_url or settings.character_reference_image_url
    if not ref:
        raise RuntimeError("CHARACTER_REFERENCE_IMAGE_URL is required to bootstrap")
    result = fal_client.subscribe(
        BOOTSTRAP_MODEL,
        arguments={
            "prompt": prompt,
            "negative_prompt": character.negative_prompt,
            "reference_image_url": ref,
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
        raise RuntimeError(f"no image from bootstrap: {result}")
    url = images[0]["url"]
    _download(url, out)
    return out


def bootstrap_dataset(
    count: int = 24,
    output_dir: Path = Path("training/dataset"),
) -> list[BootstrapImage]:
    """Generate `count` varied shots of the character for LoRA training."""
    if not settings.fal_key:
        raise RuntimeError("FAL_KEY not configured")
    character = get_character(settings.character_name)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Training images benefit from a simple, consistent caption prefix using
    # a rare trigger token that the LoRA will learn to associate with the face.
    trigger = f"ohwx_{character.name.lower()}"
    items: list[BootstrapImage] = []
    for i in range(count):
        scene = sample_scene(seed=i * 37)
        prompt = build_prompt(character, scene)
        path = output_dir / f"{trigger}_{i:03d}.jpg"
        console.log(f"[cyan]bootstrap {i + 1}/{count}[/] {scene.location}")
        _gen_bootstrap(character, prompt, path)
        caption = (
            f"a photo of {trigger}, "
            f"wearing {scene.outfit}, {scene.pose}, {scene.location}"
        )
        (output_dir / f"{trigger}_{i:03d}.txt").write_text(caption)
        items.append(BootstrapImage(path=path, caption=caption))
    return items


def _zip_dataset(
    items: list[BootstrapImage], zip_path: Path = Path("training/dataset.zip")
) -> Path:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for it in items:
            zf.write(it.path, arcname=it.path.name)
            cap_path = it.path.with_suffix(".txt")
            if cap_path.exists():
                zf.write(cap_path, arcname=cap_path.name)
    return zip_path


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=2, min=4, max=30))
def train_lora(
    zip_path: Path,
    steps: int = 1500,
    trigger_word: str | None = None,
) -> dict:
    """Run fal.ai flux-lora-fast-training. Returns the endpoint result dict
    containing the trained LoRA weights URL."""
    os.environ["FAL_KEY"] = settings.fal_key
    console.log("[cyan]uploading dataset to fal.ai storage[/]")
    data_url = fal_client.upload_file(str(zip_path))

    console.log(f"[cyan]starting training[/] steps={steps}")
    started = time.time()
    result = fal_client.subscribe(
        TRAIN_MODEL,
        arguments={
            "images_data_url": data_url,
            "steps": steps,
            "trigger_word": trigger_word or "",
            "create_masks": True,
            "is_style": False,
            "is_input_format_already_preprocessed": False,
        },
        with_logs=True,
    )
    elapsed = time.time() - started
    console.log(f"[green]training complete[/] {elapsed:.0f}s")
    return result


def bootstrap_and_train(count: int = 24, steps: int = 1500) -> dict:
    """End-to-end: bootstrap → zip → train → persist LoRA URL into state.json."""
    character = get_character(settings.character_name)
    trigger = f"ohwx_{character.name.lower()}"

    items = bootstrap_dataset(count=count)
    zip_path = _zip_dataset(items)
    result = train_lora(zip_path, steps=steps, trigger_word=trigger)

    # Endpoint returns something like {"diffusers_lora_file": {"url": "..."}} or {"lora_url": "..."}.
    lora_url = (
        (result.get("diffusers_lora_file") or {}).get("url")
        or result.get("lora_url")
        or (result.get("config_file") or {}).get("url", "")
    )
    if not lora_url:
        raise RuntimeError(f"training result has no LoRA URL: {result}")

    s = state.load()
    s.lora_url = lora_url
    s.lora_trigger = trigger
    s.lora_trained_at = time.time()
    state.save(s)
    console.log(f"[green]LoRA saved[/] {lora_url}")
    return result
