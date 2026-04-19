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
    identity_prompt=(
        "a 24-year-old european woman, long wavy honey-blonde hair, "
        "hazel eyes, defined cheekbones, natural soft makeup, full lips, "
        "slim athletic figure, height 172cm, tanned skin, small beauty mark on left cheek"
    ),
    style_prompt=(
        "photorealistic, shot on Sony A7IV, 50mm lens, shallow depth of field, "
        "natural lighting, film grain, editorial fashion photography, magazine cover quality, "
        "sharp focus on face, detailed skin texture, instagram aesthetic"
    ),
    negative_prompt=(
        "nude, nudity, topless, exposed nipples, explicit, pornographic, sexual, "
        "lingerie see-through, wet shirt, nsfw, underage, child, minor, "
        "deformed, extra limbs, bad anatomy, bad hands, extra fingers, mutated, "
        "blurry, low quality, watermark, text, logo, signature, cartoon, anime, 3d render"
    ),
    reference_image_url="",
)


def get_character(name: str = "Aria") -> Character:
    if name.lower() == "aria":
        return ARIA
    raise ValueError(f"Unknown character: {name}")
