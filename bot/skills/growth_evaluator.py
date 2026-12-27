"""
Skill 5: Autonomous 90-Day Growth Evaluator & Cron Orchestrator
Runs scheduled loops in WIB (`Asia/Jakarta`) via exact systemd timers:
- cron-nightly (01:00 WIB): Diverse 6-pitch research -> AI decides optimal WIB posting time per pitch -> safe ramp-up selection (2->3->4->5/6 Reels/day) -> render MP4 + 1:1-safe JPEG cover -> QA -> 72h preview tokens
- cron-morning (06:00 WIB): Refresh online player/cover TTL & push Telegram briefing with clickable /watch/{token}, cover preview, AI posting time + reason, and Dashboard link
- publish-due (every 10 min): Ultra-lightweight DB check; publishes due Reels precisely near AI-decided times (with cover_url & >=3h gap guard!)
- cron-hourly (:15 every hour): Gap-safe auto-publish fallback + Auto-DM comment polling + IG metrics snapshot + old media cleanup + Breaking Radar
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
from bot.skills.research import fetch_hacker_news_top, run_deep_daily_research
from bot.skills.video_producer import produce_video

PREVIEW_TTL_SEC = 72 * 3600.0  # 3 days so morning preview & cover links stay alive
STYLE_ROTATION = ("saas_editorial", "dark_terminal", "neo_brutalist")
CATEGORY_EMOJI = {
    "viral_repo": "🔥 Repo GitHub Viral",
    "breaking_tech": "⚡ Breaking AI / Tech",
    "bug_cve": "🛡️ Bug & CVE Kritis",
    "ai_tool": "🤖 AI Tool Pilihan",
    "dev_workflow": "💻 Tips Developer",
}
BALANCED_SLOT_PRESETS = {
    1: ["19:00"],
    2: ["10:00", "19:00"],
    3: ["07:00", "13:00", "19:00"],
    4: ["07:00", "10:00", "16:00", "19:00"],
    5: ["07:00", "10:00", "13:00", "16:00", "19:00"],
    6: ["07:00", "10:00", "13:00", "16:00", "19:00", "22:00"],
}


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
    low = cap.lower()
    bio_line = "\n\n🔗 Arsip semua link repo & sumber: cek link di bio!" if ("link di bio" not in low and "link bio" not in low) else ""
    tags = " ".join((dj.get("hashtags") or [])[:5])
    return f"{cap}{bio_line}\n\n{tags}".strip()[:2200]


def _dashboard_url(cfg: Config) -> str:
    if not cfg.public_base_url:
        return ""
    if cfg.dashboard_token:
        return f"{cfg.public_base_url}/dashboard?key={cfg.dashboard_token}"
    return f"{cfg.public_base_url}/dashboard"


def _account_days_active(cfg: Config, db: StudioDB) -> int:
    """Estimate active days of the account from oldest published job or earliest IG insight post."""
    oldest_ts = db.get_oldest_published_timestamp()
    if oldest_ts:
        d0 = datetime.fromtimestamp(oldest_ts, ZoneInfo(cfg.timezone)).date()
        return max(1, (_now_wib(cfg).date() - d0).days + 1)

    latest_ins = db.get_latest_insights()
    posts = ((latest_ins or {}).get("summary") or {}).get("recent_posts") or []
    timestamps = [str(p.get("timestamp", ""))[:10] for p in posts if p.get("timestamp")]
    if timestamps:
        try:
            d0 = datetime.strptime(min(timestamps), "%Y-%m-%d").date()
            return max(1, (_now_wib(cfg).date() - d0).days + 1)
        except Exception:
            pass
    return 1


def compute_daily_target(cfg: Config, db: StudioDB, pitches: list[dict[str, Any]]) -> tuple[int, str]:
    """Compute safe daily Reel count using optional warm-up ramp-up capped at DAILY_MAX_POSTS (<=6)."""
    safe_min = max(1, min(6, cfg.daily_min_posts))
    safe_max = max(safe_min, min(6, cfg.daily_max_posts))
    has_mega_breaking = any(
        p.get("category") in ("breaking_tech", "bug_cve") and int(p.get("impact_score") or 0) >= 92
        for p in pitches
    )

    if not cfg.auto_ramp_up:
        target = min(safe_max, safe_min + (1 if has_mega_breaking else 0))
        return target, f"Fixed target ({target}/hari; AUTO_RAMP_UP=false)"

    days = _account_days_active(cfg, db)
    if days <= 7:
        base = min(safe_min, 2)
        note = f"Warm-up Hari {days}/7 → {base} Reel/hari (anti-spam akun baru)"
    elif days <= 14:
        base = min(safe_min, 3)
        note = f"Ramp-up Hari {days}/14 → {base} Reel/hari"
    elif days <= 21:
        base = min(safe_min, 4)
        note = f"Ramp-up Hari {days}/21 → {base} Reel/hari"
    else:
        base = safe_min
        note = f"Full Scale Hari {days} → {base} Reel/hari"

    target = min(safe_max, base + (1 if (has_mega_breaking and days > 7) else 0))
    if target > base:
        note += " (+1 breaking score ≥92)"
    return target, note


def _choose_slot_times(cfg: Config, count: int) -> list[str]:
    configured = [s.strip() for s in cfg.publish_slots_wib.split(",") if ":" in s]
    if count in BALANCED_SLOT_PRESETS and len(configured) >= 5:
        return BALANCED_SLOT_PRESETS[count]
    if len(configured) >= count:
        return configured[:count]
    return BALANCED_SLOT_PRESETS.get(count, ["10:00", "19:00"])


def _resolve_ai_schedule(pitches: list[dict[str, Any]], today_str: str, cfg: Config) -> list[tuple[dict[str, Any], float, str]]:
    """
    Use each pitch's AI-decided `recommended_post_time_wib` from the 01:00 WIB research step,
    clamp to 06:30..23:15 WIB, sort chronologically, and enforce MIN_PUBLISH_GAP_MINUTES spacing.
    Falls back cleanly to balanced preset slots only if AI omitted a valid HH:MM.
    """
    fallback_slots = _choose_slot_times(cfg, len(pitches))
    min_gap_sec = max(60, cfg.min_publish_gap_minutes) * 60.0
    max_ts = _parse_slot_ts(today_str, "23:15", cfg.timezone)

    candidates: list[tuple[dict[str, Any], float, str]] = []
    for idx, p in enumerate(pitches):
        hhmm = str(p.get("recommended_post_time_wib") or "").strip()
        reason = str(p.get("post_time_reason") or "").strip()
        if not hhmm:
            hhmm = fallback_slots[min(idx, len(fallback_slots) - 1)]
            reason = reason or "Slot seimbang otomatis"
        try:
            ts = _parse_slot_ts(today_str, hhmm, cfg.timezone)
        except Exception:
            hhmm = fallback_slots[min(idx, len(fallback_slots) - 1)]
            ts = _parse_slot_ts(today_str, hhmm, cfg.timezone)
            reason = reason or "Slot seimbang otomatis"

        # If running fallback after the AI time already passed today, schedule forward safely
        if ts < time.time() + 300:
            ts = time.time() + 900 + idx * min_gap_sec
            reason = f"{reason} (digeser ke depan)"
        candidates.append((p, ts, reason))

    candidates.sort(key=lambda x: x[1])

    # Enforce safe spacing >= MIN_PUBLISH_GAP_MINUTES while keeping within 23:15 WIB when possible
    spaced: list[tuple[dict[str, Any], float, str]] = []
    for p, ts, reason in candidates:
        if spaced:
            prev_ts = spaced[-1][1]
            if ts - prev_ts < min_gap_sec:
                ts = min(max_ts, prev_ts + min_gap_sec)
                if ts <= prev_ts:
                    ts = prev_ts + min_gap_sec
                reason = f"{reason} (jarak ≥{cfg.min_publish_gap_minutes}m)"
        spaced.append((p, ts, reason))
    return spaced


def _update_growth_memory(cfg: Config, db: StudioDB, insights: dict[str, Any]) -> dict[str, Any]:
    mem_path = cfg.data_dir / "growth_memory.json"
    posts = insights.get("recent_posts") or []
    jobs = db.list_jobs(80)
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

    mem = {
        "updated_at": _now_wib(cfg).isoformat(),
        "brand_handle": cfg.brand_handle,
        "followers": int(insights.get("followers") or 0),
        "media_count": int(insights.get("media_count") or 0),
        "days_active": _account_days_active(cfg, db),
        "style_engagement_avg": {k: round(v["eng_sum"] / max(1, v["count"]), 2) for k, v in by_style.items()},
        "category_engagement_avg": {k: round(v["eng_sum"] / max(1, v["count"]), 2) for k, v in by_cat.items()},
        "top_lessons": [l["lesson_text"] for l in db.list_growth_lessons(6)],
    }
    mem_path.write_text(json.dumps(mem, ensure_ascii=False, indent=2), encoding="utf-8")
    return mem


def _cleanup_old_media(cfg: Config, db: StudioDB) -> int:
    """Remove local MP4/JPG files of published jobs older than MEDIA_RETENTION_DAYS to protect VPS disk."""
    removed = 0
    for row in db.list_old_published_jobs(cfg.media_retention_days):
        for col in ("mp4_path", "cover_path"):
            p_str = row.get(col) or ""
            if p_str:
                p = Path(p_str)
                try:
                    if p.exists():
                        p.unlink()
                        removed += 1
                except Exception:
                    pass
        db.update_job(row["id"], mp4_path="", cover_path="")
    return removed


def _render_and_schedule_pitch(
    cfg: Config,
    db: StudioDB,
    pitch: dict[str, Any],
    slot_ts: float,
    time_reason: str,
    today_str: str,
    slot_idx: int,
    lessons: list[str],
    forced_style: str,
    extra_tag: str = "",
) -> dict[str, Any]:
    dj = generate_director_job(
        cfg,
        topic=pitch["title"],
        verified_facts=pitch.get("verified_facts") or [],
        preferred_style=forced_style,
        scene_count=7,
        category=pitch.get("category", "viral_repo"),
        source_url=pitch.get("source_url", ""),
        growth_lessons=lessons,
        cover_defaults={
            "kicker": pitch.get("cover_kicker", ""),
            "headline": pitch.get("cover_headline", ""),
            "badge": pitch.get("cover_badge", ""),
        },
    )
    dj["postTimeReason"] = time_reason
    full_caption = _build_full_caption(dj)
    tag_prefix = f"{extra_tag} " if extra_tag else ""
    job_id = db.create_job(
        topic=dj["topic"],
        style=dj["style"],
        director=dj,
        caption=full_caption,
        status="rendering",
        category=pitch.get("category", "viral_repo"),
        notes=f"{tag_prefix}AI slot={slot_idx} | {time_reason}",
    )

    out_name = f"daily_{today_str.replace('-', '')}_s{slot_idx}_{job_id}.mp4"
    res = produce_video(cfg, dj, output_name=out_name)

    video_token = secrets.token_urlsafe(18)
    cover_token = secrets.token_urlsafe(18)
    db.register_temp_media(video_token, res["mp4_path"], ttl_sec=PREVIEW_TTL_SEC)
    if res.get("cover_path"):
        db.register_temp_media(cover_token, res["cover_path"], ttl_sec=PREVIEW_TTL_SEC)

    db.upsert_dm_rule(
        dj["dmKeyword"],
        dj["dmReplyText"],
        reply_comment="Cek DM ya, info & link lengkapnya sudah aku kirim! 📩",
    )
    status = "ready_scheduled" if cfg.auto_publish_mode == "auto" else "rendered"
    note = f"{tag_prefix}Alasan jam: {time_reason} | QA ok={res.get('qa_ok')} | {res.get('duration_s')}s | {res.get('size_mb')}MB | vol={res.get('mean_volume_db')}dB"
    db.update_job(
        job_id,
        status=status,
        mp4_path=res["mp4_path"],
        cover_path=res.get("cover_path", ""),
        preview_token=video_token,
        cover_token=cover_token if res.get("cover_path") else "",
        scheduled_at=slot_ts if cfg.auto_publish_mode == "auto" else None,
        notes=note,
    )
    full_job = db.get_job(job_id)
    if full_job:
        try:
            db.upsert_bio_resource_from_job(full_job, cfg.bio_covers_dir, is_published=False)
        except Exception:
            pass
    return {
        "job_id": job_id,
        "topic": dj["topic"],
        "category": pitch.get("category", "viral_repo"),
        "style": dj["style"],
        "status": status,
        "scheduled_at": slot_ts,
        "time_reason": time_reason,
        "preview_token": video_token,
        "cover_token": cover_token if res.get("cover_path") else "",
        "dm_keyword": dj["dmKeyword"],
        "qa_ok": res.get("qa_ok"),
        "duration_s": res.get("duration_s"),
        "size_mb": res.get("size_mb"),
        "mean_volume_db": res.get("mean_volume_db"),
    }


def publish_due_scheduled_jobs(cfg: Config, db: StudioDB) -> dict[str, Any]:
    """
    Lightweight precision publisher (called every 10 min + inside hourly cron).
    Performs zero network calls if nothing is due, enforces MIN_PUBLISH_GAP_MINUTES,
    and uploads with custom 1:1-safe cover_url.
    """
    if cfg.auto_publish_mode != "auto":
        return {"published": [], "skipped_gap": 0, "errors": []}

    due_jobs = db.get_due_scheduled_jobs()
    if not due_jobs:
        return {"published": [], "skipped_gap": 0, "errors": []}

    job = due_jobs[0]
    last_pub_ts = db.get_last_published_timestamp()
    is_sprint = "[TODAY_SPRINT]" in str(job.get("notes") or "")
    # Sprint videos today use a relaxed 45-min floor so all 5 finish before midnight WIB;
    # regular daily runs always keep the full MIN_PUBLISH_GAP_MINUTES (180 min) anti-spam gap.
    gap_minutes = 45 if is_sprint else max(60, cfg.min_publish_gap_minutes)
    min_gap_sec = gap_minutes * 60.0
    if last_pub_ts and (time.time() - last_pub_ts) < min_gap_sec:
        return {"published": [], "skipped_gap": len(due_jobs), "errors": []}

    mp4 = Path(job.get("mp4_path") or "")
    cpath = Path(job["cover_path"]) if job.get("cover_path") else None
    if not mp4.exists():
        db.update_job(job["id"], status="error", notes="MP4 file missing at publish time")
        return {"published": [], "skipped_gap": 0, "errors": [f"job {job['id']}: MP4 missing"]}

    drv = get_ig_driver(cfg, db)
    try:
        pub = drv.publish_reel(mp4, job.get("caption") or "", cover_path=cpath)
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
        full_job = db.get_job(job["id"])
        if full_job:
            try:
                db.upsert_bio_resource_from_job(full_job, cfg.bio_covers_dir, is_published=True)
            except Exception:
                pass
        send_telegram_push(
            cfg,
            f"🚀 <b>Reel Tayang Otomatis!</b>\n"
            f"<b>{escape_html(job['topic'])}</b>\n"
            f"Akun: <code>{escape_html(cfg.brand_handle)}</code> | Cover: {'✅ Custom' if pub.get('cover_used') else 'auto'}\n"
            f"Media ID: <code>{escape_html(mid)}</code>\n"
            + (f"Link: {permalink}" if permalink else ""),
        )
        return {
            "published": [{"job_id": job["id"], "media_id": mid, "permalink": permalink, "topic": job["topic"], "cover_used": pub.get("cover_used", False)}],
            "skipped_gap": 0,
            "errors": [],
        }
    except Exception as exc:
        err_txt = str(exc)[:240]
        db.update_job(job["id"], status="error", notes=f"publish failed: {err_txt}")
        send_telegram_push(cfg, f"⚠️ <b>Auto-Publish Gagal (Job #{job['id']})</b>\n<code>{escape_html(err_txt)}</code>")
        return {"published": [], "skipped_gap": 0, "errors": [f"publish job {job['id']}: {err_txt}"]}


def run_cron_nightly(
    cfg: Config,
    db: StudioDB,
    override_count: int | None = None,
    today_window: bool = False,
    report_now: bool = False,
) -> dict[str, Any]:
    """01:00 WIB: Diverse 6-pitch research + AI-decided posting times -> render MP4 + JPEG cover -> QA -> schedule."""
    started = time.time()
    today_str = _now_wib(cfg).strftime("%Y-%m-%d")
    lessons = [l["lesson_text"] for l in db.list_growth_lessons(8)]

    # Inject quantitative performance memory so copywriter also learns every day
    mem_file = cfg.data_dir / "growth_memory.json"
    if mem_file.exists():
        try:
            gm = json.loads(mem_file.read_text(encoding="utf-8"))
            if gm.get("style_engagement_avg"):
                lessons.append(f"Rata-rata engagement per gaya visual: {gm['style_engagement_avg']}")
            if gm.get("category_engagement_avg"):
                lessons.append(f"Rata-rata engagement per kategori: {gm['category_engagement_avg']}")
        except Exception:
            pass

    try:
        target_fetch = max(6, cfg.daily_max_posts, override_count or 0)
        slate = run_deep_daily_research(cfg, db, target_count=target_fetch)
        all_pitches = list(slate.get("pitches") or [])
        if not all_pitches and slate.get("mandatory_repo_pitch"):
            all_pitches = [slate["mandatory_repo_pitch"]]
            if slate.get("breaking_tech_pitch"):
                all_pitches.append(slate["breaking_tech_pitch"])

        if override_count and override_count > 0:
            target_n = min(6, max(1, int(override_count)))
            ramp_note = f"Special run ({target_n} video hari ini)"
        else:
            target_n, ramp_note = compute_daily_target(cfg, db, all_pitches)

        selected_raw = all_pitches[:target_n]
        scheduled = _resolve_ai_schedule(selected_raw, today_str, cfg)
        extra_tag = "[TODAY_SPRINT]" if today_window else ""

        created_jobs: list[dict[str, Any]] = []
        errors: list[str] = []
        last_style = db.get_last_job_style()
        start_rot = (STYLE_ROTATION.index(last_style) + 1) if last_style in STYLE_ROTATION else 0

        for idx, (pitch, slot_ts, time_reason) in enumerate(scheduled, start=1):
            forced_style = STYLE_ROTATION[(start_rot + idx - 1) % len(STYLE_ROTATION)]
            try:
                created_jobs.append(
                    _render_and_schedule_pitch(
                        cfg, db, pitch, slot_ts, time_reason, today_str, idx, lessons, forced_style, extra_tag=extra_tag
                    )
                )
            except Exception as exc:
                errors.append(f"slot {idx} ({pitch.get('title', '')}): {str(exc)[:220]}")

        # For same-day sprints, re-space all rendered jobs evenly between now+5m and 23:30 WIB tonight
        if today_window and created_jobs and cfg.auto_publish_mode == "auto":
            start_ts = time.time() + 300.0
            end_cap_ts = _parse_slot_ts(today_str, "23:30", cfg.timezone)
            n = len(created_jobs)
            if n == 1:
                slot_list = [start_ts]
            else:
                remaining = max(0.0, end_cap_ts - start_ts)
                step = min(3600.0, remaining / max(1, n - 1)) if remaining > 0 else 1200.0
                step = max(20.0 * 60.0, step)
                slot_list = [start_ts + i * step for i in range(n)]
            sprint_reason = "Sprint khusus hari ini (tayang sebelum tengah malam)"
            for cj, new_ts in zip(created_jobs, slot_list):
                jrow = db.get_job(cj["job_id"])
                if jrow:
                    dj_upd = jrow["director"]
                    dj_upd["postTimeReason"] = sprint_reason
                    db.update_job(
                        cj["job_id"],
                        scheduled_at=new_ts,
                        director=dj_upd,
                    )
                cj["scheduled_at"] = new_ts
                cj["time_reason"] = sprint_reason

        status = "ok" if created_jobs and not errors else ("partial" if created_jobs else "error")
        summary = f"Rendered {len(created_jobs)}/{len(scheduled)} Reel(s) [{ramp_note}]" + (f" | {len(errors)} err" if errors else "")
        detail = {
            "date": today_str,
            "ramp_note": ramp_note,
            "target_count": len(scheduled),
            "sources": slate.get("source_summary"),
            "jobs": created_jobs,
            "errors": errors,
            "strategy": slate.get("strategy_note"),
            "today_window": today_window,
        }
        db.record_cron_run("cron-nightly", status, summary, detail, started, time.time())
        if not created_jobs:
            send_telegram_push(cfg, f"⚠️ <b>Nightly Cron Gagal ({escape_html(today_str)})</b>\n{escape_html('; '.join(errors))}")
        elif report_now:
            run_cron_morning(cfg, db)
        return {"status": status, "summary": summary, **detail}
    except Exception as exc:
        err = str(exc)[:300]
        db.record_cron_run("cron-nightly", "error", err, {"date": today_str}, started, time.time())
        send_telegram_push(cfg, f"⚠️ <b>Nightly Cron Error ({escape_html(today_str)})</b>\n<code>{escape_html(err)}</code>")
        raise


def run_cron_morning(cfg: Config, db: StudioDB) -> dict[str, Any]:
    """06:00 WIB: Ensure today's videos + covers are ready and send Telegram briefing with AI schedule & online links."""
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
    res_payload = (latest_res or {}).get("payload") or {}
    strat = res_payload.get("strategy_note", "")
    _, ramp_note = compute_daily_target(cfg, db, res_payload.get("pitches") or [])

    lines = [
        f"🌅 <b>Briefing Pagi {escape_html(cfg.brand_handle)} — {escape_html(today_str)}</b>",
        f"Mode: <code>{escape_html(cfg.auto_publish_mode)}</code> | {escape_html(ramp_note)}" + (" (fallback)" if fallback_used else ""),
        f"Total siap tayang hari ini: <b>{len(unpublished)} Reel</b> (jam tayang dipilih AI saat riset 01:00 WIB)",
        "",
    ]
    for idx, j in enumerate(unpublished, start=1):
        tok = j.get("preview_token") or ""
        ctok = j.get("cover_token") or ""
        if tok and j.get("mp4_path") and Path(j["mp4_path"]).exists():
            db.register_temp_media(tok, j["mp4_path"], ttl_sec=PREVIEW_TTL_SEC)
        if ctok and j.get("cover_path") and Path(j["cover_path"]).exists():
            db.register_temp_media(ctok, j["cover_path"], ttl_sec=PREVIEW_TTL_SEC)
        dj = j.get("director") or {}
        cat_label = CATEGORY_EMOJI.get(j.get("category", "viral_repo"), "🔥 Konten Viral")
        time_reason = dj.get("postTimeReason") or ""
        watch_url = f"{cfg.public_base_url}/watch/{tok}" if (cfg.public_base_url and tok) else "(PUBLIC_BASE_URL belum diset)"
        cover_url = f"{cfg.public_base_url}/media/{ctok}.jpg" if (cfg.public_base_url and ctok) else ""
        lines.extend(
            [
                f"<b>{idx}. {escape_html(j['topic'])}</b>",
                f"   • {cat_label} | Gaya: <code>{escape_html(j['style'])}</code>",
                f"   • Jam Tayang AI: <b>{escape_html(_format_wib(j.get('scheduled_at'), cfg.timezone))}</b>"
                + (f" — <i>{escape_html(time_reason)}</i>" if time_reason else ""),
                f"   • Keyword DM: <code>{escape_html(dj.get('dmKeyword', '-'))}</code>",
                f"   • Preview Online: {watch_url}",
            ]
        )
        if cover_url:
            lines.append(f"   • Cover Thumbnail: {cover_url}")
        lines.append("")

    if strat:
        lines.append(f"<i>Strategi hari ini:</i> {escape_html(strat)}")
    dash = _dashboard_url(cfg)
    if dash:
        lines.extend(["", f"🎛 <b>Dashboard (Publish / Skip / Stats):</b>\n{dash}"])

    send_res = send_telegram_push(cfg, "\n".join(lines), disable_web_page_preview=False)
    summary = f"Sent morning briefing ({len(unpublished)} ready video(s), ok={send_res.get('ok')})"
    db.record_cron_run("cron-morning", "ok" if send_res.get("ok") else "warning", summary, {"count": len(unpublished), "fallback": fallback_used, "ramp": ramp_note}, started, time.time())
    return {"status": "ok", "summary": summary, "ready_count": len(unpublished), "telegram": send_res}


def run_cron_hourly(cfg: Config, db: StudioDB) -> dict[str, Any]:
    """Every hour (:15 WIB): auto-publish fallback, Auto-DM poll, metrics snapshot, disk cleanup, breaking radar."""
    started = time.time()
    now_dt = _now_wib(cfg)
    dms_sent = 0
    snapshots = 0
    cleaned_files = 0
    breaking_alerts: list[str] = []

    pub_res = publish_due_scheduled_jobs(cfg, db)
    published = pub_res["published"]
    skipped_gap = pub_res["skipped_gap"]
    errors: list[str] = list(pub_res["errors"])

    drv = get_ig_driver(cfg, db)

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

    # 3) Auto-DM comment polling
    if cfg.auto_dm_poll_enabled and isinstance(drv, GraphApiDriver) and insights.get("recent_posts"):
        brand_lower = cfg.brand_handle.lstrip("@").lower()
        for p in (insights.get("recent_posts") or [])[:6]:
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

    # 4) Disk hygiene cleanup once/day during 03:xx WIB
    if now_dt.hour == 3:
        cleaned_files = _cleanup_old_media(cfg, db)

    # 5) Breaking Radar during daytime (08:00–21:00 WIB)
    if 8 <= now_dt.hour <= 21:
        try:
            hn_hot = [h for h in fetch_hacker_news_top(8) if int(h.get("score") or 0) >= 650]
            if hn_hot:
                top = hn_hot[0]
                breaking_alerts.append(f"HN {top['score']}: {top['title'][:100]}")
        except Exception:
            pass

    status = "ok" if not errors else "warning"
    summary = f"pub={len(published)} | gap_wait={skipped_gap} | snap={snapshots} | dm={dms_sent} | clean={cleaned_files} | err={len(errors)}"
    detail = {"published": published, "skipped_gap": skipped_gap, "snapshots": snapshots, "dms_sent": dms_sent, "cleaned_files": cleaned_files, "breaking": breaking_alerts, "errors": errors}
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
    days_active = _account_days_active(cfg, db)
    _, ramp_note = compute_daily_target(cfg, db, [])
    phase = (
        "Fase 1: Kalibrasi & Hook Test (Hari 1–30)"
        if days_active <= 30
        else ("Fase 2: Scale Format Pemenang (Hari 31–60)" if days_active <= 60 else "Fase 3: Otoritas & Viral Loop (Hari 61–90)")
    )

    quota_info = drv.get_publishing_limit() if isinstance(drv, GraphApiDriver) else {}
    previous_lessons = [l["lesson_text"] for l in db.list_growth_lessons(6)]

    eval_context = {
        "date": today_str,
        "day_of_90": days_active,
        "phase": phase,
        "ramp_status": ramp_note,
        "followers": followers,
        "followers_delta_24h": deltas.get("followers_delta", 0),
        "media_count": media_count,
        "dms_sent_today": dms_today,
        "api_quota": quota_info,
        "insights_api_available": insights_ok,
        "previous_lessons": previous_lessons,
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

    analysis_summary = "Evaluasi berjalan baik; pertahankan konsistensi & rotasi 3 gaya visual."
    lessons_new: list[str] = []
    try:
        prompt = f"""Kamu adalah Instagram Growth Strategist untuk target akun {cfg.brand_handle} berkembang besar & viral dalam 90 hari.
Berdasarkan data nyata hari ini ({today_str}) dan `previous_lessons`, buat evaluasi tajam & 2 aturan aksi BARU yang lebih spesifik (JANGAN mengulang persis `previous_lessons`!) untuk produksi video jam 01:00 WIB nanti malam.

DATA:
{json.dumps(eval_context, ensure_ascii=False, indent=2)}

Kembalikan HANYA JSON object valid:
{{
  "summary": "2-3 kalimat evaluasi tajam Bahasa Indonesia (jujur sesuai data)",
  "lessons": [
    "aturan aksi konkret 1 yang lebih tajam dari evaluasi sebelumnya (riset/hook/cover)",
    "aturan aksi konkret 2 yang lebih tajam dari evaluasi sebelumnya (gaya visual/CTA/jam posting)"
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

    f_delta = int(deltas.get("followers_delta", 0))
    f_sign = f"+{f_delta}" if f_delta >= 0 else str(f_delta)
    lines = [
        f"📊 <b>Laporan Sore {escape_html(cfg.brand_handle)} — {escape_html(today_str)}</b>",
        f"<b>{escape_html(phase)}</b> (Hari {days_active}/90)",
        f"Jadwal: {escape_html(ramp_note)}",
        "",
        f"• Followers: <b>{followers}</b> ({f_sign} / 24 jam)",
        f"• Total Reels: <b>{media_count}</b>",
        f"• Auto-DM Terkirim Hari Ini: <b>{dms_today}</b>",
    ]
    if quota_info.get("ok"):
        lines.append(f"• Kuota Publish API 24 jam: <b>{quota_info['quota_usage']}/{quota_info['quota_total']}</b>")
    if insights_ok:
        lines.append(f"• Views (recent): <b>{insights.get('total_views_recent', 0)}</b> | Reach: <b>{insights.get('total_reach_recent', 0)}</b>")
    else:
        lines.append("• Views/Reach API: <i>perlu izin instagram_manage_insights di Meta App; cek langsung di IG Insights untuk angka views.</i>")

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
