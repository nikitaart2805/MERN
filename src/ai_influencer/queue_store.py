"""Filesystem-backed human-in-the-loop approval queue.

Each pending item is a JSON file in `APPROVAL_QUEUE_DIR/pending/`. The image
lives alongside it. `approve` moves the JSON to `APPROVAL_QUEUE_DIR/approved/`;
`reject` moves it to `rejected/` and unlinks the image.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from .config import settings


@dataclass
class QueueItem:
    id: str
    created_at: float
    image_path: str
    caption: str
    alt_text: str
    scene: dict
    warnings: list[str]


def _root() -> Path:
    return Path(settings.approval_queue_dir)


def _pending_dir() -> Path:
    d = _root() / "pending"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _approved_dir() -> Path:
    d = _root() / "approved"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _rejected_dir() -> Path:
    d = _root() / "rejected"
    d.mkdir(parents=True, exist_ok=True)
    return d


def enqueue(
    image_path: Path,
    caption: str,
    alt_text: str,
    scene: dict,
    warnings: list[str] | None = None,
) -> QueueItem:
    item = QueueItem(
        id=uuid.uuid4().hex[:12],
        created_at=time.time(),
        image_path=str(image_path),
        caption=caption,
        alt_text=alt_text,
        scene=scene,
        warnings=warnings or [],
    )
    (_pending_dir() / f"{item.id}.json").write_text(json.dumps(asdict(item), indent=2))
    return item


def list_pending() -> list[QueueItem]:
    out: list[QueueItem] = []
    for p in sorted(_pending_dir().glob("*.json")):
        data = json.loads(p.read_text())
        out.append(QueueItem(**data))
    return out


def _find(id_prefix: str) -> Path:
    matches = list(_pending_dir().glob(f"{id_prefix}*.json"))
    if not matches:
        raise FileNotFoundError(f"no pending item matching {id_prefix!r}")
    if len(matches) > 1:
        raise ValueError(f"ambiguous id {id_prefix!r}: {[m.name for m in matches]}")
    return matches[0]


def approve(id_prefix: str) -> QueueItem:
    src = _find(id_prefix)
    data = json.loads(src.read_text())
    dest = _approved_dir() / src.name
    src.rename(dest)
    return QueueItem(**data)


def reject(id_prefix: str, delete_image: bool = True) -> QueueItem:
    src = _find(id_prefix)
    data = json.loads(src.read_text())
    if delete_image:
        try:
            Path(data["image_path"]).unlink()
        except OSError:
            pass
    dest = _rejected_dir() / src.name
    src.rename(dest)
    return QueueItem(**data)


def pop_approved() -> QueueItem | None:
    items = sorted(_approved_dir().glob("*.json"))
    if not items:
        return None
    src = items[0]
    data = json.loads(src.read_text())
    src.unlink()
    return QueueItem(**data)
