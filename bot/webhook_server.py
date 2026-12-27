"""FastAPI server for temporary signed Reels MP4 hosting + Official Meta Instagram Webhook Auto-DM."""
import hashlib
import hmac
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse

from bot.config import load_config
from bot.db import StudioDB
from bot.skills.ig_manager import get_ig_driver

cfg = load_config()
db = StudioDB(cfg.db_path)
app = FastAPI(title="IG Reels Studio Webhook & Media Server")


@app.get("/health")
def health():
    return {"status": "ok", "driver": cfg.ig_driver, "brand": cfg.brand_handle, "jobs": len(db.list_jobs(100))}


@app.get("/media/{token}.mp4")
def serve_temp_media(token: str):
    fpath = db.get_temp_media(token)
    if not fpath:
        raise HTTPException(status_code=404, detail="Media token expired or not found")
    p = Path(fpath)
    if not p.exists():
        raise HTTPException(status_code=404, detail="File missing")
    return FileResponse(str(p), media_type="video/mp4", filename=p.name)


@app.get("/webhook/instagram")
def verify_webhook(
    hub_mode: str = Query("", alias="hub.mode"),
    hub_verify_token: str = Query("", alias="hub.verify_token"),
    hub_challenge: str = Query("", alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_verify_token == cfg.meta_webhook_verify_token:
        return PlainTextResponse(hub_challenge)
    raise HTTPException(status_code=403, detail="Invalid verify token")


@app.post("/webhook/instagram")
async def instagram_webhook(request: Request):
    raw_body = await request.body()
    # Optional HMAC signature verification when META_APP_SECRET is configured
    if cfg.meta_app_secret:
        sig = request.headers.get("X-Hub-Signature-256", "")
        expected = "sha256=" + hmac.new(cfg.meta_app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if sig and not hmac.compare_digest(sig, expected):
            raise HTTPException(status_code=403, detail="Invalid signature")

    payload = await request.json()
    driver = get_ig_driver(cfg, db)
    handled = 0

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "comments":
                continue
            val = change.get("value", {})
            comment_id = str(val.get("id", ""))
            text = str(val.get("text", ""))
            if not comment_id or not text:
                continue
            rule = db.match_dm_rule(text)
            if rule:
                try:
                    driver.reply_comment(comment_id, rule["reply_comment"])
                    driver.send_private_reply(comment_id, rule["dm_text"])
                    handled += 1
                except Exception as exc:
                    print(f"[Auto-DM error] comment={comment_id}: {exc}")

    return {"ok": True, "handled": handled}
