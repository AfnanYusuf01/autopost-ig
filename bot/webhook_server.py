"""FastAPI server for temporary signed Reels MP4 hosting, Online 9:16 Video Player, Studio Dashboard, and Meta Webhook Auto-DM."""
import hashlib
import hmac
import html
import re
import secrets
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Cookie, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from bot.bio_page import render_bio_hub_html
from bot.config import load_config
from bot.db import StudioDB
from bot.skills.ig_manager import GraphApiDriver, get_ig_driver
from bot.skills.notifier import escape_html, send_telegram_push

cfg = load_config()
db = StudioDB(cfg.db_path)
try:
    db.backfill_bio_resources(cfg.bio_covers_dir, seed_first_reel=True)
except Exception as _exc:
    print(f"[bio backfill warn] {_exc}")

app = FastAPI(title="IG Reels Studio — Growth Autopilot Server")

_COVER_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+\.(jpg|jpeg|png|webp)$")
_CONTACT_RATE_BUCKETS: dict[str, list[float]] = {}
_VALID_BIO_CATEGORIES = {"viral_repo", "breaking_tech", "bug_cve", "ai_tool", "dev_workflow"}


def _client_ip_hash(request: Request) -> str:
    xff = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    raw_ip = xff or (request.client.host if request.client else "unknown")
    return hashlib.sha256(raw_ip.encode("utf-8")).hexdigest()


def _check_contact_rate(ip_hash: str, limit: int = 3, window_sec: float = 600.0) -> bool:
    now = time.time()
    recent = [ts for ts in _CONTACT_RATE_BUCKETS.get(ip_hash, []) if (now - ts) < window_sec]
    if len(recent) >= limit:
        _CONTACT_RATE_BUCKETS[ip_hash] = recent
        return False
    recent.append(now)
    _CONTACT_RATE_BUCKETS[ip_hash] = recent
    return True


def _public_resource_dict(r: dict) -> dict:
    cover_fn = str(r.get("cover_filename") or "").strip()
    return {
        "id": int(r["id"]),
        "title": str(r.get("title") or ""),
        "summary": str(r.get("summary") or ""),
        "source_url": str(r.get("source_url") or ""),
        "source_domain": str(r.get("source_domain") or ""),
        "category": str(r.get("category") or "viral_repo"),
        "dm_keyword": str(r.get("dm_keyword") or ""),
        "hashtags": str(r.get("hashtags") or ""),
        "ig_permalink": str(r.get("ig_permalink") or ""),
        "cover_url": f"/bio-covers/{cover_fn}" if cover_fn else "",
        "is_pinned": bool(r.get("is_pinned")),
        "click_count": int(r.get("click_count") or 0),
        "published_at": r.get("published_at") or r.get("created_at"),
    }


@app.get("/", response_class=HTMLResponse)
def bio_hub_home():
    items = db.list_bio_resources(include_hidden=False, include_unpublished=False, limit=300)
    return HTMLResponse(render_bio_hub_html(cfg, items))


@app.get("/static/avatar.jpg")
def serve_avatar():
    avatar_path = cfg.root / "bot" / "assets" / "avatar.jpg"
    if not avatar_path.exists():
        raise HTTPException(status_code=404, detail="Avatar not found")
    return FileResponse(str(avatar_path), media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/bio-covers/{filename}")
def serve_bio_cover(filename: str):
    if not _COVER_NAME_RE.match(filename) or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    target = (cfg.bio_covers_dir / filename).resolve()
    base = cfg.bio_covers_dir.resolve()
    if base not in target.parents or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Cover not found")
    ext = target.suffix.lower()
    mtype = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(ext, "image/jpeg")
    return FileResponse(str(target), media_type=mtype, headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/resources")
def api_list_public_resources(
    q: str = Query(""),
    category: str = Query(""),
    limit: int = Query(100, ge=1, le=300),
):
    rows = db.list_bio_resources(
        include_hidden=False,
        include_unpublished=False,
        category=category,
        query=q,
        limit=limit,
    )
    return JSONResponse({"total": len(rows), "items": [_public_resource_dict(r) for r in rows]})


@app.get("/go/{res_id}")
def go_bio_resource(res_id: int):
    url = db.increment_bio_click(res_id)
    if not url:
        raise HTTPException(status_code=404, detail="Resource URL not found")
    return RedirectResponse(url, status_code=302)


@app.post("/api/contact")
async def api_contact_submit(request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Format data tidak valid.")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Format data tidak valid.")

    # Honeypot silently absorbs bots without sending Telegram alerts
    if str(body.get("company_site") or "").strip():
        return JSONResponse({"ok": True, "message": "Pesan berhasil dikirim!"})

    ip_hash = _client_ip_hash(request)
    if not _check_contact_rate(ip_hash):
        raise HTTPException(status_code=429, detail="Terlalu banyak pesan dalam waktu singkat. Coba lagi beberapa menit lagi ya.")

    name = str(body.get("name") or "").strip()
    contact_info = str(body.get("contact_info") or "").strip()
    category = str(body.get("category") or "Lainnya").strip()
    message = str(body.get("message") or "").strip()

    if not (2 <= len(name) <= 80):
        raise HTTPException(status_code=400, detail="Nama harus antara 2–80 karakter.")
    if not (3 <= len(contact_info) <= 120):
        raise HTTPException(status_code=400, detail="Kontak balasan harus antara 3–120 karakter.")
    if not (2 <= len(category) <= 60):
        category = "Lainnya"
    if not (5 <= len(message) <= 1200):
        raise HTTPException(status_code=400, detail="Pesan harus antara 5–1200 karakter.")

    tg_ok = False
    try:
        tg_text = (
            f"📬 <b>Pesan Baru dari Website Bio {escape_html(cfg.brand_handle)}</b>\n\n"
            f"👤 <b>Nama:</b> {escape_html(name)}\n"
            f"📞 <b>Kontak:</b> {escape_html(contact_info)}\n"
            f"🏷 <b>Keperluan:</b> {escape_html(category)}\n\n"
            f"💬 <b>Pesan:</b>\n{escape_html(message)}"
        )
        tg_ok = bool(send_telegram_push(cfg, tg_text))
    except Exception as exc:
        print(f"[contact tg warn] {exc}")

    db.save_contact_message(name=name, contact_info=contact_info, category=category, message=message, ip_hash=ip_hash, notified=tg_ok)
    return JSONResponse({"ok": True, "message": "Pesan berhasil dikirim! Aku akan segera menghubungi kamu."})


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
    bio_all = db.list_bio_resources(include_hidden=True, include_unpublished=True, limit=120)
    contact_msgs = db.list_contact_messages(20)
    bio_public_count = sum(1 for b in bio_all if b.get("is_published") and not b.get("is_hidden"))
    bio_url_btn = html.escape(cfg.bio_public_url or "/")

    bio_rows = []
    for b in bio_all:
        bid = int(b["id"])
        cfn = str(b.get("cover_filename") or "")
        bthumb = (
            f'<img src="/bio-covers/{html.escape(cfn)}" style="width:40px;height:40px;object-fit:cover;border-radius:8px;border:1px solid #334155" />'
            if cfn
            else '<span class="sub">-</span>'
        )
        st_label = "Hidden" if b.get("is_hidden") else ("Live" if b.get("is_published") else "Draft")
        pin_txt = "Unpin" if b.get("is_pinned") else "Pin"
        hide_txt = "Show" if b.get("is_hidden") else "Hide"
        pub_btn = (
            f'<button onclick="bioToggle({bid}, {{\'is_published\': true}})" class="b-pub">Publish</button> '
            if not b.get("is_published")
            else ""
        )
        b_edit_title = html.escape(str(b.get("title") or "").replace("'", "\\'"))
        src_dom = html.escape(str(b.get("source_domain") or "-"))
        src_href = html.escape(str(b.get("source_url") or "#"))
        bio_rows.append(
            f"<tr><td>#{bid}</td><td>{bthumb}</td>"
            f"<td><b>{'★ ' if b.get('is_pinned') else ''}{html.escape(str(b.get('title') or ''))}</b><br>"
            f"<a href='{src_href}' target='_blank' class='sub'>{src_dom}</a></td>"
            f"<td><code>{html.escape(str(b.get('dm_keyword') or '-'))}</code></td>"
            f"<td>{int(b.get('click_count') or 0)}</td>"
            f"<td><span class='st'>{st_label}</span></td>"
            f"<td style='white-space:nowrap'>"
            f"{pub_btn}"
            f"<button onclick=\"bioToggle({bid}, {{is_pinned: {str(not bool(b.get('is_pinned'))).lower()}}})\" class='b-skip'>{pin_txt}</button> "
            f"<button onclick=\"bioToggle({bid}, {{is_hidden: {str(not bool(b.get('is_hidden'))).lower()}}})\" class='b-skip'>{hide_txt}</button> "
            f"<button onclick=\"bioRename({bid}, '{b_edit_title}')\" class='b-skip'>Edit</button> "
            f"<button onclick=\"bioDelete({bid})\" style='background:#7f1d1d;color:#fecaca'>Hapus</button>"
            f"</td></tr>"
        )

    contact_rows = "".join(
        f"<tr><td>{html.escape(_fmt_wib(m.get('created_at')))}</td>"
        f"<td><b>{html.escape(str(m.get('name') or ''))}</b><br><span class='sub'>{html.escape(str(m.get('contact_info') or ''))}</span></td>"
        f"<td><span class='st'>{html.escape(str(m.get('category') or ''))}</span></td>"
        f"<td style='max-width:340px;white-space:pre-wrap'>{html.escape(str(m.get('message') or ''))}</td></tr>"
        for m in contact_msgs
    ) or "<tr><td colspan='4'>Belum ada pesan masuk dari form kontak.</td></tr>"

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
    <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
      <div>
        <h1 style="margin:0 0 4px">🚀 IG Reels Growth Autopilot — {html.escape(cfg.brand_handle)}</h1>
        <div class="sub">Mode: <code>{html.escape(cfg.auto_publish_mode)}</code> · Jadwal WIB: 01:00 Riset/Render · 06:00 Briefing · :15 Hourly Eval & Auto-DM · 18:00 Report</div>
      </div>
      <a href="{bio_url_btn}" target="_blank" style="background:#f97316;color:#fff;padding:10px 16px;border-radius:10px;font-weight:700;font-size:13px">🌐 Buka Website Bio ({bio_public_count} Live)</a>
    </div>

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
      <h3 style="margin:0 0 10px">🔗 Katalog Link Bio ({bio_public_count} Publik / {len(bio_all)} Total)</h3>
      <form id="bioAddForm" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin-bottom:14px">
        <input name="title" required placeholder="Judul sumber" style="background:#070b14;border:1px solid #334155;color:#fff;padding:8px;border-radius:8px">
        <input name="source_url" required placeholder="https://github.com/..." style="background:#070b14;border:1px solid #334155;color:#fff;padding:8px;border-radius:8px">
        <select name="category" style="background:#070b14;border:1px solid #334155;color:#fff;padding:8px;border-radius:8px">
          <option value="viral_repo">Repo GitHub</option>
          <option value="breaking_tech">Breaking AI</option>
          <option value="bug_cve">Bug & CVE</option>
          <option value="ai_tool">AI Tools</option>
          <option value="dev_workflow">Dev Tips</option>
        </select>
        <input name="dm_keyword" placeholder="Keyword komen (opsional)" style="background:#070b14;border:1px solid #334155;color:#fff;padding:8px;border-radius:8px">
        <input name="ig_permalink" placeholder="Link Reel IG (opsional)" style="background:#070b14;border:1px solid #334155;color:#fff;padding:8px;border-radius:8px">
        <input name="summary" placeholder="Ringkasan singkat (opsional)" style="background:#070b14;border:1px solid #334155;color:#fff;padding:8px;border-radius:8px">
        <button type="submit" class="b-pub" style="padding:8px 12px">+ Tambah Sumber</button>
      </form>
      <table><thead><tr><th>ID</th><th>Cover</th><th>Judul & Sumber</th><th>Keyword</th><th>Klik</th><th>Status</th><th>Aksi</th></tr></thead>
      <tbody>{''.join(bio_rows) or "<tr><td colspan='7'>Belum ada resource bio</td></tr>"}</tbody></table>
    </div>

    <div class="card" style="margin-top:18px;overflow-x:auto">
      <h3 style="margin:0 0 10px">📬 Pesan Masuk (Form Kontak Website Bio)</h3>
      <table><thead><tr><th>Waktu</th><th>Pengirim</th><th>Keperluan</th><th>Pesan</th></tr></thead>
      <tbody>{contact_rows}</tbody></table>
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
    async function bioToggle(id, body) {{
      const res = await fetch(`/api/bio/resources/${{id}}`, {{
        method: 'PATCH',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(body),
      }});
      if (!res.ok) {{ alert('Gagal update: ' + (await res.text())); return; }}
      location.reload();
    }}
    async function bioRename(id, currentTitle) {{
      const next = prompt('Edit judul sumber:', currentTitle);
      if (next === null || !next.trim()) return;
      await bioToggle(id, {{ title: next.trim() }});
    }}
    async function bioDelete(id) {{
      if (!confirm(`Hapus sumber bio #${{id}}?`)) return;
      const res = await fetch(`/api/bio/resources/${{id}}`, {{ method: 'DELETE' }});
      if (!res.ok) {{ alert('Gagal hapus: ' + (await res.text())); return; }}
      location.reload();
    }}
    document.getElementById('bioAddForm')?.addEventListener('submit', async (e) => {{
      e.preventDefault();
      const f = e.target;
      const payload = {{
        title: f.title.value.trim(),
        source_url: f.source_url.value.trim(),
        category: f.category.value,
        dm_keyword: f.dm_keyword.value.trim(),
        ig_permalink: f.ig_permalink.value.trim(),
        summary: f.summary.value.trim(),
      }};
      const res = await fetch('/api/bio/resources', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(payload),
      }});
      if (!res.ok) {{ alert('Gagal tambah: ' + (await res.text())); return; }}
      location.reload();
    }});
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
    full_job = db.get_job(job_id)
    if full_job:
        try:
            db.upsert_bio_resource_from_job(full_job, cfg.bio_covers_dir, is_published=True)
        except Exception:
            pass
    send_telegram_push(cfg, f"🚀 <b>Publish Manual dari Dashboard!</b>\n<b>{escape_html(job['topic'])}</b>\n{permalink}")
    return JSONResponse({"ok": True, "media_id": mid, "permalink": permalink})


@app.post("/api/bio/resources")
async def api_create_bio_resource(request: Request, key: str = Query(""), studio_key: str = Cookie("", alias="studio_key")):
    if not _check_dashboard_auth(key, request.headers.get("X-Studio-Key", ""), studio_key):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    title = str(body.get("title") or "").strip()
    source_url = str(body.get("source_url") or "").strip()
    category = str(body.get("category") or "viral_repo").strip()
    if category not in _VALID_BIO_CATEGORIES:
        category = "viral_repo"
    if not title:
        raise HTTPException(status_code=400, detail="title is required")
    if not source_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="source_url must start with http:// or https://")
    res_id = db.create_manual_bio_resource(
        title=title,
        source_url=source_url,
        category=category,
        summary=str(body.get("summary") or "").strip(),
        dm_keyword=str(body.get("dm_keyword") or "").strip(),
        hashtags=str(body.get("hashtags") or "").strip(),
        ig_permalink=str(body.get("ig_permalink") or "").strip(),
        is_pinned=bool(body.get("is_pinned", False)),
        is_published=bool(body.get("is_published", True)),
    )
    return JSONResponse({"ok": True, "id": res_id, "item": db.get_bio_resource(res_id)})


@app.patch("/api/bio/resources/{res_id}")
async def api_update_bio_resource(res_id: int, request: Request, key: str = Query(""), studio_key: str = Cookie("", alias="studio_key")):
    if not _check_dashboard_auth(key, request.headers.get("X-Studio-Key", ""), studio_key):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Invalid payload")
    if "source_url" in body and body["source_url"] and not str(body["source_url"]).startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="source_url must start with http:// or https://")
    if "category" in body and body["category"] not in _VALID_BIO_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category")
    ok = db.update_bio_resource(res_id, **body)
    if not ok:
        raise HTTPException(status_code=404, detail="Resource not found")
    return JSONResponse({"ok": True, "item": db.get_bio_resource(res_id)})


@app.delete("/api/bio/resources/{res_id}")
def api_delete_bio_resource(res_id: int, request: Request, key: str = Query(""), studio_key: str = Cookie("", alias="studio_key")):
    if not _check_dashboard_auth(key, request.headers.get("X-Studio-Key", ""), studio_key):
        raise HTTPException(status_code=401, detail="Unauthorized")
    ok = db.delete_bio_resource(res_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Resource not found")
    return JSONResponse({"ok": True, "deleted_id": res_id})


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
