import random
from datetime import datetime
from pathlib import Path

import typer
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from rich.console import Console
from rich.table import Table

from . import (
    db,
    dm_agent,
    inspiration,
    insights as insights_mod,
    queue_store,
    state,
    training,
    video,
)
from .character import list_characters
from .config import settings
from .instagram import post_reel, post_story
from .pipeline import drain_approved, run_inspired, run_once
from .safety import preflight
from .storage import upload_and_get_public_url

app = typer.Typer(help="AI Instagram influencer generator & poster")
console = Console()


def _allowed_hours() -> list[int]:
    """Posting hours excluding quiet window, distributed across the day."""
    per_day = max(1, min(settings.posts_per_day, 6))
    start = settings.quiet_hours_end
    end = settings.quiet_hours_start
    if end <= start:
        end += 24
    span = end - start
    step = max(1, span // per_day)
    return [(start + i * step) % 24 for i in range(per_day)]


@app.command()
def generate(
    output: Path = typer.Option(Path("output"), help="Output directory"),
    dry_run: bool = typer.Option(False, help="Generate only, do not upload/post"),
) -> None:
    """Generate a single image; post immediately if REQUIRE_APPROVAL=false."""
    result = run_once(output_dir=output, dry_run=dry_run)
    if result.posted:
        console.print(f"[bold green]POSTED[/] media_id={result.media_id}")
    elif result.queued:
        console.print(f"[bold magenta]QUEUED[/] awaiting approval")
    else:
        console.print(f"[bold yellow]SKIPPED[/] reason={result.skipped_reason}")
    if result.image_path:
        console.print(f"image: {result.image_path}")
    if result.caption:
        console.print(f"caption:\n{result.caption}")


@app.command()
def schedule(
    output: Path = typer.Option(Path("output"), help="Output directory"),
    jitter_minutes: int = typer.Option(30, help="Random offset ±N minutes"),
) -> None:
    """Run scheduled generation. Quiet hours, warm-up and kill-switch are enforced."""
    hours = _allowed_hours()
    scheduler = BlockingScheduler(timezone=settings.timezone)

    def job() -> None:
        # Extra per-run jitter so the real post time never matches the cron slot.
        import time
        time.sleep(random.uniform(0, jitter_minutes * 60))
        run_once(output_dir=output)

    for h in hours:
        # Randomize minute each trigger to avoid :00 / :30 fingerprinting.
        trigger = CronTrigger(
            hour=h,
            minute=random.randint(3, 57),
            timezone=settings.timezone,
        )
        scheduler.add_job(job, trigger, id=f"post_{h}", misfire_grace_time=600)

    console.print(
        f"[bold]scheduler started[/] tz={settings.timezone} hours={hours} "
        f"jitter=±{jitter_minutes}min now={datetime.now().isoformat(timespec='seconds')}"
    )
    scheduler.start()


@app.command("drain")
def drain(
    output: Path = typer.Option(Path("output"), help="Output directory"),
) -> None:
    """Publish all items already approved via `influencer approve`."""
    results = drain_approved()
    if not results:
        console.print("[yellow]nothing approved to drain[/]")
        return
    for r in results:
        if r.posted:
            console.print(f"[green]POSTED[/] media_id={r.media_id}")
        else:
            console.print(f"[yellow]SKIPPED[/] {r.skipped_reason}")


@app.command("queue")
def queue() -> None:
    """List items pending approval."""
    items = queue_store.list_pending()
    if not items:
        console.print("[yellow]queue empty[/]")
        return
    table = Table(title="Pending approval")
    table.add_column("id")
    table.add_column("created")
    table.add_column("warnings")
    table.add_column("caption")
    for it in items:
        ts = datetime.fromtimestamp(it.created_at).strftime("%Y-%m-%d %H:%M")
        table.add_row(
            it.id,
            ts,
            ", ".join(it.warnings) or "-",
            it.caption.split("\n")[0][:60],
        )
    console.print(table)


@app.command()
def approve(id_prefix: str) -> None:
    """Approve a queued item by id prefix."""
    item = queue_store.approve(id_prefix)
    console.print(f"[green]approved[/] {item.id} — run `influencer drain` to publish")


@app.command()
def reject(id_prefix: str) -> None:
    """Reject a queued item and delete its image."""
    item = queue_store.reject(id_prefix)
    console.print(f"[red]rejected[/] {item.id}")


@app.command("preflight-check")
def preflight_check() -> None:
    """Explain why the scheduler would or would not post right now."""
    verdict = preflight()
    if verdict.ok:
        console.print("[green]OK[/] safe to post")
    else:
        console.print(f"[red]BLOCKED[/] {verdict.reason}")


@app.command("inspire")
def inspire_add(url: str = typer.Argument(..., help="TikTok/Reels/YT-shorts URL")) -> None:
    """Save a reference video, extract its abstract pattern."""
    rec = inspiration.add(url)
    console.print(f"[green]added[/] id={rec.id} scene={rec.pattern.get('scene_type','?')}")


@app.command("inspire-list")
def inspire_list() -> None:
    """List saved inspirations."""
    items = inspiration.list_all()
    if not items:
        console.print("[yellow]no inspirations yet[/]")
        return
    table = Table(title="Inspirations")
    table.add_column("id")
    table.add_column("added")
    table.add_column("scene")
    table.add_column("mood")
    table.add_column("url")
    for it in items:
        ts = datetime.fromtimestamp(it.added_at).strftime("%Y-%m-%d %H:%M")
        table.add_row(
            it.id,
            ts,
            (it.pattern.get("scene_type") or "?")[:30],
            (it.pattern.get("mood") or "?")[:30],
            it.url[:50],
        )
    console.print(table)


@app.command("inspire-remove")
def inspire_remove(id_prefix: str) -> None:
    if inspiration.remove(id_prefix):
        console.print(f"[red]removed[/] {id_prefix}")
    else:
        console.print(f"[yellow]not found[/] {id_prefix}")


@app.command("inspire-post")
def inspire_post(
    inspiration_id: str = typer.Option("", help="Specific inspiration id; random if empty"),
    output: Path = typer.Option(Path("output"), help="Output directory"),
    dry_run: bool = typer.Option(False),
) -> None:
    """Generate a mutated post inspired by a saved reference."""
    result = run_inspired(
        output_dir=output,
        inspiration_id=inspiration_id or None,
        dry_run=dry_run,
    )
    if result.posted:
        console.print(f"[bold green]POSTED[/] media_id={result.media_id}")
    elif result.queued:
        console.print(f"[bold magenta]QUEUED[/] awaiting approval")
    else:
        console.print(f"[bold yellow]SKIPPED[/] {result.skipped_reason}")
    if result.image_path:
        console.print(f"image: {result.image_path}")
    if result.caption:
        console.print(f"caption:\n{result.caption}")


@app.command("dm-reply")
def dm_reply(
    message: str = typer.Argument(..., help="Simulated incoming DM text"),
) -> None:
    """Dry-run the DM reply generator against a given message."""
    ctx = dm_agent.DmContext(
        sender_id="cli", text=message, persona_name=settings.character_name
    )
    reply = dm_agent.generate_reply(ctx)
    console.print(f"[green]reply[/] {reply}")


@app.command("dm-send")
def dm_send(
    recipient_id: str = typer.Argument(..., help="IGSID of the recipient"),
    text: str = typer.Argument(..., help="Message body"),
) -> None:
    """Send a DM via the Messenger Platform API (24h window applies)."""
    mid = dm_agent.send_dm(recipient_id, text)
    console.print(f"[green]sent[/] message_id={mid}")


@app.command("personas")
def personas() -> None:
    """List known personas."""
    for n in list_characters():
        console.print(f"  {n}")


@app.command("reel")
def reel(
    image_url: str = typer.Argument(..., help="Public URL of the still frame"),
    caption: str = typer.Option("", help="Optional caption"),
    motion: str = typer.Option(
        "gentle natural motion, subtle hair movement, soft smile, cinematic",
        help="Motion prompt",
    ),
    duration: int = typer.Option(5, help="Duration in seconds (5 or 10)"),
) -> None:
    """Animate a still into a Reel (Kling) and publish it."""
    v = video.animate(image_url, motion, duration)
    public = upload_and_get_public_url(v.local_path)
    media_id = post_reel(public, caption or "AI-generated · Virtual model\n\n#aimodel #virtualinfluencer")
    console.print(f"[green]reel posted[/] media_id={media_id}")


@app.command("story")
def story(
    image_path_str: str = typer.Argument(..., help="Local image path"),
) -> None:
    """Publish an image Story (24h ephemeral)."""
    from pathlib import Path as _Path
    p = _Path(image_path_str)
    if not p.exists():
        console.print(f"[red]missing file:[/] {p}")
        raise typer.Exit(1)
    public = upload_and_get_public_url(p)
    media_id = post_story(public)
    console.print(f"[green]story posted[/] media_id={media_id}")


@app.command("web")
def web(
    host: str = typer.Option("127.0.0.1", help="Host to bind"),
    port: int = typer.Option(8000, help="Port"),
) -> None:
    """Start the mobile-friendly approval web UI."""
    import uvicorn
    from .web import app as web_app
    uvicorn.run(web_app, host=host, port=port)


@app.command("train-lora")
def train_lora(
    count: int = typer.Option(24, help="Number of bootstrap images to generate"),
    steps: int = typer.Option(1500, help="LoRA training steps"),
) -> None:
    """Bootstrap a dataset via PuLID and train a character LoRA on fal.ai."""
    result = training.bootstrap_and_train(count=count, steps=steps)
    console.print(f"[green]training result[/] {result}")


@app.command("history")
def history(limit: int = typer.Option(20, help="Rows to show")) -> None:
    """Show recent posts from the local SQLite history."""
    rows = db.recent_posts(limit=limit)
    if not rows:
        console.print("[yellow]no posts yet[/]")
        return
    table = Table(title="Recent posts")
    table.add_column("ts")
    table.add_column("media_id")
    table.add_column("location")
    table.add_column("outfit")
    for r in rows:
        ts = datetime.fromtimestamp(r.ts).strftime("%Y-%m-%d %H:%M")
        table.add_row(ts, r.media_id or "-", r.location[:40], r.outfit[:30])
    console.print(table)


@app.command("refresh-insights")
def refresh_insights(limit: int = typer.Option(20, help="Recent posts to refresh")) -> None:
    """Pull per-post reach/likes/comments from Meta Graph and store in SQLite."""
    n = insights_mod.refresh_recent(limit=limit)
    console.print(f"[green]insights refreshed[/] {n} posts")


@app.command("state")
def show_state() -> None:
    """Show runtime state (trained LoRA URL, last post, etc.)."""
    s = state.load()
    console.print(f"  lora_url:       {s.lora_url or '<untrained>'}")
    console.print(f"  lora_trigger:   {s.lora_trigger or '<unset>'}")
    if s.lora_trained_at:
        console.print(f"  trained_at:     {datetime.fromtimestamp(s.lora_trained_at).isoformat(timespec='seconds')}")
    console.print(f"  last_media_id:  {s.last_media_id or '<none>'}")


@app.command("check-config")
def check_config() -> None:
    """Print current configuration (redacted)."""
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
    console.print(f"  REQUIRE_APPROVAL:   {settings.require_approval}")
    console.print(f"  WARMUP_DAYS:        {settings.warmup_days}")
    console.print(f"  QUIET_HOURS:        {settings.quiet_hours_start:02d}:00-{settings.quiet_hours_end:02d}:00")
    console.print(f"  MAX_POSTS_PER_24H:  {settings.max_posts_per_24h}")
    console.print(f"  KILL_SWITCH_FILE:   {settings.kill_switch_file}")
    console.print(f"  APPROVAL_QUEUE:     {settings.approval_queue_dir}")


if __name__ == "__main__":
    app()
