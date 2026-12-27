"""Central configuration loader — 100% Antigravity CLI (`agy`) powered, zero GEMINI_API_KEY required."""
import os
import shutil
import socket
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Force IPv4 so external HTTP calls never stall on broken IPv6 routes
_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    return _orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)


socket.getaddrinfo = _ipv4_getaddrinfo

STUDIO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(STUDIO_ROOT / ".env", override=False)


def _resolve_agy_bin(raw: str) -> str:
    found = shutil.which(raw)
    if found:
        return found
    home_bin = Path.home() / ".local" / "bin" / "agy"
    if home_bin.exists():
        return str(home_bin)
    return raw


def _resolve_chromium(raw: str) -> str:
    val = raw.strip()
    if val:
        return val
    for candidate in ("/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome"):
        if Path(candidate).exists():
            return candidate
    return ""


def _parse_bool(raw: str, default: bool = False) -> bool:
    val = raw.strip().lower()
    if not val:
        return default
    return val in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Config:
    root: Path = STUDIO_ROOT
    renderer_dir: Path = STUDIO_ROOT / "renderer"
    out_dir: Path = STUDIO_ROOT / "out"
    data_dir: Path = STUDIO_ROOT / "data"
    public_media_dir: Path = STUDIO_ROOT / "data" / "public_media"
    bio_covers_dir: Path = STUDIO_ROOT / "data" / "bio_covers"

    # Antigravity CLI (`agy`) — uses your signed-in Antigravity account, NO GEMINI_API_KEY needed!
    agy_bin: str = _resolve_agy_bin(os.getenv("AGY_BIN", "agy").strip())
    agy_model: str = os.getenv("AGY_MODEL", "gemini-helium-medium").strip()
    agy_effort: str = os.getenv("AGY_EFFORT", "low").strip()
    agy_timeout: int = int(os.getenv("AGY_TIMEOUT", "120") or "120")

    # Local / Free zero-key audio stack
    edge_tts_voice: str = os.getenv("EDGE_TTS_VOICE", "id-ID-ArdiNeural").strip()
    whisper_model: str = os.getenv("WHISPER_MODEL", "base").strip()

    # Brand
    brand_handle: str = os.getenv("BRAND_HANDLE", "@devtips.ai").strip()
    brand_niche: str = os.getenv(
        "BRAND_NICHE",
        "AI tools, repo GitHub viral, teknologi, model AI terbaru, bug/CVE internasional, dan produktivitas developer",
    ).strip()

    # Public Bio Resource Hub
    bio_public_url: str = os.getenv("BIO_PUBLIC_URL", "https://devnan.161-97-88-73.sslip.io").strip().rstrip("/")
    bio_display_name: str = os.getenv("BIO_DISPLAY_NAME", "@dev.nan_ · Afnan Yusuf").strip()
    bio_tagline: str = os.getenv("BIO_TAGLINE", "Kurasi Repo GitHub Viral, Berita AI & Dev Automation").strip()
    bio_ig_url: str = os.getenv("BIO_IG_URL", "").strip()

    # Telegram interactive bot (optional, polling)
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    admin_telegram_id: int = int(os.getenv("ADMIN_TELEGRAM_ID", "0") or "0")
    daily_digest_time: str = os.getenv("DAILY_DIGEST_TIME", "").strip()

    # Push-only Telegram notifications (zero polling conflict with other bots!)
    notify_telegram_bot_token: str = (
        os.getenv("NOTIFY_TELEGRAM_BOT_TOKEN", "").strip() or os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    )
    notify_telegram_chat_id: str = (
        os.getenv("NOTIFY_TELEGRAM_CHAT_ID", "").strip() or os.getenv("ADMIN_TELEGRAM_ID", "").strip()
    )

    # Autonomous 90-day Growth Autopilot
    timezone: str = os.getenv("TZ", "Asia/Jakarta").strip() or "Asia/Jakarta"
    daily_min_posts: int = int(os.getenv("DAILY_MIN_POSTS", "5") or "5")
    daily_max_posts: int = int(os.getenv("DAILY_MAX_POSTS", "6") or "6")
    auto_ramp_up: bool = _parse_bool(os.getenv("AUTO_RAMP_UP", "true"), True)
    min_publish_gap_minutes: int = int(os.getenv("MIN_PUBLISH_GAP_MINUTES", "180") or "180")
    media_retention_days: int = int(os.getenv("MEDIA_RETENTION_DAYS", "14") or "14")
    auto_publish_mode: str = os.getenv("AUTO_PUBLISH_MODE", "auto").strip().lower() or "auto"
    publish_slots_wib: str = os.getenv("PUBLISH_SLOTS_WIB", "07:00,10:00,13:00,16:00,19:00,22:00").strip() or "07:00,10:00,13:00,16:00,19:00,22:00"
    auto_dm_poll_enabled: bool = _parse_bool(os.getenv("AUTO_DM_POLL_ENABLED", "true"), True)

    # Web Dashboard auth token
    dashboard_token: str = os.getenv("DASHBOARD_TOKEN", "").strip()

    # Remotion rendering
    remotion_gl: str = os.getenv("REMOTION_GL", "swangle").strip()
    remotion_concurrency: int = int(os.getenv("REMOTION_CONCURRENCY", "1") or "1")
    chromium_executable: str = _resolve_chromium(os.getenv("CHROMIUM_EXECUTABLE", ""))

    # Instagram dual-driver
    ig_driver: str = os.getenv("IG_DRIVER", "graph_api").strip().lower()
    ig_user_id: str = os.getenv("IG_USER_ID", "").strip()
    ig_access_token: str = os.getenv("IG_ACCESS_TOKEN", "").strip()
    meta_app_id: str = os.getenv("META_APP_ID", "").strip()
    meta_app_secret: str = os.getenv("META_APP_SECRET", "").strip()
    meta_webhook_verify_token: str = os.getenv("META_WEBHOOK_VERIFY_TOKEN", "changeme").strip()
    public_base_url: str = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")

    # Unofficial instagrapi
    ig_username: str = os.getenv("IG_USERNAME", "").strip()
    ig_password: str = os.getenv("IG_PASSWORD", "").strip()
    ig_totp_secret: str = os.getenv("IG_TOTP_SECRET", "").strip()
    ig_proxy: str = os.getenv("IG_PROXY", "").strip()
    ig_session_file: str = os.getenv("IG_SESSION_FILE", "data/ig_session.json").strip()
    ig_max_dms_per_hour: int = int(os.getenv("IG_MAX_DMS_PER_HOUR", "15") or "15")

    # Server
    webhook_port: int = int(os.getenv("WEBHOOK_PORT", "8080") or "8080")
    db_path: str = os.getenv("DATABASE_PATH", "data/studio.db").strip()


def load_config() -> Config:
    cfg = Config()
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    cfg.public_media_dir.mkdir(parents=True, exist_ok=True)
    cfg.bio_covers_dir.mkdir(parents=True, exist_ok=True)
    return cfg
