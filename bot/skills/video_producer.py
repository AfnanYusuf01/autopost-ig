"""
Skill 3b: Video Producer Skill
Builds audio + timing -> writes renderer/src/data/render_job.json -> executes Remotion CLI -> validates MP4 & audio levels.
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


def qa_check_mp4(mp4_path: Path) -> dict[str, Any]:
    """Run ffprobe + ffmpeg volumedetect QA on rendered MP4."""
    meta = probe_mp4(mp4_path)
    mean_db = None
    max_db = None
    try:
        proc = subprocess.run(
            ["ffmpeg", "-i", str(mp4_path), "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", proc.stderr or "")
        m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", proc.stderr or "")
        if m_mean:
            mean_db = float(m_mean.group(1))
        if m_max:
            max_db = float(m_max.group(1))
    except Exception:
        pass

    ok = (
        meta.get("width") == 1080
        and meta.get("height") == 1920
        and float(meta.get("duration_s") or 0) >= 15.0
        and (mean_db is None or (-24.0 <= mean_db <= -10.0))
    )
    return {**meta, "mean_volume_db": mean_db, "max_volume_db": max_db, "qa_ok": ok}


def probe_mp4(mp4_path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size",
            "-show_entries",
            "stream=codec_name,width,height,r_frame_rate",
            "-of",
            "json",
            str(mp4_path),
        ],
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
        [
            "ffmpeg",
            "-y",
            "-i",
            str(mp4_path),
            "-vf",
            "scale=720:-2",
            "-c:v",
            "libx264",
            "-crf",
            "24",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(preview),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return preview


def render_cover_jpg(cfg: Config, out_jpg: Path, style_override: str | None = None) -> Path:
    """Render 1080x1920 JPEG cover (center 1:1 grid safe zone, < 8 MB) via Remotion ReelCover."""
    cmd = [
        "npx",
        "remotion",
        "still",
        "src/index.ts",
        "ReelCover",
        str(out_jpg),
        "--frame=0",
        "--image-format=jpeg",
        "--jpeg-quality=92",
        f"--gl={cfg.remotion_gl}",
    ]
    if style_override:
        cmd.append(f'--props={json.dumps({"styleOverride": style_override})}')
    if cfg.chromium_executable and Path(cfg.chromium_executable).exists():
        cmd.append(f"--browser-executable={cfg.chromium_executable}")

    subprocess.run(cmd, cwd=str(cfg.renderer_dir), check=True)
    if not out_jpg.exists():
        raise RuntimeError(f"Cover render missing: {out_jpg}")
    size_mb = out_jpg.stat().st_size / (1024 * 1024)
    if size_mb >= 8.0:
        raise RuntimeError(f"Cover JPEG exceeds Meta 8 MB limit: {size_mb:.2f} MB")
    return out_jpg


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
    out_cover = out_mp4.with_name(f"{out_mp4.stem}_cover.jpg")

    audio_mp3 = cfg.renderer_dir / "public" / "audio" / "master_mix.mp3"
    render_job, voice_used = build_audio_and_render_job(
        cfg,
        director_job,
        audio_mp3,
        voice_file=voice_file,
        voice_name=voice_name,
    )

    job_json = cfg.renderer_dir / "src" / "data" / "render_job.json"
    job_json.write_text(json.dumps(render_job, ensure_ascii=False, indent=2), encoding="utf-8")

    # Render high-CTR 1080x1920 cover thumbnail (center 1:1 grid safe)
    render_cover_jpg(cfg, out_cover)

    cmd = [
        "npx",
        "remotion",
        "render",
        "src/index.ts",
        "MultiStyleReels",
        str(out_mp4),
        f"--gl={cfg.remotion_gl}",
        f"--concurrency={cfg.remotion_concurrency}",
        "--codec=h264",
        "--crf=18",
    ]
    if cfg.chromium_executable and Path(cfg.chromium_executable).exists():
        cmd.append(f"--browser-executable={cfg.chromium_executable}")

    subprocess.run(cmd, cwd=str(cfg.renderer_dir), check=True)
    meta = qa_check_mp4(out_mp4)
    return {
        "mp4_path": str(out_mp4),
        "cover_path": str(out_cover),
        "voice_used": voice_used,
        "style": director_job["style"],
        **meta,
    }
