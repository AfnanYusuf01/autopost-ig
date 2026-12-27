"""
Self-hosted lightweight MCP Server (JSON-RPC 2.0 over stdio) for Google Antigravity (`agy`).
Zero extra dependencies required. Register via:
  agy mcp add ig-studio -- uv run --directory /home/afnan06/.gemini/antigravity/scratch/ig-reels-studio python3 -m bot.cli mcp
"""
import json
import sys
from pathlib import Path
from typing import Any

from bot.config import load_config
from bot.db import StudioDB
from bot.skills.ig_manager import get_ig_driver

TOOLS: list[dict[str, Any]] = [
    {
        "name": "ig_check_connection",
        "description": "Cek koneksi akun Instagram aktif (driver graph_api resmi atau instagrapi).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "ig_get_insights",
        "description": "Ambil jumlah follower, total post, dan performa 5 postingan terakhir Instagram.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "ig_publish_reel",
        "description": "Upload dan publish file video Reels MP4 ke akun Instagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mp4_path": {"type": "string", "description": "Absolute path ke file MP4 9:16"},
                "caption": {"type": "string", "description": "Caption lengkap termasuk hashtag"},
            },
            "required": ["mp4_path", "caption"],
        },
    },
    {
        "name": "ig_upsert_auto_dm",
        "description": "Tambah atau perbarui rule Auto-DM kata kunci komentar Instagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "Kata kunci pemicu (contoh: REPO)"},
                "dm_text": {"type": "string", "description": "Isi pesan DM yang dikirim otomatis"},
                "reply_comment": {"type": "string", "description": "Balasan singkat di kolom komentar"},
            },
            "required": ["keyword", "dm_text"],
        },
    },
    {
        "name": "ig_list_auto_dm",
        "description": "Lihat daftar semua rule Auto-DM kata kunci yang aktif beserta jumlah hit.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


def _handle_tool_call(name: str, args: dict[str, Any]) -> Any:
    cfg = load_config()
    db = StudioDB(cfg.db_path)
    driver = get_ig_driver(cfg, db)

    if name == "ig_check_connection":
        return driver.check_connection()
    if name == "ig_get_insights":
        return driver.get_insights()
    if name == "ig_publish_reel":
        return driver.publish_reel(Path(args["mp4_path"]), str(args["caption"]))
    if name == "ig_upsert_auto_dm":
        reply = str(args.get("reply_comment") or "Cek DM ya, sudah aku kirim! 📩")
        db.upsert_dm_rule(str(args["keyword"]), str(args["dm_text"]), reply)
        return {"ok": True, "keyword": str(args["keyword"]).upper()}
    if name == "ig_list_auto_dm":
        return {"rules": db.list_dm_rules()}
    raise ValueError(f"Unknown tool: {name}")


def _send(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def run_mcp_stdio() -> None:
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "initialize":
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "ig-reels-studio", "version": "1.0.0"},
                },
            })
        elif method.startswith("notifications/"):
            continue
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            try:
                res = _handle_tool_call(str(params.get("name", "")), params.get("arguments") or {})
                _send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]},
                })
            except Exception as exc:
                _send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"content": [{"type": "text", "text": f"ERROR: {exc}"}], "isError": True},
                })
        elif req_id is not None:
            _send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
