"""SQLite state store for jobs, Auto-DM keyword rules, temp media tokens, and insights."""
import json
import sqlite3
import time
from pathlib import Path
from typing import Any


class StudioDB:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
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
                """
            )

    # --- Jobs ---
    def create_job(self, topic: str, style: str, director: dict[str, Any], caption: str = "", status: str = "draft") -> int:
        now = time.time()
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO jobs (topic, style, director_json, caption, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (topic, style, json.dumps(director, ensure_ascii=False), caption, status, now, now),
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

    def update_job(self, job_id: int, **fields: Any) -> None:
        if "director" in fields:
            fields["director_json"] = json.dumps(fields.pop("director"), ensure_ascii=False)
        fields["updated_at"] = time.time()
        cols = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [job_id]
        with self._conn() as c:
            c.execute(f"UPDATE jobs SET {cols} WHERE id = ?", vals)

    def list_jobs(self, limit: int = 12) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT id, topic, style, status, mp4_path, ig_media_id, scheduled_at, created_at FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def get_due_scheduled_jobs(self) -> list[dict[str, Any]]:
        now = time.time()
        with self._conn() as c:
            rows = c.execute("SELECT * FROM jobs WHERE status = 'scheduled' AND scheduled_at IS NOT NULL AND scheduled_at <= ?", (now,)).fetchall()
            return [dict(r) for r in rows]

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

    # --- Temp Media Tokens for Meta Graph API ---
    def register_temp_media(self, token: str, file_path: str, ttl_sec: float = 3600.0) -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO temp_media (token, file_path, expires_at) VALUES (?, ?, ?)", (token, file_path, time.time() + ttl_sec))

    def get_temp_media(self, token: str) -> str | None:
        with self._conn() as c:
            row = c.execute("SELECT file_path, expires_at FROM temp_media WHERE token = ?", (token,)).fetchone()
            if not row or row["expires_at"] < time.time():
                return None
            return str(row["file_path"])

    def delete_temp_media(self, token: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM temp_media WHERE token = ?", (token,))

    # --- Insights ---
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
