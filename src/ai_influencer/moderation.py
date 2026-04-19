from dataclasses import dataclass
from pathlib import Path

from nudenet import NudeDetector

from .linters import LintResult, lint_prompt

# Classes NudeNet returns that would violate Instagram policy.
BLOCKED_CLASSES = {
    "FEMALE_GENITALIA_EXPOSED",
    "MALE_GENITALIA_EXPOSED",
    "BUTTOCKS_EXPOSED",
    "FEMALE_BREAST_EXPOSED",
    "ANUS_EXPOSED",
}

# Classes that IG's suggestive-content classifier also penalizes even through
# fabric. Flagged = route to human review rather than hard-block.
SUGGESTIVE_CLASSES = {
    "FEMALE_BREAST_COVERED",
    "BUTTOCKS_COVERED",
    "FEMALE_GENITALIA_COVERED",
}

DETECTION_THRESHOLD = 0.55
SUGGESTIVE_THRESHOLD = 0.7

_detector: NudeDetector | None = None


def _get_detector() -> NudeDetector:
    global _detector
    if _detector is None:
        _detector = NudeDetector()
    return _detector


@dataclass
class ModerationResult:
    safe: bool
    needs_review: bool
    violations: list[str]
    warnings: list[str]


def check_prompt_safe(prompt: str) -> LintResult:
    """Prompt-level gate. Run BEFORE generation to save GPU cost and CSE risk."""
    return lint_prompt(prompt)


def check_image(path: Path) -> ModerationResult:
    detector = _get_detector()
    detections = detector.detect(str(path))
    violations: list[str] = []
    warnings: list[str] = []
    for d in detections:
        cls = d.get("class", "")
        score = d.get("score", 0.0)
        if cls in BLOCKED_CLASSES and score >= DETECTION_THRESHOLD:
            violations.append(f"{cls}:{score:.2f}")
        elif cls in SUGGESTIVE_CLASSES and score >= SUGGESTIVE_THRESHOLD:
            warnings.append(f"{cls}:{score:.2f}")
    return ModerationResult(
        safe=not violations,
        needs_review=bool(warnings) and not violations,
        violations=violations,
        warnings=warnings,
    )
