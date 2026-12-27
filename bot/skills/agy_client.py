"""Antigravity CLI (`agy`) non-interactive text client — zero GEMINI_API_KEY required."""
import json
import os
import re
import subprocess
from typing import Any

from bot.config import Config


def _extract_agy_response(stdout: str) -> str:
    """Parse the final JSON result object emitted by `agy --output-format json`."""
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    for ln in reversed(lines):
        if ln.startswith("{") and ln.endswith("}"):
            try:
                obj = json.loads(ln)
                if isinstance(obj, dict) and obj.get("response"):
                    if obj.get("status") not in (None, "SUCCESS"):
                        raise RuntimeError(f"agy returned status={obj.get('status')}: {obj}")
                    return str(obj["response"]).strip()
            except json.JSONDecodeError:
                continue
    # Fallback: try parsing entire stdout as one JSON object
    cleaned = stdout.strip()
    if cleaned.startswith("{"):
        obj = json.loads(cleaned)
        if isinstance(obj, dict) and obj.get("response"):
            return str(obj["response"]).strip()
    return cleaned


def call_agy_text(cfg: Config, prompt: str, models: tuple[str, ...] | None = None, timeout: int | None = None) -> str:
    """Invoke `agy -p` non-interactively using the signed-in Antigravity account."""
    candidates = models or (
        cfg.agy_model,
        "gemini-helium-low",
        "gemini-4-hydrogen-medium",
    )
    # Deduplicate while preserving order
    seen: set[str] = set()
    ordered = [m for m in candidates if m and not (m in seen or seen.add(m))]

    t_out = timeout or cfg.agy_timeout
    # Ensure GEMINI_API_KEY is NOT accidentally forwarded so agy strictly uses account auth
    env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
    last_err: Exception | None = None

    for model in ordered:
        cmd = [
            cfg.agy_bin,
            "-p",
            prompt,
            "--model",
            model,
            "--output-format",
            "json",
            "--disable-slash-commands",
            "--effort",
            cfg.agy_effort,
            "--print-timeout",
            f"{t_out}s",
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=t_out + 15,
                check=False,
                env=env,
            )
            if proc.returncode != 0:
                err_msg = (proc.stderr or proc.stdout or "").strip()[:300]
                last_err = RuntimeError(f"agy ({model}) exit {proc.returncode}: {err_msg}")
                continue
            text = _extract_agy_response(proc.stdout)
            if text:
                return text
            last_err = RuntimeError(f"agy ({model}) returned empty response")
        except Exception as exc:
            last_err = exc
            continue

    raise RuntimeError(f"Semua panggilan Antigravity CLI gagal (pastikan sudah `agy login`): {last_err}")


def parse_json_loose(text: str) -> Any:
    """Extract clean JSON object/array from markdown fences or raw text (tolerates trailing commas)."""
    cleaned = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if m:
        cleaned = m.group(1).strip()

    def _try_load(s: str) -> Any:
        try:
            return json.loads(s)
        except json.JSONDecodeError:
            fixed = re.sub(r",\s*([}\]])", r"\1", s)
            return json.loads(fixed)

    try:
        return _try_load(cleaned)
    except json.JSONDecodeError:
        for opener, closer in [("{", "}"), ("[", "]")]:
            i = cleaned.find(opener)
            j = cleaned.rfind(closer)
            if i != -1 and j > i:
                return _try_load(cleaned[i : j + 1])
        raise
