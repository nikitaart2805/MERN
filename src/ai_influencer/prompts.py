import random
from dataclasses import dataclass

from .character import Character


@dataclass(frozen=True)
class Scene:
    location: str
    outfit: str
    pose: str
    mood: str


LOCATIONS = [
    "on a rooftop terrace in Barcelona at golden hour, city skyline behind",
    "walking on a white sand beach in Mykonos, turquoise sea, palm trees",
    "inside a luxury Parisian apartment, tall windows, soft afternoon light",
    "at a poolside cabana in Bali, tropical plants, reflective water",
    "in a cobblestone alley in Rome, warm evening sun, vintage scooter nearby",
    "on a yacht deck in the Mediterranean, open sea, bright noon sun",
    "in a sleek rooftop pool in Dubai with skyline, late afternoon",
    "inside a minimalist coffee shop in Tokyo, soft window light",
    "on a ski lift in the Alps, snowy peaks, crisp winter air",
    "in a vineyard in Tuscany at sunset, rolling hills, warm tones",
    "in a boutique hotel lobby in Milan, marble floors, chandelier",
    "on a desert dune in Morocco at sunset, warm sand tones",
]

OUTFITS = [
    "elegant white sundress, delicate gold jewelry",
    "beige cashmere sweater and high-waist jeans, ankle boots",
    "chic black blazer over silk camisole, tailored trousers",
    "classy one-piece swimsuit and sheer beach wrap, straw hat",
    "crop top and high-waist leather skirt, minimal heels",
    "satin slip dress in champagne color, strappy sandals",
    "oversized knit sweater and shorts, sneakers",
    "tailored pantsuit in cream, silk blouse, loafers",
    "high-waist bikini and long flowing kaftan, oversized sunglasses",
    "athleisure yoga set, cropped top and leggings, fresh and sporty",
    "denim shorts and white linen shirt tied at waist",
    "classic trench coat over black turtleneck and jeans",
]

POSES = [
    "sitting relaxed on a chair, one leg crossed, looking softly at camera",
    "walking naturally towards camera, slight smile, hair moving in wind",
    "leaning against a wall with one hand in pocket, confident posture",
    "standing with back half-turned, looking over shoulder at camera",
    "laughing candidly with head slightly tilted back",
    "holding a coffee cup with both hands, thoughtful expression",
    "seated at a cafe table, chin resting on hand, gentle smile",
    "stretching arms up naturally with eyes closed, peaceful expression",
    "kneeling on sand facing camera, hands resting on knees",
    "running hand through hair, slight smirk, eye contact",
    "standing straight, arms relaxed, full body shot, editorial look",
    "sitting on a low wall, legs crossed, looking to the side",
]

MOODS = [
    "serene and confident",
    "joyful and candid",
    "thoughtful and introspective",
    "playful and warm",
    "elegant and composed",
    "adventurous and free-spirited",
]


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


def build_caption(character: Character, scene: Scene) -> str:
    openers = [
        "Finally here",
        "Days like this",
        "Little moments",
        "Slow mornings",
        "Golden hour mood",
        "Soft days",
        "Wanderlust calling",
        "Dreaming in color",
    ]
    hashtags = (
        "#travel #fashion #ootd #style #aesthetic #lifestyle "
        "#goldenhour #photooftheday #vibes #summervibes"
    )
    rng = random.Random()
    opener = rng.choice(openers)
    short_loc = scene.location.split(",")[0]
    return f"{opener} — {short_loc} ✨\n\n{hashtags}"
