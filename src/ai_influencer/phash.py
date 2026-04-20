"""Perceptual-hash anti-clone gate.

After we generate a mutated image, compare it to the inspiration's keyframes
using pHash. If Hamming distance is below MIN_DISTANCE, the output looks too
much like the source — reject and force regeneration.

Hamming distance interpretation (8x8 pHash, 64 bits):
  0-5    near-identical
  6-10   very similar (likely derivative)
  11-20  related but distinct (acceptable for "inspired by")
  >20    unrelated
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import imagehash
from PIL import Image

# Minimum acceptable distance between generated frame and any reference
# keyframe. Tuned conservatively — bias toward regenerating.
MIN_DISTANCE = 12


@dataclass
class PhashVerdict:
    ok: bool
    min_distance: int
    closest_reference: str | None


def hash_image(path: Path) -> imagehash.ImageHash:
    with Image.open(path) as im:
        return imagehash.phash(im)


def distance(a: Path, b: Path) -> int:
    return hash_image(a) - hash_image(b)


def check(generated: Path, references: list[Path]) -> PhashVerdict:
    """True if `generated` is sufficiently dissimilar from every reference."""
    if not references:
        return PhashVerdict(ok=True, min_distance=64, closest_reference=None)
    gh = hash_image(generated)
    best = 64
    closest: Path | None = None
    for ref in references:
        if not Path(ref).exists():
            continue
        d = gh - hash_image(Path(ref))
        if d < best:
            best = d
            closest = Path(ref)
    return PhashVerdict(
        ok=best >= MIN_DISTANCE,
        min_distance=best,
        closest_reference=str(closest) if closest else None,
    )
