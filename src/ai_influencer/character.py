from dataclasses import dataclass


@dataclass(frozen=True)
class Character:
    name: str
    identity_prompt: str
    style_prompt: str
    negative_prompt: str
    reference_image_url: str


ARIA = Character(
    name="Aria",
    # Explicit mature-adult markers — critical defense against CSE auto-flag,
    # the #1 cause of permanent account disable under 2025 Meta moderation.
    identity_prompt=(
        "a mature 28-year-old adult woman, clearly over 25, defined adult facial structure, "
        "long wavy honey-blonde hair, hazel eyes, high defined cheekbones, "
        "natural soft makeup, full lips, subtle laugh lines, slim athletic figure, "
        "height 172cm, lightly tanned skin, small beauty mark on left cheek, confident adult expression"
    ),
    style_prompt=(
        "photorealistic, shot on Sony A7IV, 50mm lens, shallow depth of field, "
        "natural lighting, film grain, editorial fashion photography, magazine cover quality, "
        "sharp focus on face, detailed adult skin texture, instagram aesthetic"
    ),
    negative_prompt=(
        "nude, nudity, topless, exposed nipples, visible areola, nipple outline, "
        "see-through fabric, wet clothes, explicit, pornographic, sexual, suggestive pose, "
        "all fours, spread legs, crotch focus, cleavage focus, nsfw, "
        "young, youthful, teen, teenager, child, minor, underage, schoolgirl, baby face, "
        "deformed, extra limbs, bad anatomy, bad hands, extra fingers, mutated, "
        "blurry, low quality, watermark, text, logo, signature, cartoon, anime, 3d render"
    ),
    reference_image_url="",
)


def get_character(name: str = "Aria") -> Character:
    if name.lower() == "aria":
        return ARIA
    raise ValueError(f"Unknown character: {name}")
