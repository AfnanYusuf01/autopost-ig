"""Push-only Telegram HTTP notifier (zero getUpdates polling — never conflicts with existing bots!)."""
import html
import json
import urllib.error
import urllib.request
from typing import Any

from bot.config import Config


def escape_html(text: str) -> str:
    return html.escape(str(text or ""), quote=False)


def _chunk_text(text: str, limit: int = 3900) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break
        split_at = remaining.rfind("\n", 0, limit)
        if split_at < limit // 2:
            split_at = limit
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    return chunks


def send_telegram_push(
    cfg: Config,
    message_html: str,
    disable_web_page_preview: bool = False,
) -> dict[str, Any]:
    """Send an HTML Telegram notification via Bot API `sendMessage` without starting polling."""
    token = cfg.notify_telegram_bot_token
    chat_id = cfg.notify_telegram_chat_id
    if not token or not chat_id:
        print("[notifier] SKIP: NOTIFY_TELEGRAM_BOT_TOKEN / NOTIFY_TELEGRAM_CHAT_ID belum diset")
        return {"ok": False, "skipped": True, "reason": "missing_credentials"}

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    sent = 0
    for chunk in _chunk_text(message_html, 3900):
        payload = json.dumps(
            {
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "HTML",
                "disable_web_page_preview": disable_web_page_preview,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.loads(r.read().decode("utf-8"))
                if res.get("ok"):
                    sent += 1
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")[:240]
            print(f"[notifier] HTTP {e.code}: {body}")
            # Fallback to plain text if HTML entity parsing failed
            if e.code == 400 and "parse entities" in body.lower():
                plain_payload = json.dumps(
                    {
                        "chat_id": chat_id,
                        "text": html.unescape(chunk.replace("<b>", "").replace("</b>", "").replace("<code>", "").replace("</code>", "")),
                        "disable_web_page_preview": disable_web_page_preview,
                    }
                ).encode("utf-8")
                req2 = urllib.request.Request(url, data=plain_payload, headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req2, timeout=20) as r2:
                    if json.loads(r2.read().decode("utf-8")).get("ok"):
                        sent += 1
            else:
                return {"ok": False, "error": f"HTTP {e.code}"}
        except Exception as exc:
            print(f"[notifier] Error: {exc}")
            return {"ok": False, "error": str(exc)[:200]}

    return {"ok": sent > 0, "chunks_sent": sent}
