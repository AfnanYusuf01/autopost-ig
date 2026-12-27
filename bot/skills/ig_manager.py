"""
Skill 4: Dual-Driver Instagram Manager
Switch cleanly via `IG_DRIVER=graph_api|instagrapi` in `.env`:
- GraphApiDriver (OFFICIAL, recommended, safe on VPS IP, Development Mode needs NO App Review for 1 own account)
- InstagrapiDriver (UNOFFICIAL, direct MP4 upload from disk, session.json persistence, built-in DM throttle)
"""
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from bot.config import Config
from bot.db import StudioDB

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"


class InstagramDriver(ABC):
    name: str = "base"

    @abstractmethod
    def check_connection(self) -> dict[str, Any]: ...

    @abstractmethod
    def publish_reel(self, mp4_path: Path, caption: str, cover_path: Path | None = None) -> dict[str, Any]: ...

    @abstractmethod
    def get_insights(self) -> dict[str, Any]: ...

    @abstractmethod
    def reply_comment(self, comment_id: str, text: str) -> dict[str, Any]: ...

    @abstractmethod
    def send_private_reply(self, comment_id: str, text: str) -> dict[str, Any]: ...


class GraphApiDriver(InstagramDriver):
    """Official Meta Instagram Graph API v21.0+."""

    name = "graph_api"

    def __init__(self, cfg: Config, db: StudioDB):
        self.cfg = cfg
        self.db = db

    def _req(self, method: str, url: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        encoded = urllib.parse.urlencode(data).encode("utf-8") if (data and method == "POST") else None
        if data and method == "GET":
            url = f"{url}?{urllib.parse.urlencode(data)}"
        req = urllib.request.Request(url, data=encoded, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")[:300]
            raise RuntimeError(f"Graph API HTTP {e.code}: {body}")

    def _require_creds(self) -> None:
        if not self.cfg.ig_user_id or not self.cfg.ig_access_token:
            raise RuntimeError("IG_USER_ID / IG_ACCESS_TOKEN belum diisi di .env")

    def check_connection(self) -> dict[str, Any]:
        self._require_creds()
        info = self._req(
            "GET",
            f"{GRAPH_API_BASE}/{self.cfg.ig_user_id}",
            {"fields": "id,username,followers_count,media_count", "access_token": self.cfg.ig_access_token},
        )
        return {"driver": self.name, "ok": True, **info}

    def get_publishing_limit(self) -> dict[str, Any]:
        """Check official Meta 24-hour rolling content_publishing_limit quota."""
        self._require_creds()
        try:
            res = self._req(
                "GET",
                f"{GRAPH_API_BASE}/{self.cfg.ig_user_id}/content_publishing_limit",
                {"fields": "quota_usage,config", "access_token": self.cfg.ig_access_token},
            )
            data = (res.get("data") or [{}])[0]
            cfg_obj = data.get("config") or {}
            return {
                "ok": True,
                "quota_usage": int(data.get("quota_usage", 0) or 0),
                "quota_total": int(cfg_obj.get("quota_total", 100) or 100),
            }
        except Exception as e:
            return {"ok": False, "quota_usage": 0, "quota_total": 100, "reason": str(e)[:140]}

    def publish_reel(self, mp4_path: Path, caption: str, cover_path: Path | None = None) -> dict[str, Any]:
        self._require_creds()
        if not self.cfg.public_base_url:
            raise RuntimeError("PUBLIC_BASE_URL wajib diisi untuk IG_DRIVER=graph_api (agar Meta bisa menarik file MP4)")
        if not mp4_path.exists():
            raise FileNotFoundError(str(mp4_path))

        limit = self.get_publishing_limit()
        if limit.get("ok") and int(limit.get("quota_usage", 0)) >= 90:
            raise RuntimeError(f"Kuota publish Meta 24 jam hampir penuh ({limit['quota_usage']}/{limit['quota_total']})")

        token = secrets.token_urlsafe(18)
        cover_token = ""
        self.db.register_temp_media(token, str(mp4_path), ttl_sec=1800)
        video_url = f"{self.cfg.public_base_url}/media/{token}.mp4"
        media_payload: dict[str, Any] = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": self.cfg.ig_access_token,
        }
        if cover_path and cover_path.exists() and (cover_path.stat().st_size < 8 * 1024 * 1024):
            cover_token = secrets.token_urlsafe(18)
            self.db.register_temp_media(cover_token, str(cover_path), ttl_sec=1800)
            media_payload["cover_url"] = f"{self.cfg.public_base_url}/media/{cover_token}.jpg"
        else:
            media_payload["thumb_offset"] = "2000"

        try:
            container = self._req(
                "POST",
                f"{GRAPH_API_BASE}/{self.cfg.ig_user_id}/media",
                media_payload,
            )
            creation_id = container["id"]

            # Poll container processing status (max ~4 min)
            for _ in range(24):
                status = self._req(
                    "GET",
                    f"{GRAPH_API_BASE}/{creation_id}",
                    {"fields": "status_code,status", "access_token": self.cfg.ig_access_token},
                )
                code = status.get("status_code")
                if code == "FINISHED":
                    break
                if code in ("ERROR", "EXPIRED"):
                    raise RuntimeError(f"Reels container failed: {status}")
                time.sleep(10)

            pub = self._req(
                "POST",
                f"{GRAPH_API_BASE}/{self.cfg.ig_user_id}/media_publish",
                {"creation_id": creation_id, "access_token": self.cfg.ig_access_token},
            )
            return {
                "driver": self.name,
                "media_id": pub.get("id"),
                "status": "published",
                "cover_used": bool(cover_token),
            }
        finally:
            self.db.delete_temp_media(token)
            if cover_token:
                self.db.delete_temp_media(cover_token)

    def get_insights(self) -> dict[str, Any]:
        self._require_creds()
        prof = self.check_connection()
        media = self._req(
            "GET",
            f"{GRAPH_API_BASE}/{self.cfg.ig_user_id}/media",
            {
                "fields": "id,caption,like_count,comments_count,media_type,media_product_type,timestamp,permalink",
                "limit": "10",
                "access_token": self.cfg.ig_access_token,
            },
        )
        posts = media.get("data", [])
        insights_available = False
        total_views = 0
        total_reach = 0
        for p in posts:
            mid = str(p.get("id", ""))
            if not mid:
                continue
            ins = self.fetch_media_insights_optional(mid)
            p["insights"] = ins
            if ins.get("available"):
                insights_available = True
                total_views += int(ins.get("views") or 0)
                total_reach += int(ins.get("reach") or 0)

        summary = {
            "username": prof.get("username"),
            "followers": int(prof.get("followers_count", 0) or 0),
            "media_count": int(prof.get("media_count", 0) or 0),
            "insights_available": insights_available,
            "total_views_recent": total_views if insights_available else None,
            "total_reach_recent": total_reach if insights_available else None,
            "recent_posts": posts,
        }
        self.db.save_insights(summary["followers"], total_reach, summary)
        return summary

    def fetch_media_insights_optional(self, media_id: str) -> dict[str, Any]:
        """Try fetching per-media insights; degrade gracefully if instagram_manage_insights is missing."""
        self._require_creds()
        try:
            res = self._req(
                "GET",
                f"{GRAPH_API_BASE}/{media_id}/insights",
                {
                    "metric": "views,reach,saved,shares,total_interactions",
                    "access_token": self.cfg.ig_access_token,
                },
            )
            out: dict[str, Any] = {"available": True}
            for item in res.get("data", []):
                name = item.get("name")
                vals = item.get("values") or []
                if name and vals:
                    out[name] = vals[0].get("value")
            return out
        except Exception as e:
            return {"available": False, "reason": str(e)[:140]}

    def fetch_media_comments(self, media_id: str, limit: int = 25) -> list[dict[str, Any]]:
        """Poll recent comments on a Reel/post for reliable Auto-DM without relying on Meta webhook push."""
        self._require_creds()
        res = self._req(
            "GET",
            f"{GRAPH_API_BASE}/{media_id}/comments",
            {
                "fields": "id,text,username,timestamp",
                "limit": str(limit),
                "access_token": self.cfg.ig_access_token,
            },
        )
        return list(res.get("data", []))

    def reply_comment(self, comment_id: str, text: str) -> dict[str, Any]:
        self._require_creds()
        return self._req(
            "POST",
            f"{GRAPH_API_BASE}/{comment_id}/replies",
            {"message": text, "access_token": self.cfg.ig_access_token},
        )

    def send_private_reply(self, comment_id: str, text: str) -> dict[str, Any]:
        self._require_creds()
        body = json.dumps({"recipient": {"comment_id": comment_id}, "message": {"text": text}}).encode("utf-8")
        req = urllib.request.Request(
            f"{GRAPH_API_BASE}/{self.cfg.ig_user_id}/messages?access_token={urllib.parse.quote(self.cfg.ig_access_token)}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read().decode("utf-8"))
        self.db.record_dm_sent()
        return res

    def refresh_long_lived_token(self) -> dict[str, Any]:
        """Exchange current Meta token for a fresh 60-day long-lived token and save it safely into .env."""
        import re
        if not (self.cfg.meta_app_id and self.cfg.meta_app_secret and self.cfg.ig_access_token):
            raise RuntimeError("META_APP_ID, META_APP_SECRET, dan IG_ACCESS_TOKEN wajib diisi di .env")

        res = self._req(
            "GET",
            f"{GRAPH_API_BASE}/oauth/access_token",
            {
                "grant_type": "fb_exchange_token",
                "client_id": self.cfg.meta_app_id,
                "client_secret": self.cfg.meta_app_secret,
                "fb_exchange_token": self.cfg.ig_access_token,
            },
        )
        new_token = res.get("access_token")
        if not new_token:
            raise RuntimeError("Meta tidak mengembalikan access_token baru.")
        expires_in_s = int(res.get("expires_in", 60 * 86400))

        env_path = self.cfg.root / ".env"
        if env_path.exists():
            txt = env_path.read_text(encoding="utf-8")
            if re.search(r"^IG_ACCESS_TOKEN=", txt, flags=re.M):
                txt = re.sub(r"^IG_ACCESS_TOKEN=.*$", f"IG_ACCESS_TOKEN={new_token}", txt, flags=re.M)
            else:
                txt += f"\nIG_ACCESS_TOKEN={new_token}\n"
            env_path.write_text(txt, encoding="utf-8")
            env_path.chmod(0o600)

        return {
            "driver": self.name,
            "ok": True,
            "expires_in_days": round(expires_in_s / 86400, 1),
            "env_updated": env_path.exists(),
        }


class InstagrapiDriver(InstagramDriver):
    """Unofficial instagrapi driver (direct disk upload, persistent session.json, safe throttle)."""

    name = "instagrapi"

    def __init__(self, cfg: Config, db: StudioDB):
        self.cfg = cfg
        self.db = db
        self._client = None

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            from instagrapi import Client
        except ImportError as e:
            raise RuntimeError("Package `instagrapi` belum terinstall. Jalankan: uv pip install instagrapi pillow") from e

        cl = Client()
        if self.cfg.ig_proxy:
            cl.set_proxy(self.cfg.ig_proxy)

        sess_path = Path(self.cfg.ig_session_file)
        if not sess_path.is_absolute():
            sess_path = self.cfg.root / sess_path

        if sess_path.exists():
            cl.load_settings(str(sess_path))
            sid = (cl.get_settings().get("authorization_data") or {}).get("sessionid")
            if sid:
                try:
                    cl.login_by_sessionid(sid)
                    cl.account_info()
                    self._client = cl
                    return cl
                except Exception:
                    pass
            if self.cfg.ig_username and self.cfg.ig_password:
                cl.login(self.cfg.ig_username, self.cfg.ig_password)
                cl.dump_settings(str(sess_path))
                sess_path.chmod(0o600)
                self._client = cl
                return cl
            raise RuntimeError("Sesi `data/ig_session.json` kedaluwarsa. Jalankan ulang: uv run python3 -m bot.cli ig-login")

        if not self.cfg.ig_username or not self.cfg.ig_password:
            raise RuntimeError("Belum login Instagram. Jalankan: uv run python3 -m bot.cli ig-login")

        code = ""
        if self.cfg.ig_totp_secret:
            code = cl.totp_generate_code(self.cfg.ig_totp_secret)
        cl.login(self.cfg.ig_username, self.cfg.ig_password, verification_code=code)
        sess_path.parent.mkdir(parents=True, exist_ok=True)
        cl.dump_settings(str(sess_path))
        sess_path.chmod(0o600)
        self._client = cl
        return cl

    def login_interactive(self) -> dict[str, Any]:
        """Interactive terminal login saving session cookies securely to ig_session.json (no plaintext password needed in .env)."""
        import getpass
        from instagrapi import Client
        from instagrapi.exceptions import TwoFactorRequired

        cl = Client()
        if self.cfg.ig_proxy:
            cl.set_proxy(self.cfg.ig_proxy)

        def _challenge_handler(username: str, choice=None):
            return input(f"Masukkan kode verifikasi email/SMS untuk @{username}: ").strip()

        cl.challenge_code_handler = _challenge_handler

        username = (self.cfg.ig_username or input("Username IG: ")).strip().lstrip("@")
        password = getpass.getpass("Password IG (tersembunyi): ")
        if not username or not password:
            raise RuntimeError("Username dan password wajib diisi.")

        try:
            cl.login(username, password)
        except TwoFactorRequired:
            totp_code = input("Masukkan kode 2FA (6 digit dari Authenticator/SMS): ").strip()
            cl.login(username, password, verification_code=totp_code)

        sess_path = Path(self.cfg.ig_session_file)
        if not sess_path.is_absolute():
            sess_path = self.cfg.root / sess_path
        sess_path.parent.mkdir(parents=True, exist_ok=True)
        cl.dump_settings(str(sess_path))
        sess_path.chmod(0o600)

        info = cl.account_info()
        self._client = cl
        return {
            "driver": self.name,
            "ok": True,
            "username": info.username,
            "user_id": str(info.pk),
            "session_file": str(sess_path),
        }

    def check_connection(self) -> dict[str, Any]:
        cl = self._get_client()
        info = cl.account_info()
        return {"driver": self.name, "ok": True, "username": info.username, "user_id": str(info.pk)}

    def publish_reel(self, mp4_path: Path, caption: str, cover_path: Path | None = None) -> dict[str, Any]:
        if not mp4_path.exists():
            raise FileNotFoundError(str(mp4_path))
        cl = self._get_client()
        kwargs: dict[str, Any] = {"caption": caption}
        if cover_path and cover_path.exists():
            kwargs["thumbnail"] = cover_path
        media = cl.clip_upload(mp4_path, **kwargs)
        return {"driver": self.name, "media_id": str(media.pk), "code": media.code, "status": "published"}

    def get_insights(self) -> dict[str, Any]:
        cl = self._get_client()
        info = cl.account_info()
        u = cl.user_info(info.pk)
        medias = cl.user_medias(u.pk, amount=5)
        recent = [{"id": str(m.pk), "like_count": m.like_count, "comments_count": m.comment_count, "play_count": getattr(m, "play_count", 0)} for m in medias]
        summary = {"username": u.username, "followers": u.follower_count, "media_count": u.media_count, "recent_posts": recent}
        self.db.save_insights(int(u.follower_count or 0), 0, summary)
        return summary

    def reply_comment(self, comment_id: str, text: str) -> dict[str, Any]:
        # Note: safe placeholder requiring media_id context; avoid rapid automated comment spam
        return {"driver": self.name, "ok": False, "note": "Gunakan IG_DRIVER=graph_api untuk auto-reply komentar aman."}

    def send_private_reply(self, comment_id: str, text: str) -> dict[str, Any]:
        if self.db.count_recent_dms(3600) >= self.cfg.ig_max_dms_per_hour:
            return {"driver": self.name, "ok": False, "note": f"Rate limit tercapai ({self.cfg.ig_max_dms_per_hour} DM/jam)."}
        return {"driver": self.name, "ok": False, "note": "Private Reply DM komentar hanya resmi tersedia di IG_DRIVER=graph_api."}


def get_ig_driver(cfg: Config, db: StudioDB) -> InstagramDriver:
    if cfg.ig_driver == "instagrapi":
        return InstagrapiDriver(cfg, db)
    return GraphApiDriver(cfg, db)
