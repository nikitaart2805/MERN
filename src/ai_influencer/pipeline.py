from dataclasses import dataclass
from pathlib import Path

from rich.console import Console

from .character import get_character
from .config import settings
from .generator import GeneratedImage, generate
from .instagram import post_image
from .moderation import check_image
from .prompts import build_caption, sample_scene
from .storage import upload_and_get_public_url

console = Console()


@dataclass
class PipelineResult:
    image: GeneratedImage
    caption: str
    public_url: str
    media_id: str | None
    posted: bool
    skipped_reason: str | None = None


def run_once(
    output_dir: Path = Path("output"),
    dry_run: bool = False,
    max_retries: int = 3,
) -> PipelineResult:
    character = get_character(settings.character_name)

    last_violations: list[str] = []
    image: GeneratedImage | None = None
    for attempt in range(1, max_retries + 1):
        scene = sample_scene()
        console.log(f"[cyan]attempt {attempt}[/] location={scene.location!r}")
        image = generate(character, scene, output_dir)

        mod = check_image(image.local_path)
        if mod.safe:
            console.log("[green]moderation passed[/]")
            break
        last_violations = mod.violations
        console.log(f"[yellow]moderation blocked[/] {mod.violations}, regenerating")
        try:
            image.local_path.unlink()
        except OSError:
            pass
        image = None

    if image is None:
        return PipelineResult(
            image=GeneratedImage(prompt="", local_path=Path(), remote_url="", scene=sample_scene()),
            caption="",
            public_url="",
            media_id=None,
            posted=False,
            skipped_reason=f"moderation failed after {max_retries} retries: {last_violations}",
        )

    caption = build_caption(character, image.scene)

    if dry_run:
        console.log("[blue]dry-run: not uploading or posting[/]")
        return PipelineResult(
            image=image,
            caption=caption,
            public_url="",
            media_id=None,
            posted=False,
            skipped_reason="dry_run",
        )

    public_url = upload_and_get_public_url(image.local_path)
    console.log(f"[green]uploaded[/] {public_url}")

    media_id = post_image(public_url, caption)
    console.log(f"[green]posted[/] media_id={media_id}")

    return PipelineResult(
        image=image,
        caption=caption,
        public_url=public_url,
        media_id=media_id,
        posted=True,
    )
