import time

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import settings
from .safety import engage_kill_switch

GRAPH_BASE = "https://graph.facebook.com/v21.0"


class InstagramError(RuntimeError):
    pass


class PolicyWarning(InstagramError):
    """Meta returned a policy-related error. Triggers the kill-switch."""


def _require_credentials() -> None:
    if not settings.ig_user_id or not settings.ig_access_token:
        raise InstagramError("IG_USER_ID and IG_ACCESS_TOKEN must be set")


def _handle_meta_error(status: int, body: str) -> None:
    """Classify Meta errors; engage kill-switch on policy/spam signals."""
    low = body.lower()
    policy_signals = (
        "spam",
        "policy",
        "community",
        "abuse",
        "violates",
        "sensitive",
        "restricted",
        "blocked",
    )
    if any(s in low for s in policy_signals):
        engage_kill_switch(reason=f"meta_policy_{status}: {body[:200]}", hours=72)
        raise PolicyWarning(f"policy signal from Meta ({status}): {body}")
    raise InstagramError(f"{status} {body}")


def check_publishing_limit() -> int:
    """Return posts already published in the rolling 24h window. Abort if near cap."""
    _require_credentials()
    r = requests.get(
        f"{GRAPH_BASE}/{settings.ig_user_id}/content_publishing_limit",
        params={
            "fields": "quota_usage,config",
            "access_token": settings.ig_access_token,
        },
        timeout=15,
    )
    if r.status_code >= 400:
        _handle_meta_error(r.status_code, r.text)
    data = r.json().get("data", [])
    used = int(data[0].get("quota_usage", 0)) if data else 0
    if used >= settings.max_posts_per_24h:
        raise InstagramError(
            f"publishing quota reached: {used}/{settings.max_posts_per_24h}"
        )
    return used


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=20))
def _create_media_container(
    image_url: str, caption: str, alt_text: str | None
) -> str:
    data = {
        "image_url": image_url,
        "caption": caption,
        "access_token": settings.ig_access_token,
    }
    if alt_text:
        data["alt_text"] = alt_text
    r = requests.post(
        f"{GRAPH_BASE}/{settings.ig_user_id}/media", data=data, timeout=30
    )
    if r.status_code >= 400:
        _handle_meta_error(r.status_code, r.text)
    creation_id = r.json().get("id")
    if not creation_id:
        raise InstagramError(f"No creation id returned: {r.text}")
    return creation_id


def _wait_ready(creation_id: str, timeout_s: int = 120) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        r = requests.get(
            f"{GRAPH_BASE}/{creation_id}",
            params={
                "fields": "status_code",
                "access_token": settings.ig_access_token,
            },
            timeout=15,
        )
        if r.status_code >= 400:
            _handle_meta_error(r.status_code, r.text)
        status = r.json().get("status_code")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise InstagramError(f"Media container errored: {r.text}")
        time.sleep(3)
    raise InstagramError("Media container never became ready")


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=20))
def _publish(creation_id: str) -> str:
    r = requests.post(
        f"{GRAPH_BASE}/{settings.ig_user_id}/media_publish",
        data={
            "creation_id": creation_id,
            "access_token": settings.ig_access_token,
        },
        timeout=30,
    )
    if r.status_code >= 400:
        _handle_meta_error(r.status_code, r.text)
    media_id = r.json().get("id")
    if not media_id:
        raise InstagramError(f"No media id returned: {r.text}")
    return media_id


def post_image(image_url: str, caption: str, alt_text: str | None = None) -> str:
    _require_credentials()
    check_publishing_limit()
    creation_id = _create_media_container(image_url, caption, alt_text)
    _wait_ready(creation_id)
    return _publish(creation_id)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=20))
def _create_reel_container(video_url: str, caption: str, cover_url: str | None) -> str:
    data = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true",
        "access_token": settings.ig_access_token,
    }
    if cover_url:
        data["cover_url"] = cover_url
    r = requests.post(
        f"{GRAPH_BASE}/{settings.ig_user_id}/media", data=data, timeout=30
    )
    if r.status_code >= 400:
        _handle_meta_error(r.status_code, r.text)
    cid = r.json().get("id")
    if not cid:
        raise InstagramError(f"No reel creation id: {r.text}")
    return cid


def post_reel(video_url: str, caption: str, cover_url: str | None = None) -> str:
    """Publish a Reel. Video must be publicly reachable MP4, 3-90s, 9:16 preferred."""
    _require_credentials()
    check_publishing_limit()
    cid = _create_reel_container(video_url, caption, cover_url)
    # Reels encoding takes longer than photos.
    _wait_ready(cid, timeout_s=600)
    return _publish(cid)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=20))
def _create_story_container(image_url: str) -> str:
    r = requests.post(
        f"{GRAPH_BASE}/{settings.ig_user_id}/media",
        data={
            "media_type": "STORIES",
            "image_url": image_url,
            "access_token": settings.ig_access_token,
        },
        timeout=30,
    )
    if r.status_code >= 400:
        _handle_meta_error(r.status_code, r.text)
    cid = r.json().get("id")
    if not cid:
        raise InstagramError(f"No story creation id: {r.text}")
    return cid


def post_story(image_url: str) -> str:
    """Publish an image Story (ephemeral 24h). No caption field per Graph API."""
    _require_credentials()
    check_publishing_limit()
    cid = _create_story_container(image_url)
    _wait_ready(cid, timeout_s=180)
    return _publish(cid)
