"""SQLite state store for jobs, Auto-DM rules, temp media tokens, insights, research, metrics, and cron logs."""
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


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
