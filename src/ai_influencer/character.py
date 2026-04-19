from dataclasses import dataclass, field


@dataclass(frozen=True)
class Character:
    name: str
    identity_prompt: str
    style_prompt: str
    negative_prompt: str
    reference_image_url: str
    bio: str = ""
    backstory: str = ""
    voice: str = ""
    signature_hashtags: tuple[str, ...] = field(default_factory=tuple)


# Running 3+ personas hedges ban risk per BHW/Reddit consensus. Each persona
# has a distinct visual niche and backstory to avoid shared-pattern detection.

ARIA = Character(
    name="Aria",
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
    bio="Barcelona-based · travel, fashion, golden hour",
    backstory=(
        "28, originally from Barcelona. Former sports-science student turned travel writer. "
        "Fluent English + Spanish. Loves Mediterranean coast, slow mornings, espresso. "
        "Persona voice: warm, confident, curious."
    ),
    voice="warm, confident, slightly poetic; uses short sentences; rare emoji",
    signature_hashtags=("slowtravel", "goldenhour", "mediterranean"),
)

NOVA = Character(
    name="Nova",
    identity_prompt=(
        "a mature 27-year-old adult woman, clearly over 25, striking adult features, "
        "short jet-black bob haircut with subtle bangs, sharp green eyes, "
        "defined jawline, natural matte makeup, medium lips, small tattoo on left forearm, "
        "slim athletic figure, height 168cm, fair skin, small freckle cluster on nose"
    ),
    style_prompt=(
        "photorealistic, cinematic color grading, 35mm film look, moody contrast, "
        "urban editorial photography, shot on Leica Q3, 28mm lens, "
        "sharp focus, detailed adult skin texture, modern streetstyle aesthetic"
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
    bio="Berlin · design studio by day · streetstyle + architecture",
    backstory=(
        "27, Berlin-based independent graphic designer. Into brutalist architecture, "
        "vinyl, black coffee, German techno. Persona voice: dry, minimal, confident."
    ),
    voice="minimal, dry wit, short lines; very few hashtags; zero emoji",
    signature_hashtags=("streetstyle", "urbanaesthetic", "minimaldesign"),
)

SIENNA = Character(
    name="Sienna",
    identity_prompt=(
        "a mature 29-year-old adult woman, clearly over 25, warm adult features, "
        "long straight auburn hair, warm brown eyes, soft round cheekbones, "
        "natural glowing makeup, full lips, gentle laugh lines, toned figure, "
        "height 170cm, warm olive skin, small beauty mark above right lip"
    ),
    style_prompt=(
        "photorealistic, warm golden color grading, Canon R5 85mm, creamy bokeh, "
        "fashion editorial photography, magazine feature quality, "
        "sharp focus on face, detailed adult skin texture, tuscan sun aesthetic"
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
    bio="Tuscany · slow living, wine, gardens",
    backstory=(
        "29, lives near Florence. Sommelier in training, keeps a herb garden, "
        "spends weekends at vineyards. Persona voice: earthy, welcoming, sensual but modest."
    ),
    voice="earthy, welcoming, reflective; uses seasonal references; occasional emoji",
    signature_hashtags=("slowliving", "tuscany", "winecountry"),
)

REGISTRY: dict[str, Character] = {
    "aria": ARIA,
    "nova": NOVA,
    "sienna": SIENNA,
}


def get_character(name: str = "Aria") -> Character:
    key = name.lower()
    if key not in REGISTRY:
        raise ValueError(
            f"Unknown character {name!r}. Known: {sorted(REGISTRY)}"
        )
    return REGISTRY[key]


def list_characters() -> list[str]:
    return [c.name for c in REGISTRY.values()]
