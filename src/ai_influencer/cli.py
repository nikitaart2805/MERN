from datetime import datetime
from pathlib import Path

import typer
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from rich.console import Console

from .config import settings
from .pipeline import run_once

app = typer.Typer(help="AI Instagram influencer generator & poster")
console = Console()


@app.command()
def generate(
    output: Path = typer.Option(Path("output"), help="Output directory"),
    dry_run: bool = typer.Option(False, help="Generate only, do not upload/post"),
) -> None:
    """Generate and post a single image."""
    result = run_once(output_dir=output, dry_run=dry_run)
    if result.posted:
        console.print(f"[bold green]POSTED[/] media_id={result.media_id}")
    else:
        console.print(f"[bold yellow]SKIPPED[/] reason={result.skipped_reason}")
    if result.image.local_path:
        console.print(f"image: {result.image.local_path}")
    console.print(f"caption:\n{result.caption}")


@app.command()
def schedule(
    output: Path = typer.Option(Path("output"), help="Output directory"),
) -> None:
    """Run scheduled posting according to POSTS_PER_DAY."""
    per_day = max(1, min(settings.posts_per_day, 6))
    hours = sorted({(9 + i * (12 // per_day)) % 24 for i in range(per_day)})
    scheduler = BlockingScheduler(timezone=settings.timezone)
    for h in hours:
        scheduler.add_job(
            lambda: run_once(output_dir=output),
            CronTrigger(hour=h, minute=0),
            id=f"post_{h}",
            misfire_grace_time=600,
        )
    console.print(
        f"[bold]scheduler started[/] tz={settings.timezone} hours={hours} "
        f"now={datetime.now().isoformat(timespec='seconds')}"
    )
    scheduler.start()


@app.command()
def check_config() -> None:
    """Print current configuration (redacted) and sanity-check."""
    def mask(v: str) -> str:
        return (v[:4] + "…") if v else "<unset>"

    console.print("[bold]Configuration[/]")
    console.print(f"  FAL_KEY:            {mask(settings.fal_key)}")
    console.print(f"  IG_USER_ID:         {settings.ig_user_id or '<unset>'}")
    console.print(f"  IG_ACCESS_TOKEN:    {mask(settings.ig_access_token)}")
    console.print(f"  PUBLIC_IMAGE_BASE:  {settings.public_image_base_url or '<unset>'}")
    console.print(f"  S3_BUCKET:          {settings.s3_bucket or '<unset>'}")
    console.print(f"  CHARACTER_NAME:     {settings.character_name}")
    console.print(f"  REFERENCE_IMAGE:    {settings.character_reference_image_url or '<unset>'}")
    console.print(f"  POSTS_PER_DAY:      {settings.posts_per_day}")
    console.print(f"  TIMEZONE:           {settings.timezone}")


if __name__ == "__main__":
    app()
