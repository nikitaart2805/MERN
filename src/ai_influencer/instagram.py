import time

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import settings

GRAPH_BASE = "https://graph.facebook.com/v21.0"


class InstagramError(RuntimeError):
    pass


def _require_credentials() -> None:
    if not settings.ig_user_id or not settings.ig_access_token:
        raise InstagramError("IG_USER_ID and IG_ACCESS_TOKEN must be set")


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=20))
def _create_media_container(image_url: str, caption: str) -> str:
    r = requests.post(
        f"{GRAPH_BASE}/{settings.ig_user_id}/media",
        data={
            "image_url": image_url,
            "caption": caption,
            "access_token": settings.ig_access_token,
        },
        timeout=30,
    )
    if r.status_code >= 400:
        raise InstagramError(f"create_media failed: {r.status_code} {r.text}")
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
        r.raise_for_status()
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
        raise InstagramError(f"publish failed: {r.status_code} {r.text}")
    media_id = r.json().get("id")
    if not media_id:
        raise InstagramError(f"No media id returned: {r.text}")
    return media_id


def post_image(image_url: str, caption: str) -> str:
    _require_credentials()
    creation_id = _create_media_container(image_url, caption)
    _wait_ready(creation_id)
    return _publish(creation_id)
