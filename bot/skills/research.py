"""
Skill 1: Research Skill
Fetches real trending data (GitHub Trending, GitHub Search API, Hacker News Top Stories)
plus local IG Insights history, then synthesizes 4 viral Indonesian Reels pitches via Gemini.
"""
import html
import json
import re
import urllib.parse
import urllib.request
from typing import Any

from bot.config import Config
from bot.db import StudioDB
from bot.skills.agy_client import call_agy_text, parse_json_loose

UA = "Mozilla/5.0 (X11; Linux x86_64) ig-reels-studio/1.0"


def _http_get_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")


def fetch_github_trending(limit: int = 8) -> list[dict[str, str]]:
    """Parse GitHub Trending repositories (zero API key needed)."""
    try:
        raw = _http_get_text("https://github.com/trending")
        articles = re.findall(r'<article class="Box-row">(.*?)</article>', raw, flags=re.DOTALL)
        out = []
        for art in articles[:limit]:
            repo_m = re.search(r'<h2[^>]*>.*?href="/([^"]+)"', art, flags=re.DOTALL)
            if not repo_m:
                continue
            name = re.sub(r"\s+", "", repo_m.group(1))
            desc_m = re.search(r'<p class="col-9[^>]*>(.*?)</p>', art, flags=re.DOTALL)
            desc = html.unescape(re.sub(r"<[^>]+>", "", desc_m.group(1))).strip() if desc_m else ""
            stars_m = re.search(r'href="/[^"]+/stargazers"[^>]*>(.*?)</a>', art, flags=re.DOTALL)
            stars = re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", stars_m.group(1))) if stars_m else ""
            today_m = re.search(r"([\d,]+)\s+stars\s+today", art)
            today = today_m.group(1) if today_m else ""
            out.append({"repo": name, "desc": desc[:140], "stars": stars, "stars_today": today})
        return out
    except Exception:
        return []


def fetch_github_search(query: str, limit: int = 6) -> list[dict[str, str]]:
    """Search top-starred GitHub repos matching a specific topic."""
    try:
        q = urllib.parse.quote(query)
        raw = _http_get_text(f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={limit}")
        data = json.loads(raw)
        out = []
        for item in data.get("items", [])[:limit]:
            out.append(
                {
                    "repo": item.get("full_name", ""),
                    "desc": (item.get("description") or "")[:140],
                    "stars": f"{item.get('stargazers_count', 0):,}",
                    "language": item.get("language") or "",
                }
            )
        return out
    except Exception:
        return []


def fetch_hacker_news_top(limit: int = 10) -> list[dict[str, Any]]:
    try:
        ids = json.loads(_http_get_text("https://hacker-news.firebaseio.com/v0/topstories.json"))[:limit]
        items = []
        for sid in ids:
            try:
                it = json.loads(_http_get_text(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json", timeout=6))
                if it and it.get("title"):
                    items.append({"title": it["title"], "score": it.get("score", 0), "url": it.get("url", "")})
            except Exception:
                continue
        return items
    except Exception:
        return []


def run_research(cfg: Config, db: StudioDB | None = None, topic: str = "") -> list[dict[str, Any]]:
    """Gather live real-world sources and return 4 Indonesian viral Reels pitches."""
    trending = fetch_github_trending(8)
    search_hits = fetch_github_search(topic, 6) if topic.strip() else []
    hn = fetch_hacker_news_top(8)
    insights = db.get_latest_insights() if db else None

    context = {
        "brand_niche": cfg.brand_niche,
        "requested_topic": topic.strip() or "trending hari ini",
        "github_trending": trending,
        "github_search_hits": search_hits,
        "hacker_news_top": hn,
        "last_ig_insights": insights.get("summary") if insights else None,
    }

    prompt = f"""Kamu adalah Social Media Researcher & Strategist Instagram Reels Indonesia.
Berdasarkan DATA NYATA berikut (jangan mengarang angka bintang/fakta di luar data ini), buat tepat 4 ide Reels Indonesia yang berpotensi tinggi viral (saves & shares tinggi).

DATA RISET NYATA:
{json.dumps(context, ensure_ascii=False, indent=2)}

Pilih `recommended_style` yang paling cocok untuk tiap ide dari 3 gaya berikut:
- "saas_editorial" (review tools AI, daftar repo populer, aplikasi produktivitas, perbandingan SaaS)
- "neo_brutalist" (edukasi bisnis, strategi karier/uang, psikologi, studi kasus menarik)
- "dark_terminal" (tips coding mendalam, VPS/Docker/Linux, benchmark teknis, arsitektur dev)

Kembalikan HANYA JSON array berisi 4 object dengan format persis:
[
  {{
    "id": 1,
    "title": "judul singkat tajam",
    "hook": "kalimat hook 0-3 detik gaya ngobrol Jakarta",
    "angle": "mengapa audiens Indonesia bakal save & share",
    "recommended_style": "saas_editorial",
    "verified_facts": ["fakta/angka nyata 1", "fakta/angka nyata 2"]
  }}
]"""

    raw_text = call_agy_text(cfg, prompt)
    pitches = parse_json_loose(raw_text)
    if not isinstance(pitches, list):
        raise RuntimeError("Research output is not a JSON list")

    valid_styles = {"saas_editorial", "neo_brutalist", "dark_terminal"}
    cleaned = []
    for idx, p in enumerate(pitches[:4], start=1):
        style = str(p.get("recommended_style", "saas_editorial"))
        if style not in valid_styles:
            style = "saas_editorial"
        cleaned.append(
            {
                "id": idx,
                "title": str(p.get("title", f"Ide #{idx}")).strip(),
                "hook": str(p.get("hook", "")).strip(),
                "angle": str(p.get("angle", "")).strip(),
                "recommended_style": style,
                "verified_facts": [str(f) for f in (p.get("verified_facts") or [])][:5],
            }
        )
    return cleaned
