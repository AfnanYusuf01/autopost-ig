"""Unified CLI entrypoint for local testing, autonomous VPS crons, and Docker deployment."""
import argparse
import json
from pathlib import Path

import uvicorn

from bot.config import load_config
from bot.db import StudioDB
from bot.skills.copywriter import generate_director_job
from bot.skills.growth_evaluator import (
    publish_due_scheduled_jobs,
    run_cron_evening,
    run_cron_hourly,
    run_cron_morning,
    run_cron_nightly,
)
from bot.skills.ig_manager import get_ig_driver
from bot.skills.notifier import send_telegram_push
from bot.skills.research import (
    load_content_preferences,
    run_deep_daily_research,
    run_research,
    save_content_preferences,
)
from bot.skills.video_producer import produce_video


def main() -> None:
    parser = argparse.ArgumentParser(description="IG Reels Studio CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_res = sub.add_parser("research", help="Run real-world trend research")
    p_res.add_argument("topic", nargs="*", default=[])
    p_res.add_argument("--deep", action="store_true", help="Run full multi-source daily research")

    p_dr = sub.add_parser("draft", help="Generate validated DirectorJob JSON")
    p_dr.add_argument("topic", nargs="+")
    p_dr.add_argument("--style", default="auto", choices=["auto", "saas_editorial", "neo_brutalist", "dark_terminal"])
    p_dr.add_argument("--scenes", type=int, default=7)
    p_dr.add_argument("--out", default="")

    p_ren = sub.add_parser("render", help="Render DirectorJob JSON into 1080x1920 MP4")
    p_ren.add_argument("job_json")
    p_ren.add_argument("--out", default="")
    p_ren.add_argument("--voice", default="")
    p_ren.add_argument("--voice-name", default="", help="edge-tts voice e.g. id-ID-ArdiNeural or id-ID-GadisNeural")

    sub.add_parser("bot", help="Start Telegram remote control bot (polling)")
    sub.add_parser("webhook", help="Start FastAPI webhook, online video player & dashboard server")
    sub.add_parser("mcp", help="Start self-hosted MCP stdio server for Antigravity (agy)")
    sub.add_parser("ig-login", help="Interactive secure Instagram login (saves data/ig_session.json)")
    sub.add_parser("ig-check", help="Check active Instagram driver connection")
    sub.add_parser("ig-refresh-token", help="Extend Meta Graph API long-lived token (60 days) and save to .env")

    # Autonomous 90-day growth cron subcommands
    p_cn = sub.add_parser("cron-nightly", help="01:00 WIB deep research + render + QA + schedule")
    p_cn.add_argument("--count", type=int, default=0, help="Override daily video count (1-6)")
    p_cn.add_argument("--today-window", action="store_true", help="Space rendered videos within today until 23:30 WIB")
    p_cn.add_argument("--report-now", action="store_true", help="Immediately send morning briefing Telegram report when done")
    sub.add_parser("cron-morning", help="06:00 WIB Telegram briefing with online video links")
    sub.add_parser("cron-hourly", help="Hourly (:15) auto-publish + Auto-DM poll + metrics snapshot")
    sub.add_parser("publish-due", help="Publish any due AI-scheduled Reels (lightweight, runs every 10 min)")
    sub.add_parser("cron-evening", help="18:00 WIB executive report + agy strategist lessons")
    sub.add_parser("test-notify", help="Send test push notification to Telegram")

    p_pub = sub.add_parser("publish", help="Publish an MP4 Reel straight to Instagram")
    p_pub.add_argument("mp4_path")
    p_pub.add_argument("--caption", required=True)
    p_pub.add_argument("--cover", default="", help="Optional 1080x1920 JPEG cover thumbnail path")

    p_refs = sub.add_parser("refs", help="Manage content-reference accounts in data/content_preferences.json")
    refs_sub = p_refs.add_subparsers(dest="refs_action", required=True)
    refs_sub.add_parser("list", help="List saved content-reference preferences")
    p_refs_add = refs_sub.add_parser("add", help="Add or update a content-reference account")
    p_refs_add.add_argument("handle")
    p_refs_add.add_argument("--url", required=True)
    p_refs_add.add_argument("--focus", required=True)
    p_refs_add.add_argument(
        "--use-as",
        default="Referensi arah bahan konten (bukan copy-paste; tetap verifikasi fakta dari sumber primer)",
    )
    p_refs_add.add_argument("--platform", default="instagram")
    p_refs_rm = refs_sub.add_parser("remove", help="Remove a content-reference account by handle")
    p_refs_rm.add_argument("handle")

    args = parser.parse_args()
    cfg = load_config()
    db = StudioDB(cfg.db_path)

    if args.cmd == "research":
        if args.deep:
            print(json.dumps(run_deep_daily_research(cfg, db), ensure_ascii=False, indent=2))
        else:
            topic = " ".join(args.topic).strip()
            print(json.dumps(run_research(cfg, db, topic), ensure_ascii=False, indent=2))
    elif args.cmd == "draft":
        topic = " ".join(args.topic).strip()
        dj = generate_director_job(cfg, topic, None, args.style, args.scenes)
        out_txt = json.dumps(dj, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).write_text(out_txt, encoding="utf-8")
            print(f"Saved draft to {args.out}")
        else:
            print(out_txt)
    elif args.cmd == "render":
        dj = json.loads(Path(args.job_json).read_text(encoding="utf-8"))
        vf = Path(args.voice) if args.voice else None
        res = produce_video(cfg, dj, output_name=args.out or None, voice_file=vf, voice_name=args.voice_name or None)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif args.cmd == "bot":
        from bot.telegram_bot import run_bot
        run_bot()
    elif args.cmd == "webhook":
        uvicorn.run("bot.webhook_server:app", host="0.0.0.0", port=cfg.webhook_port)
    elif args.cmd == "mcp":
        from bot.mcp_server import run_mcp_stdio
        run_mcp_stdio()
    elif args.cmd == "ig-login":
        from bot.skills.ig_manager import InstagrapiDriver
        drv = InstagrapiDriver(cfg, db)
        print(json.dumps(drv.login_interactive(), ensure_ascii=False, indent=2))
    elif args.cmd == "ig-check":
        print(json.dumps(get_ig_driver(cfg, db).check_connection(), ensure_ascii=False, indent=2))
    elif args.cmd == "ig-refresh-token":
        from bot.skills.ig_manager import GraphApiDriver
        drv = GraphApiDriver(cfg, db)
        print(json.dumps(drv.refresh_long_lived_token(), ensure_ascii=False, indent=2))
    elif args.cmd == "cron-nightly":
        ov = args.count if args.count and args.count > 0 else None
        print(json.dumps(run_cron_nightly(cfg, db, override_count=ov, today_window=args.today_window, report_now=args.report_now), ensure_ascii=False, indent=2))
    elif args.cmd == "cron-morning":
        print(json.dumps(run_cron_morning(cfg, db), ensure_ascii=False, indent=2))
    elif args.cmd == "cron-hourly":
        print(json.dumps(run_cron_hourly(cfg, db), ensure_ascii=False, indent=2))
    elif args.cmd == "publish-due":
        print(json.dumps(publish_due_scheduled_jobs(cfg, db), ensure_ascii=False, indent=2))
    elif args.cmd == "cron-evening":
        print(json.dumps(run_cron_evening(cfg, db), ensure_ascii=False, indent=2))
    elif args.cmd == "test-notify":
        print(json.dumps(send_telegram_push(cfg, f"✅ Test notifikasi dari <b>IG Reels Studio ({cfg.brand_handle})</b>"), ensure_ascii=False, indent=2))
    elif args.cmd == "publish":
        cp = Path(args.cover) if args.cover else None
        print(json.dumps(get_ig_driver(cfg, db).publish_reel(Path(args.mp4_path), args.caption, cover_path=cp), ensure_ascii=False, indent=2))
    elif args.cmd == "refs":
        prefs = load_content_preferences(cfg)
        if args.refs_action == "list":
            print(json.dumps(prefs, ensure_ascii=False, indent=2))
        elif args.refs_action == "add":
            platform = str(args.platform).strip().lower()
            handle = str(args.handle).strip()
            if platform == "instagram" and handle and not handle.startswith("@"):
                handle = f"@{handle}"
            norm = handle.lstrip("@").lower()
            accounts = prefs.get("reference_accounts") or []
            entry = {
                "platform": platform,
                "handle": handle,
                "url": str(args.url).strip(),
                "focus": str(args.focus).strip(),
                "use_as": str(args.use_as).strip(),
                "enabled": True,
            }
            updated = False
            for idx, existing in enumerate(accounts):
                if isinstance(existing, dict) and str(existing.get("handle") or "").lstrip("@").lower() == norm:
                    if existing.get("github_queries"):
                        entry["github_queries"] = existing["github_queries"]
                    accounts[idx] = entry
                    updated = True
                    break
            if not updated:
                accounts.append(entry)
            prefs["reference_accounts"] = accounts
            save_content_preferences(cfg, prefs)
            print(json.dumps({"ok": True, "action": "updated" if updated else "added", "account": entry}, ensure_ascii=False, indent=2))
        elif args.refs_action == "remove":
            norm = str(args.handle).strip().lstrip("@").lower()
            accounts = prefs.get("reference_accounts") or []
            kept = [
                a for a in accounts
                if not (isinstance(a, dict) and str(a.get("handle") or "").lstrip("@").lower() == norm)
            ]
            removed = len(accounts) - len(kept)
            prefs["reference_accounts"] = kept
            save_content_preferences(cfg, prefs)
            print(json.dumps({"ok": True, "removed": removed, "handle": args.handle}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
