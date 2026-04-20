from dataclasses import asdict, dataclass
from pathlib import Path

from rich.console import Console

from . import db, inspiration, notifier, phash, queue_store
from .caption_agent import generate_caption
from .character import get_character
from .config import settings
from .generator import GeneratedImage, generate
from .instagram import PolicyWarning, post_image
from .linters import lint_caption
from .metadata import c2pa_sign, tag_ai_generated
from .moderation import check_image, check_prompt_safe
from .mutation import MutatedPost, mutate
from .optimizer import sample_optimized_scene
from .prompts import build_alt_text, build_prompt
from .safety import preflight
from .storage import upload_and_get_public_url

console = Console()


@dataclass
class PipelineResult:
    posted: bool
    queued: bool
    skipped_reason: str | None
    image_path: str | None
    caption: str
    public_url: str | None
    media_id: str | None
    scene: dict | None = None


def _pick_fresh_scene(character_name: str, max_tries: int = 25):
    """Avoid repeating a scene used within the last 14 days. Uses insights-driven
    sampling once we have ≥10 posts with insights."""
    for _ in range(max_tries):
        scene = sample_optimized_scene()
        h = db.scene_hash(character_name, scene.location, scene.outfit, scene.pose)
        if not db.scene_seen_recently(h):
            return scene, h
    # Exhausted — accept duplication rather than block posting.
    scene = sample_optimized_scene()
    return scene, db.scene_hash(character_name, scene.location, scene.outfit, scene.pose)


def _generate_safe(output_dir: Path, max_retries: int = 3) -> GeneratedImage | None:
    character = get_character(settings.character_name)
    for attempt in range(1, max_retries + 1):
        scene, _ = _pick_fresh_scene(character.name)
        prompt = build_prompt(character, scene)

        prompt_lint = check_prompt_safe(prompt)
        if not prompt_lint.ok:
            console.log(f"[red]prompt blocked[/] {prompt_lint.violations}")
            continue

        console.log(f"[cyan]attempt {attempt}[/] location={scene.location!r}")
        image = generate(character, scene, output_dir)

        mod = check_image(image.local_path)
        if mod.violations:
            console.log(f"[yellow]image blocked[/] {mod.violations}, regenerating")
            try:
                image.local_path.unlink()
            except OSError:
                pass
            continue

        if mod.needs_review:
            console.log(f"[yellow]image needs review[/] {mod.warnings}")
            image.warnings = list(mod.warnings)
        return image
    return None


def run_once(
    output_dir: Path = Path("output"),
    dry_run: bool = False,
) -> PipelineResult:
    verdict = preflight()
    if not verdict.ok:
        console.log(f"[red]preflight refused[/] {verdict.reason}")
        return PipelineResult(
            posted=False,
            queued=False,
            skipped_reason=f"preflight: {verdict.reason}",
            image_path=None,
            caption="",
            public_url=None,
            media_id=None,
        )

    posts_24h = db.posts_in_last_24h()
    if posts_24h >= settings.max_posts_per_24h:
        return PipelineResult(
            posted=False,
            queued=False,
            skipped_reason=f"daily_cap: {posts_24h}/{settings.max_posts_per_24h}",
            image_path=None,
            caption="",
            public_url=None,
            media_id=None,
        )

    character = get_character(settings.character_name)
    image = _generate_safe(output_dir)
    if image is None:
        return PipelineResult(
            posted=False,
            queued=False,
            skipped_reason="moderation_retries_exhausted",
            image_path=None,
            caption="",
            public_url=None,
            media_id=None,
        )

    caption = generate_caption(character, image.scene)
    alt_text = build_alt_text(character, image.scene)

    caption_lint = lint_caption(caption)
    if not caption_lint.ok:
        console.log(f"[red]caption blocked[/] {caption_lint.violations}")
        return PipelineResult(
            posted=False,
            queued=False,
            skipped_reason=f"caption_lint: {caption_lint.violations}",
            image_path=str(image.local_path),
            caption=caption,
            public_url=None,
            media_id=None,
            scene=asdict(image.scene),
        )

    # Embed AI-generation provenance before any upload.
    tag_ai_generated(image.local_path, character.name, alt_text)
    signed_path = c2pa_sign(image.local_path)
    if signed_path != image.local_path:
        image.local_path = signed_path

    if dry_run:
        console.log("[blue]dry-run: not uploading or posting[/]")
        return PipelineResult(
            posted=False,
            queued=False,
            skipped_reason="dry_run",
            image_path=str(image.local_path),
            caption=caption,
            public_url=None,
            media_id=None,
            scene=asdict(image.scene),
        )

    if settings.require_approval or image.warnings:
        item = queue_store.enqueue(
            image_path=image.local_path,
            caption=caption,
            alt_text=alt_text,
            scene=asdict(image.scene),
            warnings=image.warnings,
        )
        console.log(f"[magenta]queued for approval[/] id={item.id}")
        notifier.notify_queued(image.local_path, item.id, caption)
        return PipelineResult(
            posted=False,
            queued=True,
            skipped_reason="awaiting_approval",
            image_path=str(image.local_path),
            caption=caption,
            public_url=None,
            media_id=None,
            scene=asdict(image.scene),
        )

    result = _upload_and_post(
        image_path=image.local_path,
        caption=caption,
        alt_text=alt_text,
        scene=asdict(image.scene),
        character_name=character.name,
    )
    return result


def _upload_and_post(
    image_path: Path,
    caption: str,
    alt_text: str,
    scene: dict,
    character_name: str,
    approved_id: str | None = None,
) -> PipelineResult:
    public_url = upload_and_get_public_url(image_path)
    console.log(f"[green]uploaded[/] {public_url}")
    try:
        media_id = post_image(public_url, caption, alt_text=alt_text)
    except PolicyWarning as exc:
        console.log(f"[red]policy warning — kill-switch engaged[/] {exc}")
        notifier.notify_killswitch(str(exc))
        db.record_post(
            character=character_name,
            location=scene.get("location", ""),
            outfit=scene.get("outfit", ""),
            pose=scene.get("pose", ""),
            caption=caption,
            media_id=None,
            public_url=public_url,
            image_path=str(image_path),
            approved_id=approved_id,
        )
        return PipelineResult(
            posted=False,
            queued=False,
            skipped_reason=f"policy_warning: {exc}",
            image_path=str(image_path),
            caption=caption,
            public_url=public_url,
            media_id=None,
            scene=scene,
        )
    console.log(f"[green]posted[/] media_id={media_id}")
    notifier.notify_posted(media_id, public_url)
    db.record_post(
        character=character_name,
        location=scene.get("location", ""),
        outfit=scene.get("outfit", ""),
        pose=scene.get("pose", ""),
        caption=caption,
        media_id=media_id,
        public_url=public_url,
        image_path=str(image_path),
        approved_id=approved_id,
    )
    return PipelineResult(
        posted=True,
        queued=False,
        skipped_reason=None,
        image_path=str(image_path),
        caption=caption,
        public_url=public_url,
        media_id=media_id,
        scene=scene,
    )


def run_inspired(
    output_dir: Path = Path("output"),
    inspiration_id: str | None = None,
    max_phash_retries: int = 3,
    dry_run: bool = False,
) -> PipelineResult:
    """Generate a post inspired by a saved reference, mutated to evade similarity detection."""
    verdict = preflight()
    if not verdict.ok:
        return PipelineResult(
            posted=False, queued=False,
            skipped_reason=f"preflight: {verdict.reason}",
            image_path=None, caption="", public_url=None, media_id=None,
        )

    rec = inspiration.get(inspiration_id) if inspiration_id else inspiration.random_pick()
    if rec is None:
        return PipelineResult(
            posted=False, queued=False,
            skipped_reason="no_inspiration_records",
            image_path=None, caption="", public_url=None, media_id=None,
        )

    character = get_character(settings.character_name)
    mutated: MutatedPost | None = None
    for _ in range(3):
        candidate = mutate(rec, character)
        if candidate is not None:
            mutated = candidate
            break
    if mutated is None:
        return PipelineResult(
            posted=False, queued=False,
            skipped_reason="mutation_failed_lint",
            image_path=None, caption="", public_url=None, media_id=None,
        )
    console.log(f"[cyan]inspired by {rec.id}[/] location={mutated.scene.location!r}")

    image: GeneratedImage | None = None
    refs = [Path(p) for p in rec.keyframes if Path(p).exists()]
    for attempt in range(1, max_phash_retries + 1):
        candidate = generate(character, mutated.scene, output_dir)
        verdict_p = phash.check(candidate.local_path, refs)
        if verdict_p.ok:
            console.log(f"[green]phash ok[/] distance={verdict_p.min_distance}")
            image = candidate
            break
        console.log(
            f"[yellow]phash too close[/] {verdict_p.min_distance} < {phash.MIN_DISTANCE}, "
            f"attempt {attempt}, regenerating"
        )
        try:
            candidate.local_path.unlink()
        except OSError:
            pass

    if image is None:
        return PipelineResult(
            posted=False, queued=False,
            skipped_reason="phash_too_similar_after_retries",
            image_path=None, caption=mutated.caption,
            public_url=None, media_id=None,
            scene=asdict(mutated.scene),
        )

    mod = check_image(image.local_path)
    if mod.violations:
        return PipelineResult(
            posted=False, queued=False,
            skipped_reason=f"image_blocked: {mod.violations}",
            image_path=str(image.local_path), caption=mutated.caption,
            public_url=None, media_id=None, scene=asdict(mutated.scene),
        )
    image.warnings = list(mod.warnings)

    alt_text = (
        f"AI-generated image of fictional adult woman {character.name}, "
        f"wearing {mutated.scene.outfit}, {mutated.scene.pose}, {mutated.scene.location}."
    )
    tag_ai_generated(image.local_path, character.name, alt_text)
    signed = c2pa_sign(image.local_path)
    if signed != image.local_path:
        image.local_path = signed

    if dry_run:
        return PipelineResult(
            posted=False, queued=False, skipped_reason="dry_run",
            image_path=str(image.local_path), caption=mutated.caption,
            public_url=None, media_id=None, scene=asdict(mutated.scene),
        )

    if settings.require_approval or image.warnings:
        item = queue_store.enqueue(
            image_path=image.local_path,
            caption=mutated.caption,
            alt_text=alt_text,
            scene=asdict(mutated.scene),
            warnings=image.warnings,
        )
        notifier.notify_queued(image.local_path, item.id, mutated.caption)
        return PipelineResult(
            posted=False, queued=True, skipped_reason="awaiting_approval",
            image_path=str(image.local_path), caption=mutated.caption,
            public_url=None, media_id=None, scene=asdict(mutated.scene),
        )

    return _upload_and_post(
        image_path=image.local_path,
        caption=mutated.caption,
        alt_text=alt_text,
        scene=asdict(mutated.scene),
        character_name=character.name,
    )


def drain_approved() -> list[PipelineResult]:
    results: list[PipelineResult] = []
    verdict = preflight()
    if not verdict.ok:
        console.log(f"[red]preflight refused[/] {verdict.reason}")
        return results
    character = get_character(settings.character_name)
    while (item := queue_store.pop_approved()) is not None:
        console.log(f"[blue]draining approved[/] {item.id}")
        results.append(
            _upload_and_post(
                image_path=Path(item.image_path),
                caption=item.caption,
                alt_text=item.alt_text,
                scene=item.scene,
                character_name=character.name,
                approved_id=item.id,
            )
        )
    return results
