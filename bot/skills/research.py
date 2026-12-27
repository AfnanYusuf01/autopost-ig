"""
Skill 1: Deep Daily Research & Trend Radar Skill
Gathers real live data from:
1. GitHub Trending (daily & weekly) + GitHub Search API (mandatory viral repo source)
2. Breaking AI / Model Release / Quota Reset / Global Tech News via Google News RSS & official/tech RSS feeds
3. Hacker News Top Stories + Reddit tech/AI subreddits
4. CISA Known Exploited Vulnerabilities (KEV) for international critical bugs/CVEs
plus anti-duplicate post history & 90-day Growth Memory, synthesized via Antigravity CLI (`agy`).
"""
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from bot.config import Config
from bot.db import StudioDB
from bot.skills.agy_client import call_agy_text, parse_json_loose

UA = "Mozilla/5.0 (X11; Linux x86_64) ig-reels-studio/2.0"

RSS_FEEDS = [
    ("google_news_ai_models", "https://news.google.com/rss/search?q=(Antigravity+OR+Gemini+OR+Claude+OR+Anthropic+OR+OpenAI)+(reset+OR+release+OR+launch+OR+model+OR+update)+when:2d&hl=en-US&gl=US&ceid=US:en"),
    ("google_news_bugs_outages", "https://news.google.com/rss/search?q=(AI+OR+cloud+OR+GitHub+OR+Linux+OR+Node+OR+Python)+(outage+OR+%22zero-day%22+OR+%22critical+bug%22+OR+CVE+OR+vulnerability)+when:2d&hl=en-US&gl=US&ceid=US:en"),
    ("techcrunch_ai", "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ("theverge_ai", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
    ("arstechnica_tech", "https://feeds.arstechnica.com/arstechnica/technology-lab"),
    ("openai_news", "https://openai.com/news/rss.xml"),
]


def _http_get_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": UA, "Accept": "application/json,application/xml,text/xml,text/html"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")


def fetch_github_trending(limit: int = 10, since: str = "daily") -> list[dict[str, str]]:
    """Parse GitHub Trending repositories (zero API key needed)."""
    try:
        qs = f"?since={urllib.parse.quote(since)}" if since in ("daily", "weekly", "monthly") else ""
        raw = _http_get_text(f"https://github.com/trending{qs}")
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
            period_m = re.search(r"([\d,]+)\s+stars\s+(?:today|this\s+week|this\s+month)", art)
            stars_gain = period_m.group(1) if period_m else ""
            out.append(
                {
                    "repo": name,
                    "url": f"https://github.com/{name}",
                    "desc": desc[:140],
                    "stars": stars,
                    f"stars_{since}": stars_gain,
                }
            )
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
            full = item.get("full_name", "")
            out.append(
                {
                    "repo": full,
                    "url": f"https://github.com/{full}",
                    "desc": (item.get("description") or "")[:140],
                    "stars": f"{item.get('stargazers_count', 0):,}",
                    "language": item.get("language") or "",
                }
            )
        return out
    except Exception:
        return []


def fetch_hacker_news_top(limit: int = 12) -> list[dict[str, Any]]:
    try:
        ids = json.loads(_http_get_text("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=10))[:limit]
        items = []
        for sid in ids:
            try:
                it = json.loads(_http_get_text(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json", timeout=5))
                if it and it.get("title"):
                    items.append(
                        {
                            "title": it["title"],
                            "score": int(it.get("score", 0) or 0),
                            "comments": int(it.get("descendants", 0) or 0),
                            "url": it.get("url") or f"https://news.ycombinator.com/item?id={sid}",
                        }
                    )
            except Exception:
                continue
        return items
    except Exception:
        return []


def fetch_rss_feed(source_name: str, url: str, limit: int = 5) -> list[dict[str, str]]:
    """Parse RSS 2.0 or Atom feed using stdlib ElementTree."""
    try:
        raw = _http_get_text(url, timeout=10)
        root = ET.fromstring(raw.encode("utf-8", errors="ignore"))
        items: list[dict[str, str]] = []

        # RSS 2.0 <item>
        for it in root.findall(".//item")[:limit]:
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            pub = (it.findtext("pubDate") or "").strip()
            if title:
                items.append({"source": source_name, "title": html.unescape(title)[:180], "url": link, "published": pub[:32]})

        # Atom <entry> fallback
        if not items:
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for ent in root.findall(".//atom:entry", ns)[:limit]:
                title = (ent.findtext("atom:title", default="", namespaces=ns) or "").strip()
                link_el = ent.find("atom:link", ns)
                link = link_el.attrib.get("href", "") if link_el is not None else ""
                pub = (ent.findtext("atom:updated", default="", namespaces=ns) or "").strip()
                if title:
                    items.append({"source": source_name, "title": html.unescape(title)[:180], "url": link, "published": pub[:32]})
        return items
    except Exception:
        return []


def fetch_reddit_top(subreddits: list[str], limit_per_sub: int = 4) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for sub in subreddits:
        try:
            raw = _http_get_text(f"https://www.reddit.com/r/{sub}/top.json?t=day&limit={limit_per_sub}", timeout=8)
            data = json.loads(raw)
            for child in data.get("data", {}).get("children", [])[:limit_per_sub]:
                d = child.get("data", {})
                title = (d.get("title") or "").strip()
                if not title:
                    continue
                out.append(
                    {
                        "sub": f"r/{sub}",
                        "title": title[:160],
                        "score": int(d.get("score", 0) or 0),
                        "url": f"https://www.reddit.com{d.get('permalink', '')}",
                    }
                )
        except Exception:
            continue
    return out


def fetch_cisa_kev(limit: int = 6) -> list[dict[str, str]]:
    """Fetch latest CISA Known Exploited Vulnerabilities (critical international bugs/CVEs)."""
    try:
        raw = _http_get_text("https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json", timeout=12)
        data = json.loads(raw)
        vulns = data.get("vulnerabilities", [])
        vulns_sorted = sorted(vulns, key=lambda v: v.get("dateAdded", ""), reverse=True)[:limit]
        return [
            {
                "cve": v.get("cveID", ""),
                "vendor_product": f"{v.get('vendorProject', '')} {v.get('product', '')}".strip(),
                "name": v.get("vulnerabilityName", "")[:140],
                "date_added": v.get("dateAdded", ""),
                "url": f"https://nvd.nist.gov/vuln/detail/{v.get('cveID', '')}" if v.get("cveID") else "https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
            }
            for v in vulns_sorted
        ]
    except Exception:
        return []


def _sanitize_pitch(p: dict[str, Any], default_category: str, fallback_idx: int) -> dict[str, Any]:
    valid_styles = {"saas_editorial", "neo_brutalist", "dark_terminal"}
    style = str(p.get("recommended_style", "saas_editorial"))
    if style not in valid_styles:
        style = "saas_editorial"
    try:
        impact = max(0, min(100, int(p.get("impact_score", 70) or 70)))
    except (TypeError, ValueError):
        impact = 70
    return {
        "id": int(p.get("id", fallback_idx) or fallback_idx),
        "category": str(p.get("category") or default_category),
        "title": str(p.get("title", f"Ide #{fallback_idx}")).strip(),
        "hook": str(p.get("hook", "")).strip(),
        "angle": str(p.get("angle", "")).strip(),
        "recommended_style": style,
        "source_url": str(p.get("source_url", "")).strip(),
        "impact_score": impact,
        "verified_facts": [str(f) for f in (p.get("verified_facts") or [])][:5],
    }


def run_deep_daily_research(cfg: Config, db: StudioDB | None = None) -> dict[str, Any]:
    """Full 01:00 WIB multi-source research producing mandatory viral repo + breaking tech slate."""
    tz = ZoneInfo(cfg.timezone)
    today_dt = datetime.now(tz)
    today_str = today_dt.strftime("%Y-%m-%d")
    recent_cutoff = (today_dt - timedelta(days=90)).strftime("%Y-%m-%d")

    trending_daily = fetch_github_trending(10, since="daily")
    trending_weekly = fetch_github_trending(6, since="weekly")
    new_ai_repos = fetch_github_search(f"ai agent OR llm OR developer tool created:>{recent_cutoff}", 6)
    hn = fetch_hacker_news_top(12)
    reddit = fetch_reddit_top(["LocalLLaMA", "MachineLearning", "programming"], 4)
    cisa_kev = fetch_cisa_kev(6)

    rss_news: list[dict[str, str]] = []
    for src_name, feed_url in RSS_FEEDS:
        rss_news.extend(fetch_rss_feed(src_name, feed_url, limit=4))

    recent_topics = db.list_recent_topics(21) if db else []
    lessons = [l["lesson_text"] for l in (db.list_growth_lessons(8) if db else [])]
    insights = db.get_latest_insights() if db else None

    source_summary = {
        "github_daily": len(trending_daily),
        "github_weekly": len(trending_weekly),
        "github_new_ai": len(new_ai_repos),
        "hacker_news": len(hn),
        "reddit": len(reddit),
        "rss_news": len(rss_news),
        "cisa_kev": len(cisa_kev),
    }

    context = {
        "date_wib": today_str,
        "brand_niche": cfg.brand_niche,
        "avoid_duplicate_topics_last_21_days": recent_topics[:20],
        "growth_lessons_from_eval": lessons,
        "latest_ig_insights": insights.get("summary") if insights else None,
        "github_trending_daily": trending_daily,
        "github_trending_weekly": trending_weekly,
        "github_rising_new_ai_repos": new_ai_repos,
        "breaking_rss_news": rss_news[:24],
        "hacker_news_top": hn,
        "reddit_top": reddit,
        "cisa_critical_cves": cisa_kev,
    }

    prompt = f"""Kamu adalah Head of Content & Social Media Researcher untuk akun Instagram @{cfg.brand_handle.lstrip('@')} yang menargetkan pertumbuhan viral dalam 90 hari.
Analisis DATA NYATA hari ini ({today_str} WIB) di bawah. DILARANG mengarang angka bintang, CVE, atau berita di luar data ini!
Hindari topik yang mirip dengan `avoid_duplicate_topics_last_21_days`.

DATA RISET NYATA:
{json.dumps(context, ensure_ascii=False, indent=2)}

Aturan seleksi:
1. `mandatory_repo_pitch` (WAJIB, category: "viral_repo"): pilih 1 repo GitHub paling viral/berguna dari `github_trending_daily`, `github_trending_weekly`, atau `github_rising_new_ai_repos`. Wajib cantumkan `source_url` GitHub persis (`https://github.com/...`) dan angka stars nyata di `verified_facts`.
2. `breaking_tech_pitch` (category: "breaking_tech"): pilih berita teknologi/AI terbesar hari ini (misal: rilis model AI baru, reset kuota Gemini/Claude/Antigravity, outage besar, atau bug/CVE internasional kritis dari `cisa_critical_cves`/`hacker_news_top`/`breaking_rss_news`). Beri `impact_score` jujur 0-100 (>=80 berarti sangat penting & wajib tayang hari ini sebagai video ke-2). Wajib cantumkan `source_url` nyata.
3. `alternates`: 2 ide cadangan terverifikasi.
4. `recommended_style`: pilih paling cocok dari `"saas_editorial"`, `"neo_brutalist"`, atau `"dark_terminal"`.

Kembalikan HANYA JSON object valid dengan struktur persis:
{{
  "mandatory_repo_pitch": {{
    "id": 1,
    "category": "viral_repo",
    "title": "judul tajam <= 65 karakter",
    "hook": "hook 0-3 detik gaya ngobrol Indonesia santai",
    "angle": "kenapa audiens Indonesia bakal save & share",
    "recommended_style": "saas_editorial",
    "source_url": "https://github.com/owner/repo",
    "impact_score": 88,
    "verified_facts": ["fakta 1 dengan angka", "fakta 2"]
  }},
  "breaking_tech_pitch": {{
    "id": 2,
    "category": "breaking_tech",
    "title": "judul berita tajam <= 65 karakter",
    "hook": "hook 0-3 detik penuh rasa ingin tahu",
    "angle": "kenapa berita ini mendesak diketahui hari ini",
    "recommended_style": "dark_terminal",
    "source_url": "https://...",
    "impact_score": 85,
    "verified_facts": ["fakta nyata 1", "fakta nyata 2"]
  }},
  "alternates": [
    {{
      "id": 3,
      "category": "viral_repo",
      "title": "...",
      "hook": "...",
      "angle": "...",
      "recommended_style": "neo_brutalist",
      "source_url": "https://...",
      "impact_score": 72,
      "verified_facts": ["..."]
    }},
    {{
      "id": 4,
      "category": "breaking_tech",
      "title": "...",
      "hook": "...",
      "angle": "...",
      "recommended_style": "saas_editorial",
      "source_url": "https://...",
      "impact_score": 70,
      "verified_facts": ["..."]
    }}
  ],
  "strategy_note": "1 kalimat alasan strategi konten hari ini untuk target viral 90 hari"
}}"""

    raw_text = call_agy_text(cfg, prompt, timeout=max(cfg.agy_timeout, 150))
    parsed = parse_json_loose(raw_text)
    if not isinstance(parsed, dict) or not parsed.get("mandatory_repo_pitch"):
        raise RuntimeError("Deep daily research output missing mandatory_repo_pitch")

    payload = {
        "run_date": today_str,
        "source_summary": source_summary,
        "mandatory_repo_pitch": _sanitize_pitch(parsed["mandatory_repo_pitch"], "viral_repo", 1),
        "breaking_tech_pitch": _sanitize_pitch(parsed.get("breaking_tech_pitch") or {}, "breaking_tech", 2)
        if parsed.get("breaking_tech_pitch")
        else None,
        "alternates": [_sanitize_pitch(x, "viral_repo", i) for i, x in enumerate(parsed.get("alternates") or [], start=3)][:2],
        "strategy_note": str(parsed.get("strategy_note", "")).strip(),
    }

    if db:
        db.save_daily_research(today_str, source_summary, payload)
    return payload


def run_research(cfg: Config, db: StudioDB | None = None, topic: str = "") -> list[dict[str, Any]]:
    """Gather live real-world sources and return 4 Indonesian viral Reels pitches (backward-compatible)."""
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
    "source_url": "https://...",
    "verified_facts": ["fakta/angka nyata 1", "fakta/angka nyata 2"]
  }}
]"""

    raw_text = call_agy_text(cfg, prompt)
    pitches = parse_json_loose(raw_text)
    if not isinstance(pitches, list):
        raise RuntimeError("Research output is not a JSON list")

    return [_sanitize_pitch(p, "viral_repo", idx) for idx, p in enumerate(pitches[:4], start=1)]
