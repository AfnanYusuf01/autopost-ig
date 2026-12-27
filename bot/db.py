"""SQLite state store for jobs, Auto-DM rules, temp media tokens, insights, research, metrics, and cron logs."""
import json
import re
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo


CATEGORY_SEARCH_ALIASES: dict[str, str] = {
    "viral_repo": "repo github open source repository opensource kode code",
    "breaking_tech": "berita ai tech model update news terbaru",
    "bug_cve": "bug cve security kerentanan celah exploit",
    "ai_tool": "ai tool tools produktivitas automation",
    "dev_workflow": "dev tips workflow developer tutorial",
}

_URL_RE = re.compile(r"https?://[^\s<>'\"\)\]]+")


def _extract_domain(url: str) -> str:
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlparse(raw)
        host = (parsed.netloc or "").lower()
        if host.startswith("www."):
            host = host[4:]
        path = (parsed.path or "").strip("/")
        if host == "github.com" and path:
            parts = path.split("/")
            if len(parts) >= 2:
                return f"{host}/{parts[0]}/{parts[1]}"
        return host or raw[:48]
    except Exception:
        return ""


def _build_search_text(
    title: str = "",
    summary: str = "",
    dm_keyword: str = "",
    source_url: str = "",
    source_domain: str = "",
    category: str = "",
    hashtags: str = "",
    narration_blob: str = "",
) -> str:
    alias = CATEGORY_SEARCH_ALIASES.get(category, "")
    raw = " ".join([title, summary, dm_keyword, source_url, source_domain, category, alias, hashtags, narration_blob])
    return re.sub(r"\s+", " ", raw).strip().lower()


def _first_http_url(text: str) -> str:
    for m in _URL_RE.finditer(str(text or "")):
        candidate = m.group(0).rstrip(".,;:")
        if "instagram.com/reel/" in candidate.lower():
            continue
        return candidate
    return ""


def _clean_summary_from_job(caption: str, first_narration: str) -> str:
    lines: list[str] = []
    for raw_line in str(caption or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()
        if line.startswith("#") or "arsip semua link repo" in low or "link di bio" in low or "komen " in low:
            continue
        lines.append(line)
        if len(" ".join(lines)) >= 140 or len(lines) >= 2:
            break
    chosen = " ".join(lines).strip() or str(first_narration or "").strip()
    if len(chosen) > 180:
        chosen = chosen[:177].rsplit(" ", 1)[0].rstrip(".,;:") + "..."
    return chosen


class StudioDB:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    style TEXT NOT NULL,
                    director_json TEXT NOT NULL,
                    caption TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'draft',
                    mp4_path TEXT DEFAULT '',
                    ig_media_id TEXT DEFAULT '',
                    scheduled_at REAL DEFAULT NULL,
                    category TEXT DEFAULT 'viral_repo',
                    preview_token TEXT DEFAULT '',
                    permalink TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS auto_dm_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    keyword TEXT UNIQUE NOT NULL,
                    reply_comment TEXT NOT NULL,
                    dm_text TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    hit_count INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS insights_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fetched_at REAL NOT NULL,
                    followers INTEGER DEFAULT 0,
                    reach INTEGER DEFAULT 0,
                    summary_json TEXT DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS temp_media (
                    token TEXT PRIMARY KEY,
                    file_path TEXT NOT NULL,
                    expires_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dm_throttle (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sent_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS daily_research (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_date TEXT NOT NULL,
                    source_summary_json TEXT DEFAULT '{}',
                    pitches_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS post_metrics_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    media_id TEXT NOT NULL,
                    fetched_at REAL NOT NULL,
                    followers INTEGER DEFAULT 0,
                    likes INTEGER DEFAULT 0,
                    comments INTEGER DEFAULT 0,
                    views INTEGER DEFAULT NULL,
                    reach INTEGER DEFAULT NULL,
                    saved INTEGER DEFAULT NULL,
                    shares INTEGER DEFAULT NULL,
                    permalink TEXT DEFAULT '',
                    caption_preview TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS handled_comments (
                    comment_id TEXT PRIMARY KEY,
                    media_id TEXT NOT NULL,
                    keyword TEXT DEFAULT '',
                    handled_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cron_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    summary TEXT DEFAULT '',
                    detail_json TEXT DEFAULT '{}',
                    started_at REAL NOT NULL,
                    finished_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS growth_lessons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at REAL NOT NULL,
                    category TEXT DEFAULT 'general',
                    lesson_text TEXT NOT NULL,
                    metrics_json TEXT DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS bio_resources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id INTEGER UNIQUE,
                    title TEXT NOT NULL,
                    summary TEXT DEFAULT '',
                    source_url TEXT DEFAULT '',
                    source_domain TEXT DEFAULT '',
                    category TEXT DEFAULT 'viral_repo',
                    dm_keyword TEXT DEFAULT '',
                    hashtags TEXT DEFAULT '',
                    search_text TEXT DEFAULT '',
                    ig_permalink TEXT DEFAULT '',
                    cover_filename TEXT DEFAULT '',
                    is_published INTEGER NOT NULL DEFAULT 0,
                    is_pinned INTEGER NOT NULL DEFAULT 0,
                    is_hidden INTEGER NOT NULL DEFAULT 0,
                    click_count INTEGER NOT NULL DEFAULT 0,
                    published_at REAL DEFAULT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS contact_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    contact_info TEXT NOT NULL,
                    category TEXT DEFAULT 'Lainnya',
                    message TEXT NOT NULL,
                    ip_hash TEXT DEFAULT '',
                    notified INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );
                """
            )
            # Safe additive migrations for older studio.db files
            existing_cols = {r["name"] for r in c.execute("PRAGMA table_info(jobs)").fetchall()}
            for col_name, col_def in (
                ("category", "TEXT DEFAULT 'viral_repo'"),
                ("preview_token", "TEXT DEFAULT ''"),
                ("cover_path", "TEXT DEFAULT ''"),
                ("cover_token", "TEXT DEFAULT ''"),
                ("permalink", "TEXT DEFAULT ''"),
                ("notes", "TEXT DEFAULT ''"),
            ):
                if col_name not in existing_cols:
                    c.execute(f"ALTER TABLE jobs ADD COLUMN {col_name} {col_def}")

    # --- Jobs ---
    def create_job(
        self,
        topic: str,
        style: str,
        director: dict[str, Any],
        caption: str = "",
        status: str = "draft",
        category: str = "viral_repo",
        notes: str = "",
    ) -> int:
        now = time.time()
        with self._conn() as c:
            cur = c.execute(
                """
                INSERT INTO jobs (topic, style, director_json, caption, status, category, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (topic, style, json.dumps(director, ensure_ascii=False), caption, status, category, notes, now, now),
            )
            return int(cur.lastrowid)

    def get_job(self, job_id: int) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["director"] = json.loads(d["director_json"])
            return d

    def get_job_by_preview_token(self, token: str) -> dict[str, Any] | None:
        if not token:
            return None
        with self._conn() as c:
            row = c.execute("SELECT * FROM jobs WHERE preview_token = ? ORDER BY id DESC LIMIT 1", (token,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["director"] = json.loads(d["director_json"])
            return d

    def update_job(self, job_id: int, **fields: Any) -> None:
        if "director" in fields:
            fields["director_json"] = json.dumps(fields.pop("director"), ensure_ascii=False)
        fields["updated_at"] = time.time()
        cols = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [job_id]
        with self._conn() as c:
            c.execute(f"UPDATE jobs SET {cols} WHERE id = ?", vals)

    def list_jobs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute(
                """
                SELECT id, topic, style, status, category, mp4_path, preview_token,
                       cover_path, cover_token, ig_media_id, permalink, scheduled_at, notes,
                       created_at, updated_at
                FROM jobs ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_last_published_timestamp(self) -> float | None:
        with self._conn() as c:
            row = c.execute(
                "SELECT MAX(updated_at) AS ts FROM jobs WHERE status = 'published'"
            ).fetchone()
            return float(row["ts"]) if (row and row["ts"]) else None

    def get_oldest_published_timestamp(self) -> float | None:
        with self._conn() as c:
            row = c.execute(
                "SELECT MIN(created_at) AS ts FROM jobs WHERE status = 'published'"
            ).fetchone()
            return float(row["ts"]) if (row and row["ts"]) else None

    def list_old_published_jobs(self, days: int = 14) -> list[dict[str, Any]]:
        cutoff = time.time() - (days * 86400.0)
        with self._conn() as c:
            rows = c.execute(
                "SELECT id, mp4_path, cover_path FROM jobs WHERE status = 'published' AND updated_at < ? AND (mp4_path != '' OR cover_path != '')",
                (cutoff,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_due_scheduled_jobs(self) -> list[dict[str, Any]]:
        now = time.time()
        with self._conn() as c:
            rows = c.execute(
                """
                SELECT * FROM jobs
                WHERE status IN ('scheduled', 'ready_scheduled')
                  AND scheduled_at IS NOT NULL
                  AND scheduled_at <= ?
                ORDER BY scheduled_at ASC
                """,
                (now,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["director"] = json.loads(d["director_json"])
                out.append(d)
            return out

    def list_ready_jobs_for_date(self, date_str: str, tz_name: str = "Asia/Jakarta") -> list[dict[str, Any]]:
        tz = ZoneInfo(tz_name)
        y, m, d = [int(x) for x in date_str.split("-")]
        start_ts = datetime(y, m, d, 0, 0, 0, tzinfo=tz).timestamp()
        end_ts = start_ts + 86400.0
        with self._conn() as c:
            rows = c.execute(
                """
                SELECT * FROM jobs
                WHERE status IN ('ready_scheduled', 'scheduled', 'rendered', 'published')
                  AND (
                        (created_at >= ? AND created_at < ?)
                     OR (scheduled_at IS NOT NULL AND scheduled_at >= ? AND scheduled_at < ?)
                  )
                ORDER BY COALESCE(scheduled_at, created_at) ASC
                """,
                (start_ts, end_ts, start_ts, end_ts),
            ).fetchall()
            out = []
            for r in rows:
                row_d = dict(r)
                row_d["director"] = json.loads(row_d["director_json"])
                out.append(row_d)
            return out

    def list_recent_topics(self, days: int = 21) -> list[str]:
        cutoff = time.time() - (days * 86400.0)
        with self._conn() as c:
            rows = c.execute(
                "SELECT topic FROM jobs WHERE created_at >= ? ORDER BY id DESC LIMIT 60",
                (cutoff,),
            ).fetchall()
            return [str(r["topic"]) for r in rows]

    def get_last_job_style(self) -> str | None:
        with self._conn() as c:
            row = c.execute("SELECT style FROM jobs ORDER BY id DESC LIMIT 1").fetchone()
            return str(row["style"]) if row else None

    # --- Auto-DM Rules ---
    def upsert_dm_rule(self, keyword: str, dm_text: str, reply_comment: str = "Cek DM ya, sudah aku kirim! 📩") -> None:
        kw = keyword.strip().upper()
        with self._conn() as c:
            c.execute(
                """
                INSERT INTO auto_dm_rules (keyword, reply_comment, dm_text, active, created_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(keyword) DO UPDATE SET dm_text = excluded.dm_text, reply_comment = excluded.reply_comment, active = 1
                """,
                (kw, reply_comment, dm_text, time.time()),
            )

    def list_dm_rules(self) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM auto_dm_rules ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def match_dm_rule(self, comment_text: str) -> dict[str, Any] | None:
        text_up = comment_text.upper()
        for rule in self.list_dm_rules():
            if rule["active"] and rule["keyword"] in text_up:
                with self._conn() as c:
                    c.execute("UPDATE auto_dm_rules SET hit_count = hit_count + 1 WHERE id = ?", (rule["id"],))
                return rule
        return None

    def count_recent_dms(self, window_sec: float = 3600.0) -> int:
        cutoff = time.time() - window_sec
        with self._conn() as c:
            row = c.execute("SELECT COUNT(*) FROM dm_throttle WHERE sent_at >= ?", (cutoff,)).fetchone()
            return int(row[0]) if row else 0

    def record_dm_sent(self) -> None:
        with self._conn() as c:
            c.execute("INSERT INTO dm_throttle (sent_at) VALUES (?)", (time.time(),))

    # --- Handled Comments (for polling Auto-DM) ---
    def is_comment_handled(self, comment_id: str) -> bool:
        with self._conn() as c:
            row = c.execute("SELECT 1 FROM handled_comments WHERE comment_id = ?", (str(comment_id),)).fetchone()
            return row is not None

    def mark_comment_handled(self, comment_id: str, media_id: str, keyword: str = "") -> None:
        with self._conn() as c:
            c.execute(
                "INSERT OR IGNORE INTO handled_comments (comment_id, media_id, keyword, handled_at) VALUES (?, ?, ?, ?)",
                (str(comment_id), str(media_id), keyword, time.time()),
            )

    def count_handled_comments_today(self, tz_name: str = "Asia/Jakarta") -> int:
        now = datetime.now(ZoneInfo(tz_name))
        start_ts = datetime(now.year, now.month, now.day, 0, 0, 0, tzinfo=ZoneInfo(tz_name)).timestamp()
        with self._conn() as c:
            row = c.execute(
                "SELECT COUNT(*) FROM handled_comments WHERE handled_at >= ? AND keyword != ''",
                (start_ts,),
            ).fetchone()
            return int(row[0]) if row else 0

    # --- Temp Media Tokens for Meta Graph API & Online Player ---
    def register_temp_media(self, token: str, file_path: str, ttl_sec: float = 3600.0) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO temp_media (token, file_path, expires_at) VALUES (?, ?, ?)",
                (token, file_path, time.time() + ttl_sec),
            )

    def get_temp_media(self, token: str) -> str | None:
        with self._conn() as c:
            row = c.execute("SELECT file_path, expires_at FROM temp_media WHERE token = ?", (token,)).fetchone()
            if not row or row["expires_at"] < time.time():
                return None
            return str(row["file_path"])

    def delete_temp_media(self, token: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM temp_media WHERE token = ?", (token,))

    # --- Daily Research ---
    def save_daily_research(self, run_date: str, source_summary: dict[str, Any], pitches_payload: dict[str, Any]) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO daily_research (run_date, source_summary_json, pitches_json, created_at) VALUES (?, ?, ?, ?)",
                (run_date, json.dumps(source_summary, ensure_ascii=False), json.dumps(pitches_payload, ensure_ascii=False), time.time()),
            )
            return int(cur.lastrowid)

    def get_latest_research(self) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM daily_research ORDER BY id DESC LIMIT 1").fetchone()
            if not row:
                return None
            d = dict(row)
            d["source_summary"] = json.loads(d["source_summary_json"])
            d["payload"] = json.loads(d["pitches_json"])
            return d

    # --- Insights & Per-Post Snapshots ---
    def save_insights(self, followers: int, reach: int, summary: dict[str, Any]) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO insights_history (fetched_at, followers, reach, summary_json) VALUES (?, ?, ?, ?)",
                (time.time(), followers, reach, json.dumps(summary, ensure_ascii=False)),
            )

    def get_latest_insights(self) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM insights_history ORDER BY id DESC LIMIT 1").fetchone()
            if not row:
                return None
            d = dict(row)
            d["summary"] = json.loads(d["summary_json"])
            return d

    def save_post_snapshot(
        self,
        media_id: str,
        followers: int,
        likes: int,
        comments: int,
        views: int | None = None,
        reach: int | None = None,
        saved: int | None = None,
        shares: int | None = None,
        permalink: str = "",
        caption_preview: str = "",
    ) -> None:
        with self._conn() as c:
            c.execute(
                """
                INSERT INTO post_metrics_snapshots
                    (media_id, fetched_at, followers, likes, comments, views, reach, saved, shares, permalink, caption_preview)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(media_id), time.time(), followers, likes, comments, views, reach, saved, shares, permalink, caption_preview[:160]),
            )

    def get_post_snapshots(self, media_id: str, limit: int = 48) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM post_metrics_snapshots WHERE media_id = ? ORDER BY fetched_at DESC LIMIT ?",
                (str(media_id), limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_account_deltas_24h(self) -> dict[str, Any]:
        cutoff = time.time() - 86400.0
        with self._conn() as c:
            latest = c.execute("SELECT * FROM insights_history ORDER BY fetched_at DESC LIMIT 1").fetchone()
            prev = c.execute(
                "SELECT * FROM insights_history WHERE fetched_at <= ? ORDER BY fetched_at DESC LIMIT 1",
                (cutoff,),
            ).fetchone()
            if not prev:
                prev = c.execute("SELECT * FROM insights_history ORDER BY fetched_at ASC LIMIT 1").fetchone()

            cur_followers = int(latest["followers"]) if latest else 0
            old_followers = int(prev["followers"]) if prev else cur_followers

            per_media: dict[str, dict[str, int]] = {}
            media_ids = [r["media_id"] for r in c.execute("SELECT DISTINCT media_id FROM post_metrics_snapshots").fetchall()]
            for mid in media_ids:
                m_latest = c.execute(
                    "SELECT * FROM post_metrics_snapshots WHERE media_id = ? ORDER BY fetched_at DESC LIMIT 1",
                    (mid,),
                ).fetchone()
                m_prev = c.execute(
                    "SELECT * FROM post_metrics_snapshots WHERE media_id = ? AND fetched_at <= ? ORDER BY fetched_at DESC LIMIT 1",
                    (mid, cutoff),
                ).fetchone()
                if not m_prev:
                    m_prev = c.execute(
                        "SELECT * FROM post_metrics_snapshots WHERE media_id = ? ORDER BY fetched_at ASC LIMIT 1",
                        (mid,),
                    ).fetchone()
                if m_latest and m_prev:
                    per_media[mid] = {
                        "likes_delta": int(m_latest["likes"] or 0) - int(m_prev["likes"] or 0),
                        "comments_delta": int(m_latest["comments"] or 0) - int(m_prev["comments"] or 0),
                        "views_delta": (int(m_latest["views"]) - int(m_prev["views"]))
                        if (m_latest["views"] is not None and m_prev["views"] is not None)
                        else 0,
                    }

            return {
                "followers_delta": cur_followers - old_followers,
                "per_media": per_media,
            }

    # --- Cron Runs ---
    def record_cron_run(
        self,
        job_name: str,
        status: str,
        summary: str = "",
        detail: dict[str, Any] | None = None,
        started_at: float | None = None,
        finished_at: float | None = None,
    ) -> int:
        now = time.time()
        with self._conn() as c:
            cur = c.execute(
                """
                INSERT INTO cron_runs (job_name, status, summary, detail_json, started_at, finished_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    job_name,
                    status,
                    summary[:500],
                    json.dumps(detail or {}, ensure_ascii=False),
                    started_at or now,
                    finished_at or now,
                ),
            )
            return int(cur.lastrowid)

    def list_cron_runs(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM cron_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["detail"] = json.loads(d["detail_json"])
                out.append(d)
            return out

    # --- Growth Lessons ---
    def save_growth_lesson(self, category: str, lesson_text: str, metrics: dict[str, Any] | None = None) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO growth_lessons (created_at, category, lesson_text, metrics_json) VALUES (?, ?, ?, ?)",
                (time.time(), category, lesson_text.strip()[:500], json.dumps(metrics or {}, ensure_ascii=False)),
            )
            return int(cur.lastrowid)

    def list_growth_lessons(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM growth_lessons ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["metrics"] = json.loads(d["metrics_json"])
                out.append(d)
            return out

    # --- Bio Resource Hub ---
    def _copy_cover_to_bio(self, job_id: int, cover_path: str, bio_covers_dir: Path) -> str:
        if not cover_path:
            return ""
        src = Path(cover_path)
        if not src.exists() or not src.is_file():
            return ""
        try:
            bio_covers_dir.mkdir(parents=True, exist_ok=True)
            ext = src.suffix.lower() if src.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else ".jpg"
            fname = f"job_{job_id}{ext}"
            dst = bio_covers_dir / fname
            if src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
            return fname
        except Exception:
            return ""

    def upsert_bio_resource_from_job(
        self,
        job: dict[str, Any],
        bio_covers_dir: Path,
        is_published: bool | None = None,
    ) -> int:
        job_id = int(job["id"])
        director = job.get("director")
        if not isinstance(director, dict):
            raw_dj = job.get("director_json") or "{}"
            try:
                director = json.loads(raw_dj)
            except Exception:
                director = {}

        title = str(job.get("topic") or director.get("topic") or f"Post #{job_id}").strip()[:180]
        category = str(job.get("category") or "viral_repo").strip() or "viral_repo"
        dm_keyword = str(director.get("dmKeyword") or "").strip().upper()[:24]
        raw_tags = director.get("hashtags") or []
        hashtags = " ".join(str(t).strip() for t in raw_tags if str(t).strip()) if isinstance(raw_tags, list) else str(raw_tags)

        source_url = str(director.get("sourceUrl") or "").strip()
        if not source_url.startswith(("http://", "https://")):
            source_url = _first_http_url(str(director.get("dmReplyText") or "")) or _first_http_url(str(job.get("caption") or ""))
        source_domain = _extract_domain(source_url)

        scenes = director.get("scenes") if isinstance(director.get("scenes"), list) else []
        narrations = [str(sc.get("narration") or "").strip() for sc in scenes if isinstance(sc, dict)]
        narration_blob = " ".join(n for n in narrations if n)
        first_narration = narrations[0] if narrations else ""
        summary = _clean_summary_from_job(str(job.get("caption") or director.get("caption") or ""), first_narration)
        ig_permalink = str(job.get("permalink") or "").strip()

        new_cover = self._copy_cover_to_bio(job_id, str(job.get("cover_path") or ""), bio_covers_dir)
        search_text = _build_search_text(
            title=title,
            summary=summary,
            dm_keyword=dm_keyword,
            source_url=source_url,
            source_domain=source_domain,
            category=category,
            hashtags=hashtags,
            narration_blob=narration_blob,
        )

        now = time.time()
        pub_flag = (1 if is_published else 0) if is_published is not None else (1 if job.get("status") == "published" else 0)
        created_at = float(job.get("created_at") or now)
        pub_ts = float(job.get("updated_at") or now) if pub_flag else None

        with self._conn() as c:
            existing = c.execute("SELECT * FROM bio_resources WHERE job_id = ?", (job_id,)).fetchone()
            if existing:
                final_pub = 1 if (existing["is_published"] or pub_flag) else 0
                final_pub_at = existing["published_at"] or pub_ts
                final_cover = new_cover or str(existing["cover_filename"] or "")
                final_permalink = ig_permalink or str(existing["ig_permalink"] or "")
                final_source = source_url or str(existing["source_url"] or "")
                final_domain = _extract_domain(final_source)
                final_search = _build_search_text(
                    title=title,
                    summary=summary,
                    dm_keyword=dm_keyword,
                    source_url=final_source,
                    source_domain=final_domain,
                    category=category,
                    hashtags=hashtags,
                    narration_blob=narration_blob,
                )
                c.execute(
                    """
                    UPDATE bio_resources
                    SET title = ?, summary = ?, source_url = ?, source_domain = ?, category = ?,
                        dm_keyword = ?, hashtags = ?, search_text = ?, ig_permalink = ?,
                        cover_filename = ?, is_published = ?, published_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        title,
                        summary,
                        final_source,
                        final_domain,
                        category,
                        dm_keyword,
                        hashtags,
                        final_search,
                        final_permalink,
                        final_cover,
                        final_pub,
                        final_pub_at,
                        now,
                        int(existing["id"]),
                    ),
                )
                return int(existing["id"])

            cur = c.execute(
                """
                INSERT INTO bio_resources (
                    job_id, title, summary, source_url, source_domain, category,
                    dm_keyword, hashtags, search_text, ig_permalink, cover_filename,
                    is_published, is_pinned, is_hidden, click_count, published_at,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?, ?)
                """,
                (
                    job_id,
                    title,
                    summary,
                    source_url,
                    source_domain,
                    category,
                    dm_keyword,
                    hashtags,
                    search_text,
                    ig_permalink,
                    new_cover,
                    pub_flag,
                    pub_ts,
                    created_at,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def create_manual_bio_resource(
        self,
        title: str,
        source_url: str,
        category: str = "viral_repo",
        summary: str = "",
        dm_keyword: str = "",
        hashtags: str = "",
        ig_permalink: str = "",
        is_pinned: bool = False,
        is_published: bool = True,
        published_at: float | None = None,
    ) -> int:
        now = time.time()
        clean_url = str(source_url or "").strip()
        clean_domain = _extract_domain(clean_url)
        clean_kw = str(dm_keyword or "").strip().upper()[:24]
        clean_cat = str(category or "viral_repo").strip() or "viral_repo"
        clean_title = str(title or "").strip()[:180]
        clean_summary = str(summary or "").strip()[:400]
        clean_tags = str(hashtags or "").strip()[:240]
        clean_perm = str(ig_permalink or "").strip()
        search_text = _build_search_text(
            title=clean_title,
            summary=clean_summary,
            dm_keyword=clean_kw,
            source_url=clean_url,
            source_domain=clean_domain,
            category=clean_cat,
            hashtags=clean_tags,
        )
        pub_flag = 1 if is_published else 0
        pub_ts = (published_at if published_at is not None else now) if pub_flag else None
        with self._conn() as c:
            cur = c.execute(
                """
                INSERT INTO bio_resources (
                    job_id, title, summary, source_url, source_domain, category,
                    dm_keyword, hashtags, search_text, ig_permalink, cover_filename,
                    is_published, is_pinned, is_hidden, click_count, published_at,
                    created_at, updated_at
                ) VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, 0, 0, ?, ?, ?)
                """,
                (
                    clean_title,
                    clean_summary,
                    clean_url,
                    clean_domain,
                    clean_cat,
                    clean_kw,
                    clean_tags,
                    search_text,
                    clean_perm,
                    pub_flag,
                    1 if is_pinned else 0,
                    pub_ts,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def get_bio_resource(self, res_id: int) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM bio_resources WHERE id = ?", (int(res_id),)).fetchone()
            return dict(row) if row else None

    def update_bio_resource(self, res_id: int, **fields: Any) -> bool:
        allowed = {
            "title",
            "summary",
            "source_url",
            "category",
            "dm_keyword",
            "hashtags",
            "ig_permalink",
            "cover_filename",
            "is_published",
            "is_pinned",
            "is_hidden",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return False
        existing = self.get_bio_resource(res_id)
        if not existing:
            return False

        merged = {**existing, **updates}
        if "dm_keyword" in updates:
            merged["dm_keyword"] = str(updates["dm_keyword"] or "").strip().upper()[:24]
            updates["dm_keyword"] = merged["dm_keyword"]
        if "source_url" in updates:
            merged["source_url"] = str(updates["source_url"] or "").strip()
            updates["source_url"] = merged["source_url"]
            updates["source_domain"] = _extract_domain(merged["source_url"])
            merged["source_domain"] = updates["source_domain"]
        if any(k in updates for k in ("title", "summary", "source_url", "category", "dm_keyword", "hashtags")):
            # Preserve existing narration tokens by keeping previous search_text appended when updating from UI
            updates["search_text"] = _build_search_text(
                title=str(merged.get("title") or ""),
                summary=str(merged.get("summary") or ""),
                dm_keyword=str(merged.get("dm_keyword") or ""),
                source_url=str(merged.get("source_url") or ""),
                source_domain=str(merged.get("source_domain") or ""),
                category=str(merged.get("category") or ""),
                hashtags=str(merged.get("hashtags") or ""),
                narration_blob=str(existing.get("search_text") or ""),
            )
        for bf in ("is_published", "is_pinned", "is_hidden"):
            if bf in updates:
                updates[bf] = 1 if updates[bf] else 0
        if updates.get("is_published") == 1 and not existing.get("published_at"):
            updates["published_at"] = time.time()
        updates["updated_at"] = time.time()

        cols = ", ".join(f"{k} = ?" for k in updates)
        vals = list(updates.values()) + [int(res_id)]
        with self._conn() as c:
            cur = c.execute(f"UPDATE bio_resources SET {cols} WHERE id = ?", vals)
            return cur.rowcount > 0

    def delete_bio_resource(self, res_id: int) -> bool:
        with self._conn() as c:
            cur = c.execute("DELETE FROM bio_resources WHERE id = ?", (int(res_id),))
            return cur.rowcount > 0

    def list_bio_resources(
        self,
        include_hidden: bool = False,
        include_unpublished: bool = False,
        category: str = "",
        query: str = "",
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if not include_hidden:
            clauses.append("is_hidden = 0")
        if not include_unpublished:
            clauses.append("is_published = 1")
        cat = str(category or "").strip()
        if cat and cat != "all":
            clauses.append("category = ?")
            params.append(cat)
        tokens = [t.strip().lower() for t in re.split(r"\s+", str(query or "").strip()) if t.strip()]
        for tok in tokens[:8]:
            clauses.append("search_text LIKE ?")
            params.append(f"%{tok}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(500, int(limit))))
        with self._conn() as c:
            rows = c.execute(
                f"""
                SELECT * FROM bio_resources
                {where_sql}
                ORDER BY is_pinned DESC, COALESCE(published_at, created_at) DESC, id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def increment_bio_click(self, res_id: int) -> str | None:
        with self._conn() as c:
            row = c.execute("SELECT source_url FROM bio_resources WHERE id = ?", (int(res_id),)).fetchone()
            if not row:
                return None
            url = str(row["source_url"] or "").strip()
            if not url.startswith(("http://", "https://")):
                return None
            c.execute("UPDATE bio_resources SET click_count = click_count + 1 WHERE id = ?", (int(res_id),))
            return url

    def backfill_bio_resources(self, bio_covers_dir: Path, seed_first_reel: bool = True) -> dict[str, int]:
        synced = 0
        seeded = 0
        with self._conn() as c:
            jobs = [dict(r) for r in c.execute("SELECT * FROM jobs ORDER BY id ASC").fetchall()]
        for j in jobs:
            try:
                self.upsert_bio_resource_from_job(j, bio_covers_dir)
                synced += 1
            except Exception:
                pass

        if seed_first_reel:
            first_permalink = "https://www.instagram.com/reel/DhcZXb2A011/"
            first_url = "https://github.com/nextlevelbuilder/ui-ux-pro-max-skill"
            with self._conn() as c:
                exists = c.execute(
                    "SELECT id FROM bio_resources WHERE ig_permalink = ? OR source_url = ? LIMIT 1",
                    (first_permalink, first_url),
                ).fetchone()
            if not exists:
                # Place Reel #1 slightly earlier than subsequent VPS jobs if any exist
                earliest_ts = min((float(j.get("created_at") or time.time()) for j in jobs), default=time.time()) - 3600.0
                self.create_manual_bio_resource(
                    title="UI/UX Pro Max Skill — Design System AI 173K+ Stars",
                    summary="Skill open-source GitHub dengan 50+ style UI, 190+ palet warna, font pairing, dan panduan UX siap pakai untuk AI coding agent.",
                    source_url=first_url,
                    category="viral_repo",
                    dm_keyword="SKILL",
                    hashtags="#github #aitools #uiux #opensource #developer",
                    ig_permalink=first_permalink,
                    is_pinned=False,
                    is_published=True,
                    published_at=earliest_ts,
                )
                seeded = 1
        return {"synced": synced, "seeded": seeded}

    # --- Contact Messages ---
    def save_contact_message(
        self,
        name: str,
        contact_info: str,
        category: str,
        message: str,
        ip_hash: str = "",
        notified: bool = False,
    ) -> int:
        with self._conn() as c:
            cur = c.execute(
                """
                INSERT INTO contact_messages (name, contact_info, category, message, ip_hash, notified, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name.strip()[:80],
                    contact_info.strip()[:120],
                    category.strip()[:60],
                    message.strip()[:1200],
                    ip_hash[:64],
                    1 if notified else 0,
                    time.time(),
                ),
            )
            return int(cur.lastrowid)

    def list_contact_messages(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM contact_messages ORDER BY id DESC LIMIT ?", (max(1, min(200, int(limit))),)).fetchall()
            return [dict(r) for r in rows]
