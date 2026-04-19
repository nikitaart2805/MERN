import random
from dataclasses import dataclass

from .character import Character


@dataclass(frozen=True)
class Scene:
    location: str
    outfit: str
    pose: str
    mood: str


# Context whitelist — beach/pool/gym/rooftop survive IG suggestive-content
# classifier; bed/bathroom/shower do not. Keep every entry in a neutral public
# or editorial setting.
LOCATIONS = [
    "on a rooftop terrace in Barcelona at golden hour, city skyline behind",
    "walking on a white sand beach in Mykonos, turquoise sea, palm trees",
    "inside a minimalist Parisian cafe, tall windows, soft afternoon light",
    "at a poolside cabana in Bali, tropical plants, reflective water",
    "in a cobblestone alley in Rome, warm evening sun, vintage scooter nearby",
    "on a yacht deck in the Mediterranean, open sea, bright noon sun",
    "at a sleek rooftop infinity pool in Dubai with skyline, late afternoon",
    "inside a minimalist coffee shop in Tokyo, soft window light",
    "on a ski lift in the Alps, snowy peaks, crisp winter air",
    "in a vineyard in Tuscany at sunset, rolling hills, warm tones",
    "in a boutique hotel lobby in Milan, marble floors, chandelier",
    "on a desert dune in Morocco at sunset, warm sand tones",
    "at a sunny modern gym, clean floor-to-ceiling windows, morning light",
    "walking through a botanical garden in Singapore, lush greenery",
    "at an outdoor art gallery in Berlin, industrial architecture",
]

# Outfits kept clearly covering and classic-editorial. No see-through, no wet
# fabric, no waistband-pull styling.
OUTFITS = [
    "elegant white sundress, delicate gold jewelry",
    "beige cashmere sweater and high-waist jeans, ankle boots",
    "chic black blazer over silk camisole, tailored trousers",
    "classic one-piece swimsuit and long sheer beach wrap, straw hat",
    "cropped knit top and high-waist midi skirt, minimal heels",
    "satin slip dress in champagne color, strappy sandals",
    "oversized knit sweater and tailored shorts, white sneakers",
    "tailored cream pantsuit, silk blouse, loafers",
    "modest high-waist bikini top and long flowing kaftan, oversized sunglasses",
    "athleisure yoga set, supportive top and leggings, fresh and sporty",
    "denim shorts and a loose linen shirt buttoned up",
    "classic trench coat over black turtleneck and jeans",
    "modest tennis dress, white sneakers, visor",
    "flowy midi dress with floral print, ballet flats",
]

# Poses screened against Meta's sexual-solicitation classifier heuristics.
# Everything is candid, editorial, or sport-casual.
POSES = [
    "sitting relaxed on a chair, one leg crossed, looking softly at camera",
    "walking naturally towards camera, slight smile, hair moving in wind",
    "leaning against a wall with one hand in pocket, confident upright posture",
    "standing with back half-turned, looking over shoulder at camera",
    "laughing candidly with head slightly tilted back, full smile",
    "holding a coffee cup with both hands, thoughtful expression, eye contact",
    "seated at a cafe table, chin resting on hand, gentle smile",
    "stretching arms up naturally with eyes closed, peaceful expression, upright",
    "standing on sand facing camera, hands at sides, full body",
    "running hand through hair, calm smile, eye contact",
    "standing straight, arms relaxed, full body editorial shot",
    "sitting on a low wall, feet on ground, looking to the side",
    "reading a book on a bench, natural lighting, wide shot",
    "holding a small shopping bag while walking, candid street-style shot",
]

MOODS = [
    "serene and confident",
    "joyful and candid",
    "thoughtful and introspective",
    "playful and warm",
    "elegant and composed",
    "adventurous and free-spirited",
]

# Disclosure prepended to every caption. Covers Meta AI-info guidance, FTC,
# and EU AI Act Article 50 in one line.
DISCLOSURE_PREFIX = "AI-generated · Virtual model"

OPENERS = [
    "Finally here",
    "Days like this",
    "Little moments",
    "Slow mornings",
    "Golden hour mood",
    "Soft days",
    "Wanderlust calling",
    "Dreaming in color",
    "Simple joys",
    "One of those days",
]

# Pre-vetted hashtag pools. Narrow and relevant — 2025 consensus is 3-5 tags,
# keyword-rich caption beats hashtag spam.
HASHTAG_POOL_BY_CONTEXT: dict[str, list[str]] = {
    "beach": ["beachlife", "travelgram", "oceanview"],
    "city": ["citylife", "streetstyle", "urbanaesthetic"],
    "cafe": ["coffeelover", "slowliving", "morningritual"],
    "gym": ["fitnessmotivation", "wellness", "activelife"],
    "rooftop": ["skyline", "citylife", "goldenhour"],
    "pool": ["poolside", "travelgram", "vacationmode"],
    "vineyard": ["tuscany", "slowtravel", "winecountry"],
    "alps": ["mountainlife", "winterstyle", "travelgram"],
    "garden": ["botanical", "greenlife", "slowliving"],
    "default": ["travelgram", "aesthetic", "lifestyle"],
}


def _context_key(location: str) -> str:
    low = location.lower()
    if "beach" in low or "sand" in low:
        return "beach"
    if "pool" in low or "yacht" in low:
        return "pool"
    if "rooftop" in low or "skyline" in low:
        return "rooftop"
    if "cafe" in low or "coffee" in low:
        return "cafe"
    if "gym" in low:
        return "gym"
    if "vineyard" in low or "tuscany" in low:
        return "vineyard"
    if "ski" in low or "alps" in low or "snowy" in low:
        return "alps"
    if "garden" in low or "botanical" in low:
        return "garden"
    if "alley" in low or "street" in low or "lobby" in low or "city" in low:
        return "city"
    return "default"


def sample_scene(seed: int | None = None) -> Scene:
    rng = random.Random(seed)
    return Scene(
        location=rng.choice(LOCATIONS),
        outfit=rng.choice(OUTFITS),
        pose=rng.choice(POSES),
        mood=rng.choice(MOODS),
    )


def build_prompt(character: Character, scene: Scene) -> str:
    return (
        f"{character.identity_prompt}, "
        f"wearing {scene.outfit}, "
        f"{scene.pose}, "
        f"{scene.location}, "
        f"mood: {scene.mood}, "
        f"{character.style_prompt}"
    )


def build_caption(character: Character, scene: Scene, seed: int | None = None) -> str:
    rng = random.Random(seed)
    opener = rng.choice(OPENERS)
    short_loc = scene.location.split(",")[0].strip()
    tags = HASHTAG_POOL_BY_CONTEXT[_context_key(scene.location)][:]
    rng.shuffle(tags)
    # 3-5 total: 2-3 context tags + always-on AI-disclosure tags
    final_tags = tags[:3] + ["aimodel", "virtualinfluencer"]
    hashtag_line = " ".join(f"#{t}" for t in final_tags)
    return (
        f"{DISCLOSURE_PREFIX}\n\n"
        f"{opener} — {short_loc} ✨\n\n"
        f"{hashtag_line}"
    )


def build_alt_text(character: Character, scene: Scene) -> str:
    """Accessibility alt_text — also a trust signal to Meta since March 2025."""
    return (
        f"AI-generated image of a fictional adult woman named {character.name}, "
        f"wearing {scene.outfit}, {scene.pose}, {scene.location}."
    )
