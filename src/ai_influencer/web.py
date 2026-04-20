"""Mobile-friendly FastAPI approval UI.

Run with: `influencer web --host 0.0.0.0 --port 8000`
Protected by HTTP basic auth if WEB_PASSWORD is set.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from fastapi import Form

from . import db, dm_agent, inspiration, pipeline, queue_store
from .config import settings

app = FastAPI(title="AI Influencer approval")
security = HTTPBasic()


def _auth(creds: HTTPBasicCredentials = Depends(security)) -> str:
    if not settings.web_password:
        return "anonymous"
    ok_u = secrets.compare_digest(creds.username, settings.web_username)
    ok_p = secrets.compare_digest(creds.password, settings.web_password)
    if not (ok_u and ok_p):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return creds.username


TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8">
<title>AI Influencer — approval</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body { font-family: system-ui, sans-serif; background:#111; color:#eee; margin:0; padding:16px; }
h1 { font-size:18px; margin:0 0 16px; }
.card { background:#1b1b1b; border:1px solid #2a2a2a; border-radius:10px; padding:12px; margin-bottom:16px; }
img { max-width:100%; border-radius:8px; display:block; }
pre { white-space:pre-wrap; word-break:break-word; font-size:13px; color:#cfcfcf; }
.warn { color:#f4b73d; }
form { display:inline; }
button { font-size:16px; padding:10px 20px; border-radius:8px; border:0; margin-right:8px; cursor:pointer; }
.approve { background:#2ecc71; color:#000; }
.reject { background:#e74c3c; color:#fff; }
.muted { color:#888; font-size:12px; }
.toolbar { display:flex; gap:8px; margin-bottom:16px; }
a { color:#7fd1ff; }
</style></head><body>
<h1>Pending ({count})</h1>
<div class="toolbar">
  <a href="/history">history</a> · <a href="/state">state</a> · <a href="/inspiration">inspiration</a>
</div>
{cards}
{empty}
</body></html>"""

CARD = """<div class="card">
<img src="/image/{id}" alt="preview">
<p class="muted">{created} · id={id}</p>
{warnings}
<pre>{caption}</pre>
<form method="post" action="/approve/{id}"><button class="approve" type="submit">Approve</button></form>
<form method="post" action="/reject/{id}"><button class="reject" type="submit">Reject</button></form>
</div>"""


@app.get("/", response_class=HTMLResponse)
def index(_: str = Depends(_auth)) -> HTMLResponse:
    items = queue_store.list_pending()
    cards = []
    for it in items:
        import datetime as dt
        created = dt.datetime.fromtimestamp(it.created_at).strftime("%Y-%m-%d %H:%M")
        warn = (
            f'<p class="warn">⚠ warnings: {", ".join(it.warnings)}</p>'
            if it.warnings
            else ""
        )
        cards.append(
            CARD.format(
                id=it.id,
                created=created,
                caption=_escape(it.caption),
                warnings=warn,
            )
        )
    empty = "" if items else "<p class='muted'>queue empty.</p>"
    return HTMLResponse(
        TEMPLATE.format(count=len(items), cards="\n".join(cards), empty=empty)
    )


@app.get("/image/{id}")
def image(id: str, _: str = Depends(_auth)):
    items = queue_store.list_pending()
    for it in items:
        if it.id.startswith(id):
            p = Path(it.image_path)
            if p.exists():
                return FileResponse(p)
    raise HTTPException(404)


@app.post("/approve/{id}")
def approve(id: str, _: str = Depends(_auth)) -> RedirectResponse:
    queue_store.approve(id)
    # Publish right away so the operator sees one fewer pending.
    pipeline.drain_approved()
    return RedirectResponse("/", status_code=303)


@app.post("/reject/{id}")
def reject(id: str, _: str = Depends(_auth)) -> RedirectResponse:
    queue_store.reject(id)
    return RedirectResponse("/", status_code=303)


@app.get("/history", response_class=HTMLResponse)
def history(_: str = Depends(_auth)) -> HTMLResponse:
    rows = db.recent_posts(limit=30)
    lines = [
        f"<li>{_ts(r.ts)} · {_escape(r.location or '-')[:60]} · media={r.media_id or '-'}</li>"
        for r in rows
    ]
    body = "<ul>" + "".join(lines) + "</ul>" if rows else "<p>no posts yet.</p>"
    return HTMLResponse(
        TEMPLATE.format(
            count=len(rows), cards=body, empty=""
        ).replace("Pending", "History")
    )


@app.get("/inspiration", response_class=HTMLResponse)
def inspiration_page(_: str = Depends(_auth)) -> HTMLResponse:
    items = inspiration.list_all()
    rows = []
    for it in items:
        pat = it.pattern or {}
        rows.append(
            f"<div class='card'>"
            f"<p class='muted'>{_ts(it.added_at)} · id={it.id}</p>"
            f"<p><a href='{_escape(it.url)}' target='_blank'>{_escape(it.url[:80])}</a></p>"
            f"<p><b>{_escape(pat.get('scene_type',''))}</b> · {_escape(pat.get('mood',''))}</p>"
            f"<pre>{_escape(it.title[:200])}</pre>"
            f"<form method='post' action='/inspiration/delete/{it.id}'>"
            f"<button class='reject' type='submit'>Remove</button></form>"
            f"</div>"
        )
    form = (
        "<div class='card'>"
        "<form method='post' action='/inspiration/add'>"
        "<input name='url' placeholder='https://www.tiktok.com/@user/video/...' "
        "style='width:100%;padding:10px;font-size:16px;border-radius:6px;border:1px solid #333;background:#111;color:#eee'>"
        "<br><br><button class='approve' type='submit'>Add inspiration</button>"
        "</form></div>"
    )
    body = form + "".join(rows)
    return HTMLResponse(
        TEMPLATE.format(count=len(items), cards=body, empty="").replace(
            "Pending", "Inspiration"
        )
    )


@app.post("/inspiration/add")
def inspiration_add(url: str = Form(...), _: str = Depends(_auth)) -> RedirectResponse:
    inspiration.add(url)
    return RedirectResponse("/inspiration", status_code=303)


@app.post("/inspiration/delete/{id_}")
def inspiration_delete(id_: str, _: str = Depends(_auth)) -> RedirectResponse:
    inspiration.remove(id_)
    return RedirectResponse("/inspiration", status_code=303)


@app.post("/inspired-post")
def inspired_post(_: str = Depends(_auth)) -> RedirectResponse:
    """One-click: pick a random inspiration → mutate → generate → queue."""
    pipeline.run_inspired()
    return RedirectResponse("/", status_code=303)


@app.get("/state", response_class=HTMLResponse)
def state_view(_: str = Depends(_auth)) -> HTMLResponse:
    from . import state
    s = state.load()
    rows = [
        ("lora_url", s.lora_url or "—"),
        ("lora_trigger", s.lora_trigger or "—"),
        ("posts_24h", str(db.posts_in_last_24h())),
        ("last_media_id", s.last_media_id or "—"),
    ]
    body = "<ul>" + "".join(f"<li><b>{k}</b>: {_escape(v)}</li>" for k, v in rows) + "</ul>"
    return HTMLResponse(
        TEMPLATE.format(count=0, cards=body, empty="").replace("Pending", "State")
    )


def _escape(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _ts(t: float) -> str:
    import datetime as dt
    return dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")


# --- Meta Messenger Platform webhook for DM auto-responder -----------------

@app.get("/webhook/meta", response_class=PlainTextResponse)
def meta_verify(
    mode: str = Query(..., alias="hub.mode"),
    token: str = Query(..., alias="hub.verify_token"),
    challenge: str = Query(..., alias="hub.challenge"),
) -> str:
    """Meta calls this once during webhook subscription to verify us."""
    if mode == "subscribe" and token == settings.meta_webhook_verify_token:
        return challenge
    raise HTTPException(status_code=403, detail="verification failed")


def _verify_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Verify X-Hub-Signature-256 per Meta Messenger Platform docs."""
    if not signature_header or not settings.meta_app_secret:
        return False
    if not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(
        settings.meta_app_secret.encode(),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(signature_header.removeprefix("sha256="), expected)


@app.post("/webhook/meta")
async def meta_incoming(request: Request) -> dict:
    raw = await request.body()
    if not _verify_signature(raw, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=401, detail="bad signature")
    payload = await request.json()
    processed = 0
    for entry in payload.get("entry", []):
        for messaging in entry.get("messaging", []):
            msg = messaging.get("message") or {}
            text = (msg.get("text") or "").strip()
            sender = (messaging.get("sender") or {}).get("id")
            if not (text and sender):
                continue
            ctx = dm_agent.DmContext(
                sender_id=sender,
                text=text,
                persona_name=settings.character_name,
            )
            reply = dm_agent.generate_reply(ctx)
            if settings.dm_auto_reply:
                try:
                    dm_agent.send_dm(sender, reply)
                except Exception:
                    pass
            processed += 1
    return {"processed": processed}
