from dataclasses import dataclass
from pathlib import Path

from nudenet import NudeDetector

# Classes NudeNet returns that would violate Instagram policy
BLOCKED_CLASSES = {
    "FEMALE_GENITALIA_EXPOSED",
    "MALE_GENITALIA_EXPOSED",
    "BUTTOCKS_EXPOSED",
    "FEMALE_BREAST_EXPOSED",
    "ANUS_EXPOSED",
}

# Score above which a detection is considered real
DETECTION_THRESHOLD = 0.55

_detector: NudeDetector | None = None


def _get_detector() -> NudeDetector:
    global _detector
    if _detector is None:
        _detector = NudeDetector()
    return _detector


@dataclass
class ModerationResult:
    safe: bool
    violations: list[str]


def check_image(path: Path) -> ModerationResult:
    detector = _get_detector()
    detections = detector.detect(str(path))
    violations = [
        d["class"]
        for d in detections
        if d.get("class") in BLOCKED_CLASSES and d.get("score", 0) >= DETECTION_THRESHOLD
    ]
    return ModerationResult(safe=len(violations) == 0, violations=violations)
