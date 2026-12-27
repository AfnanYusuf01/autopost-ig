"""
Skill 5: Autonomous 90-Day Growth Evaluator & Cron Orchestrator
Runs 4 scheduled loops in WIB (`Asia/Jakarta`):
- cron-nightly (01:00 WIB): Deep multi-source research -> mandatory viral GitHub repo (+ optional breaking tech) -> render -> QA -> preview token -> schedule prime-time slots
- cron-morning (06:00 WIB): Refresh online player TTL & push Telegram briefing with clickable /watch/{token} video link(s) + Dashboard link
- cron-hourly (:15 every hour): Auto-publish due Reels + Auto-DM comment polling + IG metrics snapshot + Breaking Radar
- cron-evening (18:00 WIB): Daily executive report to Telegram + `agy` 90-day strategist lessons saved to SQLite for tonight's 01:00 WIB run
"""
import json
import secrets
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from bot.config import Config
from bot.db import StudioDB
from bot.skills.agy_client import call_agy_text, parse_json_loose
from bot.skills.copywriter import generate_director_job
from bot.skills.ig_manager import GraphApiDriver, get_ig_driver
from bot.skills.notifier import escape_html, send_telegram_push
from bot.skills.research import fetch_cisa_kev, fetch_hacker_news_top, run_deep_daily_research
from bot.skills.video_producer import produce_video

PREVIEW_TTL_SEC = 72 * 3600.0  # 3 days so morning preview links stay alive


def _now_wib(cfg: Config) -> datetime:
    return datetime.now(ZoneInfo(cfg.timezone))


def _parse_slot_ts(date_str: str, hhmm: str, tz_name: str) -> float:
    tz = ZoneInfo(tz_name)
    y, m, d = [int(x) for x in date_str.split("-")]
    hh, mm = [int(x) for x in hhmm.strip().split(":")]
    return datetime(y, m, d, hh, mm, 0, tzinfo=tz).timestamp()


def _format_wib(ts: float | None, tz_name: str) -> str:
    if not ts:
        return "-"
    return datetime.fromtimestamp(ts, ZoneInfo(tz_name)).strftime("%d %b %H:%M WIB")


def _build_full_caption(dj: dict[str, Any]) -> str:
    cap = (dj.get("caption") or "").strip()
    tags = " ".join(dj.get("hashtags") or [])
    return f"{cap}\n\n{tags}".strip()[:2200]


def _dashboard_url(cfg: Config) -> str:
    if not cfg.public_base_url:
        return ""
    if cfg.dashboard_token:
        return f"{cfg.public_base_url}/dashboard?key={cfg.dashboard_token}"
    return f"{cfg.public_base_url}/dashboard"


def _update_growth_memory(cfg: Config, db: StudioDB, insights: dict[str, Any]) -> dict[str, Any]:
    mem_path = cfg.data_dir / "growth_memory.json"
    posts = insights.get("recent_posts") or []
    jobs = db.list_jobs(60)
    media_to_meta = {
        str(j["ig_media_id"]): {"style": j["style"], "category": j.get("category", "viral_repo")}
        for j in jobs
        if j.get("ig_media_id")
    }
    by_style: dict[str, dict[str, float]] = {}
    by_cat: dict[str, dict[str, float]] = {}
    for p in posts:
        mid = str(p.get("id", ""))
        eng = float(p.get("like_count") or 0) + float(p.get("comments_count") or 0) * 3.0
        meta = media_to_meta.get(mid, {"style": "unknown", "category": "unknown"})
        for bucket, key in ((by_style, meta["style"]), (by_cat, meta["category"])):
            rec = bucket.setdefault(key, {"count": 0, "eng_sum": 0.0})
            rec["count"] += 1
            rec["eng_sum"] += eng

    style_avg = {k: round(v["eng_sum"] / max(1, v["count"]), 2) for k, v in by_style.items()}
    cat_avg = {k: round(v["eng_sum"] / max(1, v["count"]), 2) for k, v in by_cat.items()}

    mem = {
        "updated_at": _now_wib(cfg).isoformat(),
        "brand_handle": cfg.brand_handle,
        "followers": int(insights.get("followers") or 0),
        "media_count": int(insights.get("media_count") or 0),
        "style_engagement_avg": style_avg,
        "category_engagement_avg": cat_avg,
        "top_lessons": [l["lesson_text"] for l in db.list_growth_lessons(6)],
    }
    mem_path.write_text(json.dumps(mem, ensure_ascii=False, indent=2), encoding="utf-8")
    return mem


def _render_and_schedule_pitch(
    cfg: Config,
    db: StudioDB,
    pitch: dict[str, Any],
    slot_ts: float,
    today_str: str,
    slot_idx: int,
    lessons: list[str],
) -> dict[str, Any]:
    avoid_style = db.get_last_job_style()
    dj = generate_director_job(
        cfg,
        topic=pitch["title"],
        verified_facts=pitch.get("verified_facts") or [],
        preferred_style=pitch.get("recommended_style", "auto"),
        scene_count=7,
        category=pitch.get("category", "viral_repo"),
        source_url=pitch.get("source_url", ""),
        growth_lessons=lessons,
        avoid_style=avoid_style,
    )
    full_caption = _build_full_caption(dj)
    job_id = db.create_job(
        topic=dj["topic"],
        style=dj["style"],
        director=dj,
        caption=full_caption,
        status="rendering",
        category=pitch.get("category", "viral_repo"),
        notes=f"Auto-selected via 01:00 WIB research (impact={pitch.get('impact_score', 0)})",
    )

    out_name = f"daily_{today_str.replace('-', '')}_s{slot_idx}_{job_id}.mp4"
    res = produce_video(cfg, dj, output_name=out_name)

    token = secrets.token_urlsafe(18)
    db.register_temp_media(token, res["mp4_path"], ttl_sec=PREVIEW_TTL_SEC)
    db.upsert_dm_rule(
        dj["dmKeyword"],
        dj["dmReplyText"],
        reply_comment="Cek DM ya, info & link lengkapnya sudah aku kirim! 📩",
    )
    status = "ready_scheduled" if cfg.auto_publish_mode == "auto" else "rendered"
    db.update_job(
        job_id,
        status=status,
        mp4_path=res["mp4_path"],
        preview_token=token,
        scheduled_at=slot_ts if cfg.auto_publish_mode == "auto" else None,
        notes=f"QA ok={res.get('qa_ok')} | {res.get('duration_s')}s | {res.get('size_mb')}MB | vol={res.get('mean_volume_db')}dB",
    )
    return {
        "job_id": job_id,
        "topic": dj["topic"],
        "category": pitch.get("category", "viral_repo"),
        "style": dj["style"],
        "status": status,
        "scheduled_at": slot_ts,
        "preview_token": token,
        "dm_keyword": dj["dmKeyword"],
        "qa_ok": res.get("qa_ok"),
        "duration_s": res.get("duration_s"),
        "size_mb": res.get("size_mb"),
        "mean_volume_db": res.get("mean_volume_db"),
    }


def run_cron_nightly(cfg: Config, db: StudioDB) -> dict[str, Any]:
    """01:00 WIB: Deep research -> generate & render 1–2 Reels -> QA -> schedule prime-time slots."""
    started = time.time()
    today_str = _now_wib(cfg).strftime("%Y-%m-%d")
    slot_times = [s.strip() for s in cfg.publish_slots_wib.split(",") if ":" in s] or ["12:00", "19:00"]
    lessons = [l["lesson_text"] for l in db.list_growth_lessons(6)]

    try:
        slate = run_deep_daily_research(cfg, db)
        selected: list[dict[str, Any]] = [slate["mandatory_repo_pitch"]]
        breaking = slate.get("breaking_tech_pitch")
        if cfg.daily_max_posts >= 2 and breaking:
            if cfg.daily_min_posts >= 2 or int(breaking.get("impact_score", 0)) >= 80:
                selected.append(breaking)

        created_jobs: list[dict[str, Any]] = []
        errors: list[str] = []
        for idx, pitch in enumerate(selected[: cfg.daily_max_posts], start=1):
            hhmm = slot_times[min(idx - 1, len(slot_times) - 1)]
            slot_ts = _parse_slot_ts(today_str, hhmm, cfg.timezone)
            # If nightly fallback runs after slot time already passed, push +15 min from now
            if slot_ts < time.time() + 300:
                slot_ts = time.time() + (900 if idx == 1 else 7200)
            try:
                created_jobs.append(_render_and_schedule_pitch(cfg, db, pitch, slot_ts, today_str, idx, lessons))
            except Exception as exc:
                errors.append(f"slot {idx} ({pitch.get('title', '')}): {str(exc)[:220]}")

        status = "ok" if created_jobs and not errors else ("partial" if created_jobs else "error")
        summary = f"Rendered {len(created_jobs)}/{len(selected)} Reel(s) for {today_str}" + (f" | {len(errors)} err" if errors else "")
        detail = {"date": today_str, "sources": slate.get("source_summary"), "jobs": created_jobs, "errors": errors, "strategy": slate.get("strategy_note")}
        db.record_cron_run("cron-nightly", status, summary, detail, started, time.time())
        if not created_jobs:
            send_telegram_push(cfg, f"⚠️ <b>Nightly Cron Gagal ({escape_html(today_str)})</b>\n{escape_html('; '.join(errors))}")
        return {"status": status, "summary": summary, **detail}
    except Exception as exc:
        err = str(exc)[:300]
        db.record_cron_run("cron-nightly", "error", err, {"date": today_str}, started, time.time())
        send_telegram_push(cfg, f"⚠️ <b>Nightly Cron Error ({escape_html(today_str)})</b>\n<code>{escape_html(err)}</code>")
        raise


def run_cron_morning(cfg: Config, db: StudioDB) -> dict[str, Any]:
    """06:00 WIB: Ensure today's videos are ready and send Telegram briefing with clickable online links."""
    started = time.time()
    today_str = _now_wib(cfg).strftime("%Y-%m-%d")
    jobs = db.list_ready_jobs_for_date(today_str, cfg.timezone)
    unpublished = [j for j in jobs if j["status"] in ("ready_scheduled", "scheduled", "rendered")]

    fallback_used = False
    if not unpublished and not [j for j in jobs if j["status"] == "published"]:
        fallback_used = True
        try:
            run_cron_nightly(cfg, db)
            jobs = db.list_ready_jobs_for_date(today_str, cfg.timezone)
            unpublished = [j for j in jobs if j["status"] in ("ready_scheduled", "scheduled", "rendered")]
        except Exception as exc:
            msg = f"⚠️ <b>Morning Briefing ({escape_html(today_str)})</b>\nBelum ada video siap dan fallback gagal:\n<code>{escape_html(str(exc)[:240])}</code>"
            send_telegram_push(cfg, msg)
            db.record_cron_run("cron-morning", "error", f"fallback failed: {exc}", {}, started, time.time())
            return {"status": "error", "summary": str(exc)}

    latest_res = db.get_latest_research()
    strat = (latest_res or {}).get("payload", {}).get("strategy_note", "")

    lines = [
        f"🌅 <b>Briefing Pagi {escape_html(cfg.brand_handle)} — {escape_html(today_str)}</b>",
        f"Mode tayang: <code>{escape_html(cfg.auto_publish_mode)}</code>" + (" (fallback render baru)" if fallback_used else ""),
        "",
    ]
    for idx, j in enumerate(unpublished, start=1):
        tok = j.get("preview_token") or ""
        if tok and j.get("mp4_path") and Path(j["mp4_path"]).exists():
            db.register_temp_media(tok, j["mp4_path"], ttl_sec=PREVIEW_TTL_SEC)
        dj = j.get("director") or {}
        cat_label = "🔥 Repo GitHub Viral" if j.get("category") == "viral_repo" else "⚡ Breaking AI / Tech"
        watch_url = f"{cfg.public_base_url}/watch/{tok}" if (cfg.public_base_url and tok) else "(PUBLIC_BASE_URL belum diset)"
        mp4_url = f"{cfg.public_base_url}/media/{tok}.mp4" if (cfg.public_base_url and tok) else ""
        lines.extend(
            [
                f"<b>{idx}. {escape_html(j['topic'])}</b>",
                f"   • Kategori: {cat_label} | Gaya: <code>{escape_html(j['style'])}</code>",
                f"   • Jadwal: <b>{escape_html(_format_wib(j.get('scheduled_at'), cfg.timezone))}</b>",
                f"   • Keyword DM: <code>{escape_html(dj.get('dmKeyword', '-'))}</code>",
                f"   • Preview Online: {watch_url}",
            ]
        )
        if mp4_url:
            lines.append(f"   • Direct MP4: {mp4_url}")
        lines.append("")

    if strat:
        lines.append(f"<i>Strategi hari ini:</i> {escape_html(strat)}")
    dash = _dashboard_url(cfg)
    if dash:
        lines.extend(["", f"🎛 <b>Dashboard (Publish / Skip / Stats):</b>\n{dash}"])

    send_res = send_telegram_push(cfg, "\n".join(lines), disable_web_page_preview=False)
    summary = f"Sent morning briefing ({len(unpublished)} ready video(s), ok={send_res.get('ok')})"
    db.record_cron_run("cron-morning", "ok" if send_res.get("ok") else "warning", summary, {"count": len(unpublished), "fallback": fallback_used}, started, time.time())
    return {"status": "ok", "summary": summary, "ready_count": len(unpublished), "telegram": send_res}


def run_cron_hourly(cfg: Config, db: StudioDB) -> dict[str, Any]:
    """Every hour (:15 WIB): publish due Reels, poll Auto-DM comments, snapshot metrics, breaking radar."""
    started = time.time()
    now_dt = _now_wib(cfg)
    published: list[dict[str, Any]] = []
    dms_sent = 0
    snapshots = 0
    breaking_alerts: list[str] = []
    errors: list[str] = []

    drv = get_ig_driver(cfg, db)

    # 1) Auto-publish due scheduled Reels
    if cfg.auto_publish_mode == "auto":
        for job in db.get_due_scheduled_jobs():
            mp4 = Path(job.get("mp4_path") or "")
            if not mp4.exists():
                db.update_job(job["id"], status="error", notes="MP4 file missing at publish time")
                errors.append(f"job {job['id']}: MP4 missing")
                continue
            try:
                pub = drv.publish_reel(mp4, job.get("caption") or "")
                mid = str(pub.get("media_id") or "")
                permalink = ""
                if isinstance(drv, GraphApiDriver) and mid:
                    try:
                        m_info = drv._req(
                            "GET",
                            f"https://graph.facebook.com/v21.0/{mid}",
                            {"fields": "permalink", "access_token": cfg.ig_access_token},
                        )
                        permalink = str(m_info.get("permalink") or "")
                    except Exception:
                        pass
                db.update_job(job["id"], status="published", ig_media_id=mid, permalink=permalink)
                published.append({"job_id": job["id"], "media_id": mid, "permalink": permalink, "topic": job["topic"]})
                send_telegram_push(
                    cfg,
                    f"🚀 <b>Reel Tayang Otomatis!</b>\n"
                    f"<b>{escape_html(job['topic'])}</b>\n"
                    f"Akun: <code>{escape_html(cfg.brand_handle)}</code>\n"
                    f"Media ID: <code>{escape_html(mid)}</code>\n"
                    + (f"Link: {permalink}" if permalink else ""),
                )
            except Exception as exc:
                err_txt = str(exc)[:240]
                db.update_job(job["id"], status="error", notes=f"publish failed: {err_txt}")
                errors.append(f"publish job {job['id']}: {err_txt}")
                send_telegram_push(cfg, f"⚠️ <b>Auto-Publish Gagal (Job #{job['id']})</b>\n<code>{escape_html(err_txt)}</code>")

    # 2) Insights snapshot + memory update
    insights: dict[str, Any] = {}
    try:
        insights = drv.get_insights()
        followers = int(insights.get("followers") or 0)
        for p in insights.get("recent_posts") or []:
            mid = str(p.get("id") or "")
            if not mid:
                continue
            ins = p.get("insights") or {}
            db.save_post_snapshot(
                media_id=mid,
                followers=followers,
                likes=int(p.get("like_count") or 0),
                comments=int(p.get("comments_count") or 0),
                views=ins.get("views") if ins.get("available") else None,
                reach=ins.get("reach") if ins.get("available") else None,
                saved=ins.get("saved") if ins.get("available") else None,
                shares=ins.get("shares") if ins.get("available") else None,
                permalink=str(p.get("permalink") or ""),
                caption_preview=str(p.get("caption") or ""),
            )
            snapshots += 1
        _update_growth_memory(cfg, db, insights)
    except Exception as exc:
        errors.append(f"insights: {str(exc)[:180]}")

    # 3) Auto-DM comment polling (reliable even without Meta App Review webhooks)
    if cfg.auto_dm_poll_enabled and isinstance(drv, GraphApiDriver) and insights.get("recent_posts"):
        brand_lower = cfg.brand_handle.lstrip("@").lower()
        for p in (insights.get("recent_posts") or [])[:5]:
            mid = str(p.get("id") or "")
            if not mid:
                continue
            try:
                comments = drv.fetch_media_comments(mid, limit=25)
            except Exception as exc:
                errors.append(f"comments {mid}: {str(exc)[:120]}")
                continue
            for cm in comments:
                cid = str(cm.get("id") or "")
                txt = str(cm.get("text") or "")
                uname = str(cm.get("username") or "").lower()
                if not cid or not txt or uname == brand_lower or db.is_comment_handled(cid):
                    continue
                if db.count_recent_dms(3600.0) >= cfg.ig_max_dms_per_hour:
                    break
                rule = db.match_dm_rule(txt)
                if not rule:
                    db.mark_comment_handled(cid, mid, "")
                    continue
                try:
                    drv.reply_comment(cid, rule["reply_comment"])
                    drv.send_private_reply(cid, rule["dm_text"])
                    db.mark_comment_handled(cid, mid, rule["keyword"])
                    dms_sent += 1
                except Exception as exc:
                    errors.append(f"auto-dm {cid}: {str(exc)[:120]}")
                    db.mark_comment_handled(cid, mid, f"ERR:{rule['keyword']}")

    # 4) Breaking Radar during daytime (08:00–21:00 WIB)
    if 8 <= now_dt.hour <= 21:
        try:
            hn_hot = [h for h in fetch_hacker_news_top(8) if int(h.get("score") or 0) >= 650]
            if hn_hot:
                top = hn_hot[0]
                breaking_alerts.append(f"HN {top['score']}: {top['title'][:100]}")
        except Exception:
            pass

    status = "ok" if not errors else "warning"
    summary = f"pub={len(published)} | snap={snapshots} | dm={dms_sent} | err={len(errors)}"
    detail = {"published": published, "snapshots": snapshots, "dms_sent": dms_sent, "breaking": breaking_alerts, "errors": errors}
    db.record_cron_run("cron-hourly", status, summary, detail, started, time.time())
    return {"status": status, "summary": summary, **detail}


def run_cron_evening(cfg: Config, db: StudioDB) -> dict[str, Any]:
    """18:00 WIB: Pull live stats + 24h deltas -> `agy` 90-day strategist review -> save lessons -> push Telegram report."""
    started = time.time()
    today_str = _now_wib(cfg).strftime("%Y-%m-%d")
    drv = get_ig_driver(cfg, db)

    insights = drv.get_insights()
    followers = int(insights.get("followers") or 0)
    media_count = int(insights.get("media_count") or 0)
    recent_posts = insights.get("recent_posts") or []
    insights_ok = bool(insights.get("insights_available"))

    # Save an evening snapshot too
    for p in recent_posts:
        mid = str(p.get("id") or "")
        if not mid:
            continue
        ins = p.get("insights") or {}
        db.save_post_snapshot(
            media_id=mid,
            followers=followers,
            likes=int(p.get("like_count") or 0),
            comments=int(p.get("comments_count") or 0),
            views=ins.get("views") if ins.get("available") else None,
            reach=ins.get("reach") if ins.get("available") else None,
            saved=ins.get("saved") if ins.get("available") else None,
            shares=ins.get("shares") if ins.get("available") else None,
            permalink=str(p.get("permalink") or ""),
            caption_preview=str(p.get("caption") or ""),
        )

    deltas = db.get_account_deltas_24h()
    dms_today = db.count_handled_comments_today(cfg.timezone)
    mem = _update_growth_memory(cfg, db, insights)

    # Calculate 90-day phase from oldest post or today
    days_active = 1
    if recent_posts:
        try:
            oldest = min(str(p.get("timestamp", ""))[:10] for p in recent_posts if p.get("timestamp"))
            if oldest:
                d0 = datetime.strptime(oldest, "%Y-%m-%d").date()
                d_now = _now_wib(cfg).date()
                days_active = max(1, (d_now - d0).days + 1)
        except Exception:
            pass
    phase = "Fase 1: Kalibrasi & Hook Test (Hari 1–30)" if days_active <= 30 else ("Fase 2: Scale Format Pemenang (Hari 31–60)" if days_active <= 60 else "Fase 3: Otoritas & Viral Loop (Hari 61–90)")

    # Ask `agy` for executive evaluation & 2 concrete lessons for tonight's 01:00 WIB cron
    eval_context = {
        "date": today_str,
        "day_of_90": days_active,
        "phase": phase,
        "followers": followers,
        "followers_delta_24h": deltas.get("followers_delta", 0),
        "media_count": media_count,
        "dms_sent_today": dms_today,
        "insights_api_available": insights_ok,
        "recent_posts": [
            {
                "id": p.get("id"),
                "likes": p.get("like_count", 0),
                "comments": p.get("comments_count", 0),
                "views": (p.get("insights") or {}).get("views"),
                "reach": (p.get("insights") or {}).get("reach"),
                "permalink": p.get("permalink", ""),
                "caption_head": str(p.get("caption") or "")[:90],
                "delta_24h": deltas.get("per_media", {}).get(str(p.get("id")), {}),
            }
            for p in recent_posts[:6]
        ],
        "memory": mem,
    }

    analysis_summary = "Evaluasi berjalan baik; pertahankan konsistensi 1–2 Reels/hari."
    lessons_new: list[str] = []
    try:
        prompt = f"""Kamu adalah Instagram Growth Strategist untuk target akun {cfg.brand_handle} berkembang besar & viral dalam 90 hari.
Berdasarkan data nyata hari ini ({today_str}), buat evaluasi singkat & 2 aturan aksi konkret untuk produksi video jam 01:00 WIB nanti malam.

DATA:
{json.dumps(eval_context, ensure_ascii=False, indent=2)}

Kembalikan HANYA JSON object valid:
{{
  "summary": "2-3 kalimat evaluasi tajam Bahasa Indonesia (jujur sesuai data)",
  "lessons": [
    "aturan aksi konkret 1 untuk riset/hook/copywriting besok",
    "aturan aksi konkret 2 untuk gaya visual/CTA/jadwal besok"
  ]
}}"""
        parsed = parse_json_loose(call_agy_text(cfg, prompt, timeout=90))
        if isinstance(parsed, dict):
            analysis_summary = str(parsed.get("summary") or analysis_summary).strip()
            lessons_new = [str(x).strip() for x in (parsed.get("lessons") or []) if str(x).strip()][:2]
    except Exception as exc:
        analysis_summary = f"Evaluasi otomatis AI dilewati sementara ({str(exc)[:80]})."

    for ls in lessons_new:
        db.save_growth_lesson("evening_eval", ls, {"followers": followers, "day": days_active})

    # Format Telegram evening report
    f_delta = int(deltas.get("followers_delta", 0))
    f_sign = f"+{f_delta}" if f_delta >= 0 else str(f_delta)
    lines = [
        f"📊 <b>Laporan Sore {escape_html(cfg.brand_handle)} — {escape_html(today_str)}</b>",
        f"<b>{escape_html(phase)}</b> (Hari {days_active}/90)",
        "",
        f"• Followers: <b>{followers}</b> ({f_sign} / 24 jam)",
        f"• Total Reels: <b>{media_count}</b>",
        f"• Auto-DM Terkirim Hari Ini: <b>{dms_today}</b>",
    ]
    if insights_ok:
        lines.append(f"• Views (recent): <b>{insights.get('total_views_recent', 0)}</b> | Reach: <b>{insights.get('total_reach_recent', 0)}</b>")
    else:
        lines.append("• Views/Reach API: <i>belum aktif (perlu izin instagram_manage_insights di Meta App; cek langsung di IG Insights untuk angka views).</i>")

    lines.extend(["", "<b>Performa Postingan Terbaru:</b>"])
    for p in recent_posts[:5]:
        mid = str(p.get("id", ""))
        d_m = deltas.get("per_media", {}).get(mid, {})
        likes = int(p.get("like_count") or 0)
        cmts = int(p.get("comments_count") or 0)
        ld = int(d_m.get("likes_delta") or 0)
        cd = int(d_m.get("comments_delta") or 0)
        ins = p.get("insights") or {}
        extra = f" | Views {ins.get('views')}" if ins.get("available") and ins.get("views") is not None else ""
        head = escape_html(str(p.get("caption") or "").splitlines()[0][:48])
        lines.append(f"• ❤️ {likes} ({'+' if ld >= 0 else ''}{ld}) | 💬 {cmts} ({'+' if cd >= 0 else ''}{cd}){extra}\n  {head}\n  {p.get('permalink', '')}")

    lines.extend(["", "<b>Evaluasi AI Strategist:</b>", escape_html(analysis_summary)])
    if lessons_new:
        lines.append("")
        lines.append("<b>Aksi Otomatis untuk Riset 01:00 WIB:</b>")
        for ls in lessons_new:
            lines.append(f"• {escape_html(ls)}")

    dash = _dashboard_url(cfg)
    if dash:
        lines.extend(["", f"🎛 <b>Dashboard:</b> {dash}"])

    send_res = send_telegram_push(cfg, "\n".join(lines), disable_web_page_preview=True)
    summary = f"followers={followers} ({f_sign}) | posts={media_count} | dm={dms_today} | tg_ok={send_res.get('ok')}"
    db.record_cron_run("cron-evening", "ok" if send_res.get("ok") else "warning", summary, {"lessons": lessons_new}, started, time.time())
    return {"status": "ok", "summary": summary, "telegram": send_res, "lessons": lessons_new}
