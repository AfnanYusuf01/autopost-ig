"""Unified CLI entrypoint for local testing and Docker VPS deployment."""
import argparse
import json
from pathlib import Path

import uvicorn

from bot.config import load_config
from bot.db import StudioDB
from bot.skills.copywriter import generate_director_job
from bot.skills.ig_manager import get_ig_driver
from bot.skills.research import run_research
from bot.skills.video_producer import produce_video


def main() -> None:
    parser = argparse.ArgumentParser(description="IG Reels Studio CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_res = sub.add_parser("research", help="Run real-world trend research")
    p_res.add_argument("topic", nargs="*", default=[])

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

    sub.add_parser("bot", help="Start Telegram remote control bot")
    sub.add_parser("webhook", help="Start FastAPI webhook & temp media server")
    sub.add_parser("mcp", help="Start self-hosted MCP stdio server for Antigravity (agy)")
    sub.add_parser("ig-login", help="Interactive secure Instagram login (saves data/ig_session.json)")
    sub.add_parser("ig-check", help="Check active Instagram driver connection")
    sub.add_parser("ig-refresh-token", help="Extend Meta Graph API long-lived token (60 days) and save to .env")

    p_pub = sub.add_parser("publish", help="Publish an MP4 Reel straight to Instagram")
    p_pub.add_argument("mp4_path")
    p_pub.add_argument("--caption", required=True)

    args = parser.parse_args()
    cfg = load_config()
    db = StudioDB(cfg.db_path)

    if args.cmd == "research":
        topic = " ".join(args.topic).strip()
        pitches = run_research(cfg, db, topic)
        print(json.dumps(pitches, ensure_ascii=False, indent=2))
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
    elif args.cmd == "publish":
        print(json.dumps(get_ig_driver(cfg, db).publish_reel(Path(args.mp4_path), args.caption), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
