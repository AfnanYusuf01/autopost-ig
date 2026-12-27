"""
Skill 3b: Video Producer Skill
Builds audio + timing -> writes renderer/src/data/render_job.json -> executes Remotion CLI -> validates MP4.
"""
import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from bot.config import Config
from bot.skills.audio_engine import build_audio_and_render_job


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:36] or "reel"


def probe_mp4(mp4_path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-show_entries", "stream=codec_name,width,height,r_frame_rate", "-of", "json", str(mp4_path)],
        text=True,
    )
    info = json.loads(out)
    fmt = info.get("format", {})
    v = next((s for s in info.get("streams", []) if s.get("codec_name") in ("h264", "hevc")), {})
    return {
        "duration_s": round(float(fmt.get("duration", 0)), 2),
        "size_mb": round(int(fmt.get("size", 0)) / (1024 * 1024), 2),
        "width": v.get("width"),
        "height": v.get("height"),
    }


def make_telegram_preview(mp4_path: Path) -> Path:
    """If MP4 > 46 MB, transcode a crisp 720p Telegram chat preview while keeping 1080p master for IG."""
    size_mb = mp4_path.stat().st_size / (1024 * 1024)
    if size_mb < 46:
        return mp4_path
    preview = mp4_path.with_name(f"{mp4_path.stem}_tg720.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp4_path), "-vf", "scale=720:-2", "-c:v", "libx264", "-crf", "24", "-preset", "veryfast", "-c:a", "aac", "-b:a", "128k", str(preview)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return preview


def produce_video(
    cfg: Config,
    director_job: dict[str, Any],
    output_name: str | None = None,
    voice_file: Path | None = None,
    voice_name: str | None = None,
) -> dict[str, Any]:
    ts = time.strftime("%Y%m%d_%H%M%S")
    fname = output_name or f"{_slug(director_job.get('topic', 'reel'))}_{director_job['style']}_{ts}.mp4"
    out_mp4 = cfg.out_dir / fname

    audio_mp3 = cfg.renderer_dir / "public" / "audio" / "master_mix.mp3"
    render_job, voice_used = build_audio_and_render_job(cfg, director_job, audio_mp3, voice_file=voice_file, voice_name=voice_name)

    job_json = cfg.renderer_dir / "src" / "data" / "render_job.json"
    job_json.write_text(json.dumps(render_job, ensure_ascii=False, indent=2), encoding="utf-8")

    cmd = [
        "npx", "remotion", "render",
        "src/index.ts", "MultiStyleReels",
        str(out_mp4),
        f"--browser-executable={cfg.chromium_executable}",
        f"--gl={cfg.remotion_gl}",
        f"--concurrency={cfg.remotion_concurrency}",
        "--codec=h264",
        "--crf=18",
    ]
    subprocess.run(cmd, cwd=str(cfg.renderer_dir), check=True)
    meta = probe_mp4(out_mp4)
    return {"mp4_path": str(out_mp4), "voice_used": voice_used, "style": director_job["style"], **meta}
