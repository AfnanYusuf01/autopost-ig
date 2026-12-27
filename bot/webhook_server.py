"""FastAPI server for temporary signed Reels MP4 hosting, Online 9:16 Video Player, Studio Dashboard, and Meta Webhook Auto-DM."""
import hashlib
import hmac
import html
import secrets
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Cookie, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from bot.config import load_config
from bot.db import StudioDB
from bot.skills.ig_manager import GraphApiDriver, get_ig_driver
from bot.skills.notifier import escape_html, send_telegram_push

cfg = load_config()
db = StudioDB(cfg.db_path)
app = FastAPI(title="IG Reels Studio — Growth Autopilot Server")


def _fmt_wib(ts: float | None) -> str:
    if not ts:
        return "-"
    return datetime.fromtimestamp(ts, ZoneInfo(cfg.timezone)).strftime("%d %b %Y %H:%M WIB")


def _check_dashboard_auth(key: str, header_key: str, cookie_key: str) -> bool:
    if not cfg.dashboard_token:
        return True
    candidate = key or header_key or cookie_key
    if not candidate:
        return False
    return secrets.compare_digest(candidate, cfg.dashboard_token)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "driver": cfg.ig_driver,
        "brand": cfg.brand_handle,
        "mode": cfg.auto_publish_mode,
        "jobs": len(db.list_jobs(100)),
        "cron_runs": len(db.list_cron_runs(10)),
    }


@app.get("/media/{token}.mp4")
def serve_temp_media(token: str):
    fpath = db.get_temp_media(token)
    if not fpath:
        raise HTTPException(status_code=404, detail="Media token expired or not found")
    p = Path(fpath)
    if not p.exists():
        raise HTTPException(status_code=404, detail="File missing")
    return FileResponse(str(p), media_type="video/mp4", filename=p.name)


@app.get("/media/{token}.jpg")
def serve_temp_cover(token: str):
    fpath = db.get_temp_media(token)
    if not fpath:
        raise HTTPException(status_code=404, detail="Cover token expired or not found")
    p = Path(fpath)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Cover file missing")
    return FileResponse(str(p), media_type="image/jpeg", filename=p.name)


@app.get("/watch/{token}", response_class=HTMLResponse)
def watch_online_video(token: str):
    fpath = db.get_temp_media(token)
    if not fpath or not Path(fpath).exists():
        return HTMLResponse(
            "<html><body style='background:#090d16;color:#f8fafc;font-family:sans-serif;padding:40px;text-align:center'>"
            "<h2>Link video sudah kedaluwarsa atau tidak ditemukan.</h2></body></html>",
            status_code=404,
        )
    job = db.get_job_by_preview_token(token) or {}
    dj = job.get("director") or {}
    topic = html.escape(str(job.get("topic") or "Preview Reels"))
    style = html.escape(str(job.get("style") or "-"))
    status = html.escape(str(job.get("status") or "-"))
    cat = "🔥 Repo GitHub Viral" if job.get("category") == "viral_repo" else "⚡ Breaking AI / Tech"
    caption = html.escape(str(job.get("caption") or dj.get("caption") or ""))
    kw = html.escape(str(dj.get("dmKeyword") or "-"))
    sched = html.escape(_fmt_wib(job.get("scheduled_at")))
    cover_tok = str(job.get("cover_token") or "")
    poster_attr = f'poster="/media/{html.escape(cover_tok)}.jpg"' if cover_tok else ""
    cover_btn = (
        f' <a class="btn" style="background:#334155" href="/media/{html.escape(cover_tok)}.jpg" download>🖼 Download Cover</a>'
        if cover_tok
        else ""
    )
    src_url = str(dj.get("sourceUrl") or "")
    src_link = f'<a href="{html.escape(src_url)}" target="_blank" rel="noopener" style="color:#38bdf8">{html.escape(src_url)}</a>' if src_url else "-"

    page = f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{topic} — {html.escape(cfg.brand_handle)}</title>
  <style>
    body {{ margin:0; background:#070b14; color:#e2e8f0; font-family:system-ui,-apple-system,sans-serif; padding:20px; }}
    .wrap {{ max-width:960px; margin:0 auto; display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:24px; align-items:start; }}
    .player-card {{ background:#0f172a; border:1px solid #1e293b; border-radius:18px; padding:12px; text-align:center; }}
    video {{ width:100%; max-width:380px; aspect-ratio:9/16; border-radius:12px; background:#000; }}
    .meta-card {{ background:#0f172a; border:1px solid #1e293b; border-radius:18px; padding:22px; }}
    .badge {{ display:inline-block; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:700; background:#1e293b; color:#fbbf24; margin-right:6px; }}
    .cap {{ white-space:pre-wrap; background:#070b14; border:1px solid #1e293b; border-radius:12px; padding:12px; font-size:14px; line-height:1.5; }}
    a.btn {{ display:inline-block; margin-top:14px; padding:10px 18px; background:#f97316; color:#fff; text-decoration:none; border-radius:10px; font-weight:700; font-size:14px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="player-card">
      <video src="/media/{html.escape(token)}.mp4" {poster_attr} controls playsinline preload="metadata"></video>
      <div><a class="btn" href="/media/{html.escape(token)}.mp4" download>⬇ Download MP4 (1080×1920)</a>{cover_btn}</div>
    </div>
    <div class="meta-card">
      <div style="margin-bottom:10px">
        <span class="badge">{html.escape(cfg.brand_handle)}</span>
        <span class="badge">{cat}</span>
        <span class="badge">{style}</span>
      </div>
      <h1 style="font-size:20px;margin:8px 0 14px;color:#fff">{topic}</h1>
      <p style="font-size:14px;margin:6px 0"><b>Status:</b> {status}</p>
      <p style="font-size:14px;margin:6px 0"><b>Jadwal Tayang:</b> {sched}</p>
      <p style="font-size:14px;margin:6px 0"><b>Keyword Auto-DM:</b> <code>{kw}</code></p>
      <p style="font-size:14px;margin:6px 0 14px"><b>Sumber Asli:</b> {src_link}</p>
      <div style="font-size:13px;font-weight:700;margin-bottom:6px;color:#94a3b8">Caption Siap Post:</div>
      <div class="cap">{caption}</div>
    </div>
  </div>
</body>
</html>"""
    return HTMLResponse(page)


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request,
    key: str = Query(""),
    studio_key: str = Cookie("", alias="studio_key"),
):
    header_key = request.headers.get("X-Studio-Key", "")
    if not _check_dashboard_auth(key, header_key, studio_key):
        return HTMLResponse(
            "<html><body style='background:#070b14;color:#f8fafc;font-family:sans-serif;padding:40px;text-align:center'>"
            "<h2>🔒 Dashboard Terkunci</h2><p>Gunakan link lengkap dengan parameter <code>?key=...</code> dari Briefing Telegram.</p></body></html>",
            status_code=401,
        )

    latest_ins = db.get_latest_insights() or {}
    ins_sum = latest_ins.get("summary") or {}
    deltas = db.get_account_deltas_24h()
    latest_res = db.get_latest_research()
    res_payload = (latest_res or {}).get("payload") or {}
    jobs = db.list_jobs(20)
    rules = db.list_dm_rules()
    lessons = db.list_growth_lessons(8)
    crons = db.list_cron_runs(16)

    job_rows = []
    for j in jobs:
        tok = j.get("preview_token") or ""
        ctok = j.get("cover_token") or ""
        thumb_img = (
            f'<img src="/media/{html.escape(ctok)}.jpg" style="width:42px;height:74px;object-fit:cover;border-radius:6px;border:1px solid #334155" />'
            if ctok
            else '<span class="sub">-</span>'
        )
        watch = f'<a href="/watch/{html.escape(tok)}" target="_blank">▶ Tonton</a>' if tok else "-"
        live = f'<a href="{html.escape(j["permalink"])}" target="_blank">🔗 Live</a>' if j.get("permalink") else "-"
        actions = ""
        if j["status"] in ("ready_scheduled", "scheduled", "rendered"):
            actions = (
                f'<button onclick="act({j["id"]}, \'publish\')" class="b-pub">Publish Now</button> '
                f'<button onclick="act({j["id"]}, \'skip\')" class="b-skip">Skip</button>'
            )
        job_rows.append(
            f"<tr><td>#{j['id']}</td><td>{thumb_img}</td><td>{html.escape(j['topic'])}</td><td><code>{html.escape(j['style'])}</code></td>"
            f"<td><span class='st'>{html.escape(j['status'])}</span></td><td>{html.escape(_fmt_wib(j.get('scheduled_at')))}</td>"
            f"<td>{watch} · {live}</td><td>{actions}</td></tr>"
        )

    rule_rows = "".join(
        f"<tr><td><code>{html.escape(r['keyword'])}</code></td><td>{r['hit_count']}</td><td>{html.escape(r['dm_text'][:90])}...</td></tr>"
        for r in rules
    ) or "<tr><td colspan='3'>Belum ada rule Auto-DM</td></tr>"

    lesson_items = "".join(
        f"<li>{html.escape(l['lesson_text'])}</li>" for l in lessons
    ) or "<li>Belum ada pelajaran tersimpan (terisi otomatis setiap 18:00 WIB)</li>"

    cron_rows = "".join(
        f"<tr><td><code>{html.escape(c['job_name'])}</code></td><td>{html.escape(c['status'])}</td>"
        f"<td>{html.escape(c['summary'])}</td><td>{html.escape(_fmt_wib(c['finished_at']))}</td></tr>"
        for c in crons
    ) or "<tr><td colspan='4'>Belum ada riwayat cron</td></tr>"

    repo_pitch = res_payload.get("mandatory_repo_pitch") or {}
    brk_pitch = res_payload.get("breaking_tech_pitch") or {}
    f_delta = deltas.get("followers_delta", 0)
    f_sign = f"+{f_delta}" if f_delta >= 0 else str(f_delta)

    page = f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Autopost IG Studio — {html.escape(cfg.brand_handle)}</title>
  <style>
    body {{ margin:0; background:#070b14; color:#e2e8f0; font-family:system-ui,-apple-system,sans-serif; padding:22px; }}
    .wrap {{ max-width:1180px; margin:0 auto; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:14px; margin:16px 0 22px; }}
    .card {{ background:#0f172a; border:1px solid #1e293b; border-radius:14px; padding:16px; }}
    .num {{ font-size:28px; font-weight:800; color:#fff; margin-top:4px; }}
    .sub {{ font-size:12px; color:#94a3b8; }}
    table {{ width:100%; border-collapse:collapse; font-size:13px; }}
    th,td {{ text-align:left; padding:10px 8px; border-bottom:1px solid #1e293b; vertical-align:top; }}
    th {{ color:#94a3b8; font-weight:600; }}
    a {{ color:#38bdf8; text-decoration:none; }}
    .st {{ background:#1e293b; padding:3px 8px; border-radius:6px; font-size:11px; }}
    button {{ border:none; border-radius:8px; padding:6px 10px; font-weight:700; cursor:pointer; font-size:12px; }}
    .b-pub {{ background:#f97316; color:#fff; }}
    .b-skip {{ background:#334155; color:#e2e8f0; }}
    code {{ color:#fbbf24; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1 style="margin:0 0 4px">🚀 IG Reels Growth Autopilot — {html.escape(cfg.brand_handle)}</h1>
    <div class="sub">Mode: <code>{html.escape(cfg.auto_publish_mode)}</code> · Jadwal WIB: 01:00 Riset/Render · 06:00 Briefing · :15 Hourly Eval & Auto-DM · 18:00 Report</div>

    <div class="grid">
      <div class="card"><div class="sub">Followers</div><div class="num">{int(ins_sum.get('followers') or 0)} <span style="font-size:14px;color:#34d399">({f_sign})</span></div></div>
      <div class="card"><div class="sub">Total Reels</div><div class="num">{int(ins_sum.get('media_count') or 0)}</div></div>
      <div class="card"><div class="sub">Auto-DM Hari Ini</div><div class="num">{db.count_handled_comments_today(cfg.timezone)}</div></div>
      <div class="card"><div class="sub">Slot Harian</div><div class="num">{cfg.daily_min_posts}–{cfg.daily_max_posts}</div></div>
    </div>

    <div class="card" style="margin-bottom:18px">
      <h3 style="margin:0 0 8px">🔍 Riset Terbaru ({html.escape(str((latest_res or {}).get('run_date') or '-'))})</h3>
      <p style="margin:4px 0"><b>🔥 Repo Wajib:</b> {html.escape(str(repo_pitch.get('title') or '-'))} <span class="sub">({html.escape(str(repo_pitch.get('source_url') or ''))})</span></p>
      <p style="margin:4px 0"><b>⚡ Breaking Tech:</b> {html.escape(str(brk_pitch.get('title') or '-'))} <span class="sub">(impact={html.escape(str(brk_pitch.get('impact_score') or '-'))})</span></p>
      <p class="sub" style="margin:6px 0 0">{html.escape(str(res_payload.get('strategy_note') or ''))}</p>
    </div>

    <div class="card" style="margin-bottom:18px;overflow-x:auto">
      <h3 style="margin:0 0 10px">🎬 Antrean & Riwayat Video</h3>
      <table><thead><tr><th>ID</th><th>Cover</th><th>Topik</th><th>Gaya</th><th>Status</th><th>Jadwal</th><th>Link</th><th>Aksi</th></tr></thead>
      <tbody>{''.join(job_rows) or "<tr><td colspan='8'>Belum ada job</td></tr>"}</tbody></table>
    </div>

    <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr))">
      <div class="card">
        <h3 style="margin:0 0 10px">🧠 Pelajaran Growth Evaluator</h3>
        <ul style="margin:0;padding-left:18px;font-size:13px;line-height:1.6">{lesson_items}</ul>
      </div>
      <div class="card" style="overflow-x:auto">
        <h3 style="margin:0 0 10px">📩 Auto-DM Keyword Rules</h3>
        <table><thead><tr><th>Keyword</th><th>Hits</th><th>DM</th></tr></thead><tbody>{rule_rows}</tbody></table>
      </div>
    </div>

    <div class="card" style="margin-top:18px;overflow-x:auto">
      <h3 style="margin:0 0 10px">⏱ Log Cron Terbaru</h3>
      <table><thead><tr><th>Job</th><th>Status</th><th>Ringkasan</th><th>Waktu</th></tr></thead><tbody>{cron_rows}</tbody></table>
    </div>
  </div>
  <script>
    async function act(id, action) {{
      if (!confirm(`Jalankan ${{action}} untuk job #${{id}}?`)) return;
      const res = await fetch(`/api/jobs/${{id}}/${{action}}`, {{ method: 'POST' }});
      const data = await res.json();
      alert(JSON.stringify(data));
      location.reload();
    }}
  </script>
</body>
</html>"""
    resp = HTMLResponse(page)
    if key and cfg.dashboard_token and secrets.compare_digest(key, cfg.dashboard_token):
        resp.set_cookie("studio_key", cfg.dashboard_token, httponly=True, samesite="lax", max_age=86400 * 30)
    return resp


@app.post("/api/jobs/{job_id}/publish")
def api_publish_job(job_id: int, request: Request, key: str = Query(""), studio_key: str = Cookie("", alias="studio_key")):
    if not _check_dashboard_auth(key, request.headers.get("X-Studio-Key", ""), studio_key):
        raise HTTPException(status_code=401, detail="Unauthorized")
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    mp4 = Path(job.get("mp4_path") or "")
    if not mp4.exists():
        raise HTTPException(status_code=400, detail="MP4 missing")
    drv = get_ig_driver(cfg, db)
    cpath = Path(job["cover_path"]) if job.get("cover_path") else None
    pub = drv.publish_reel(mp4, job.get("caption") or "", cover_path=cpath)
    mid = str(pub.get("media_id") or "")
    permalink = ""
    if isinstance(drv, GraphApiDriver) and mid:
        try:
            m_info = drv._req("GET", f"https://graph.facebook.com/v21.0/{mid}", {"fields": "permalink", "access_token": cfg.ig_access_token})
            permalink = str(m_info.get("permalink") or "")
        except Exception:
            pass
    db.update_job(job_id, status="published", ig_media_id=mid, permalink=permalink)
    send_telegram_push(cfg, f"🚀 <b>Publish Manual dari Dashboard!</b>\n<b>{escape_html(job['topic'])}</b>\n{permalink}")
    return JSONResponse({"ok": True, "media_id": mid, "permalink": permalink})


@app.post("/api/jobs/{job_id}/skip")
def api_skip_job(job_id: int, request: Request, key: str = Query(""), studio_key: str = Cookie("", alias="studio_key")):
    if not _check_dashboard_auth(key, request.headers.get("X-Studio-Key", ""), studio_key):
        raise HTTPException(status_code=401, detail="Unauthorized")
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    db.update_job(job_id, status="skipped", scheduled_at=None)
    return JSONResponse({"ok": True, "job_id": job_id, "status": "skipped"})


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
            if not comment_id or not text or db.is_comment_handled(comment_id):
                continue
            rule = db.match_dm_rule(text)
            if rule:
                try:
                    driver.reply_comment(comment_id, rule["reply_comment"])
                    driver.send_private_reply(comment_id, rule["dm_text"])
                    db.mark_comment_handled(comment_id, str(val.get("media", {}).get("id", "")), rule["keyword"])
                    handled += 1
                except Exception as exc:
                    print(f"[Auto-DM error] comment={comment_id}: {exc}")

    return {"ok": True, "handled": handled}
