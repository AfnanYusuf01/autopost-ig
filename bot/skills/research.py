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
PREFERENCES_FILENAME = "content_preferences.json"
GRAPH_API_BASE = "https://graph.facebook.com/v21.0"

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


def load_content_preferences(cfg: Config) -> dict[str, Any]:
    """Load persistent content-reference preferences from data/content_preferences.json."""
    path = cfg.data_dir / PREFERENCES_FILENAME
    default: dict[str, Any] = {"reference_accounts": [], "editorial_notes": []}
    if not path.exists():
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return default
        ref_accounts = data.get("reference_accounts")
        editorial_notes = data.get("editorial_notes")
        return {
            "reference_accounts": ref_accounts if isinstance(ref_accounts, list) else [],
            "editorial_notes": [str(x).strip() for x in editorial_notes if str(x).strip()]
            if isinstance(editorial_notes, list)
            else [],
        }
    except Exception:
        return default


def save_content_preferences(cfg: Config, prefs: dict[str, Any]) -> None:
    """Save content-reference preferences as formatted UTF-8 JSON."""
    path = cfg.data_dir / PREFERENCES_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(prefs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fetch_ig_business_discovery_preview(cfg: Config, handle: str, limit: int = 5) -> dict[str, Any] | None:
    """
    Opportunistically fetch public profile/recent captions via official Meta Graph API business_discovery.
    Returns None gracefully if credentials are missing or the app lacks business_discovery permission.
    """
    if cfg.ig_driver != "graph_api" or not cfg.ig_user_id or not cfg.ig_access_token:
        return None
    username = str(handle or "").strip().lstrip("@").split("?", 1)[0].strip("/")
    if not username:
        return None
    try:
        fields = (
            f"business_discovery.username({username})"
            f"{{username,biography,followers_count,media.limit({int(limit)})"
            f"{{caption,timestamp,like_count,comments_count,permalink}}}}"
        )
        qs = urllib.parse.urlencode({"fields": fields, "access_token": cfg.ig_access_token})
        raw = _http_get_text(f"{GRAPH_API_BASE}/{cfg.ig_user_id}?{qs}", timeout=12)
        data = json.loads(raw)
        bd = data.get("business_discovery")
        if not isinstance(bd, dict):
            return None
        media_items = []
        for m in ((bd.get("media") or {}).get("data") or [])[:limit]:
            media_items.append(
                {
                    "timestamp": m.get("timestamp", ""),
                    "likes": int(m.get("like_count", 0) or 0),
                    "comments": int(m.get("comments_count", 0) or 0),
                    "caption": (m.get("caption") or "").replace("\n", " ")[:180],
                    "permalink": m.get("permalink", ""),
                }
            )
        return {
            "username": bd.get("username", username),
            "biography": (bd.get("biography") or "")[:200],
            "followers_count": int(bd.get("followers_count", 0) or 0),
            "recent_media": media_items,
        }
    except Exception:
        return None


def fetch_preference_github_repos(
    prefs: dict[str, Any],
    recent_30d: str,
    recent_90d: str,
    limit_per_query: int = 4,
) -> list[dict[str, str]]:
    """Run GitHub Search API queries configured under enabled reference accounts."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for acc in prefs.get("reference_accounts") or []:
        if not isinstance(acc, dict) or not acc.get("enabled", True):
            continue
        ref_handle = str(acc.get("handle") or "").strip()
        for raw_q in acc.get("github_queries") or []:
            q = str(raw_q or "").strip()
            if not q:
                continue
            q = q.replace("RECENT_30D", recent_30d).replace("RECENT_90D", recent_90d)
            for item in fetch_github_search(q, limit=limit_per_query):
                repo_name = item.get("repo", "")
                if not repo_name or repo_name in seen:
                    continue
                seen.add(repo_name)
                enriched = dict(item)
                enriched["ref_handle"] = ref_handle
                out.append(enriched)
    return out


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


ID_DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def _sanitize_post_time_wib(raw: Any) -> str:
    s = str(raw or "").strip()
    m = re.match(r"^(\d{1,2}):(\d{2})$", s)
    if not m:
        return ""
    hh, mm = int(m.group(1)), int(m.group(2))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return ""
    # Clamp inside healthy audience window 06:30..23:15 WIB
    total_m = hh * 60 + mm
    total_m = max(6 * 60 + 30, min(23 * 60 + 15, total_m))
    return f"{total_m // 60:02d}:{total_m % 60:02d}"


def _extract_hourly_engagement(insights_summary: dict[str, Any] | None, tz_name: str) -> dict[str, Any]:
    """Summarize historical post-hour engagement (WIB) so the 01:00 AI can learn best posting times."""
    posts = (insights_summary or {}).get("recent_posts") or []
    buckets: dict[str, dict[str, float]] = {}
    tz = ZoneInfo(tz_name)
    for p in posts:
        ts_raw = str(p.get("timestamp") or "")
        if not ts_raw:
            continue
        try:
            dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00")).astimezone(tz)
            hour_key = f"{dt.hour:02d}:00"
            eng = float(p.get("like_count") or 0) + float(p.get("comments_count") or 0) * 3.0
            rec = buckets.setdefault(hour_key, {"posts": 0, "eng_sum": 0.0})
            rec["posts"] += 1
            rec["eng_sum"] += eng
        except Exception:
            continue
    return {k: {"posts": int(v["posts"]), "avg_eng": round(v["eng_sum"] / max(1, v["posts"]), 2)} for k, v in sorted(buckets.items())}


def _sanitize_pitch(p: dict[str, Any], default_category: str, fallback_idx: int) -> dict[str, Any]:
    valid_styles = {"saas_editorial", "neo_brutalist", "dark_terminal"}
    style = str(p.get("recommended_style", "saas_editorial"))
    if style not in valid_styles:
        style = "saas_editorial"
    valid_cats = {"viral_repo", "breaking_tech", "bug_cve", "ai_tool", "dev_workflow"}
    cat = str(p.get("category") or default_category).strip()
    if cat not in valid_cats:
        cat = default_category
    try:
        impact = max(0, min(100, int(p.get("impact_score", 70) or 70)))
    except (TypeError, ValueError):
        impact = 70
    return {
        "id": int(p.get("id", fallback_idx) or fallback_idx),
        "category": cat,
        "title": str(p.get("title", f"Ide #{fallback_idx}")).strip(),
        "hook": str(p.get("hook", "")).strip(),
        "angle": str(p.get("angle", "")).strip(),
        "recommended_style": style,
        "source_url": str(p.get("source_url", "")).strip(),
        "impact_score": impact,
        "cover_kicker": str(p.get("cover_kicker", "")).strip()[:42],
        "cover_headline": str(p.get("cover_headline", "")).upper().strip()[:32],
        "cover_badge": str(p.get("cover_badge", "")).strip()[:18],
        "recommended_post_time_wib": _sanitize_post_time_wib(p.get("recommended_post_time_wib")),
        "post_time_reason": str(p.get("post_time_reason", "")).strip()[:120],
        "verified_facts": [str(f) for f in (p.get("verified_facts") or [])][:5],
    }


def run_deep_daily_research(cfg: Config, db: StudioDB | None = None, target_count: int = 6) -> dict[str, Any]:
    """Full 01:00 WIB multi-source research producing a diverse 6-pitch slate with cover copy & AI-decided WIB posting times."""
    tz = ZoneInfo(cfg.timezone)
    today_dt = datetime.now(tz)
    today_str = today_dt.strftime("%Y-%m-%d")
    day_name = ID_DAYS[today_dt.weekday()]
    is_weekend = today_dt.weekday() >= 5
    recent_30d = (today_dt - timedelta(days=30)).strftime("%Y-%m-%d")
    recent_cutoff = (today_dt - timedelta(days=90)).strftime("%Y-%m-%d")
    n_pitches = max(4, min(8, int(target_count or 6)))

    prefs = load_content_preferences(cfg)
    ref_accounts = [
        a for a in (prefs.get("reference_accounts") or [])
        if isinstance(a, dict) and a.get("enabled", True)
    ]
    ref_accounts_context: list[dict[str, Any]] = []
    for acc in ref_accounts:
        entry: dict[str, Any] = {
            "handle": acc.get("handle", ""),
            "url": acc.get("url", ""),
            "focus": acc.get("focus", ""),
            "use_as": acc.get("use_as", ""),
        }
        if str(acc.get("platform", "instagram")).lower() == "instagram":
            preview = fetch_ig_business_discovery_preview(cfg, str(acc.get("handle") or ""), limit=5)
            if preview:
                entry["ig_preview"] = preview
        ref_accounts_context.append(entry)

    oss_ref_repos = fetch_preference_github_repos(prefs, recent_30d, recent_cutoff, limit_per_query=4)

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
    lessons = [l["lesson_text"] for l in (db.list_growth_lessons(10) if db else [])]
    insights = db.get_latest_insights() if db else None
    insights_summary = insights.get("summary") if insights else None
    hourly_eng = _extract_hourly_engagement(insights_summary, cfg.timezone)

    growth_memory: dict[str, Any] = {}
    mem_file = cfg.data_dir / "growth_memory.json"
    if mem_file.exists():
        try:
            growth_memory = json.loads(mem_file.read_text(encoding="utf-8"))
        except Exception:
            growth_memory = {}

    source_summary = {
        "github_daily": len(trending_daily),
        "github_weekly": len(trending_weekly),
        "github_new_ai": len(new_ai_repos),
        "oss_reference_repos": len(oss_ref_repos),
        "reference_accounts": len(ref_accounts),
        "hacker_news": len(hn),
        "reddit": len(reddit),
        "rss_news": len(rss_news),
        "cisa_kev": len(cisa_kev),
    }

    context = {
        "date_wib": today_str,
        "day_of_week": day_name,
        "is_weekend": is_weekend,
        "min_publish_gap_minutes": cfg.min_publish_gap_minutes,
        "brand_niche": cfg.brand_niche,
        "reference_accounts_preferences": ref_accounts_context,
        "editorial_notes": prefs.get("editorial_notes") or [],
        "historical_post_hour_engagement_wib": hourly_eng,
        "avoid_duplicate_topics_last_21_days": recent_topics[:20],
        "growth_memory": {
            "days_active": growth_memory.get("days_active"),
            "style_engagement_avg": growth_memory.get("style_engagement_avg"),
            "category_engagement_avg": growth_memory.get("category_engagement_avg"),
        },
        "growth_lessons_from_eval": lessons,
        "latest_ig_insights": insights_summary,
        "github_trending_daily": trending_daily,
        "github_trending_weekly": trending_weekly,
        "github_rising_new_ai_repos": new_ai_repos,
        "oss_reference_github_repos": oss_ref_repos,
        "breaking_rss_news": rss_news[:24],
        "hacker_news_top": hn,
        "reddit_top": reddit,
        "cisa_critical_cves": cisa_kev,
    }

    prompt = f"""Kamu adalah Head of Content, Growth Strategist & Social Media Researcher untuk akun Instagram @{cfg.brand_handle.lstrip('@')} (target pertumbuhan viral 90 hari).
Analisis DATA NYATA hari ini ({day_name}, {today_str} WIB, weekend={is_weekend}). DILARANG mengarang angka bintang, CVE, atau berita di luar data ini!
Hindari topik mirip dengan `avoid_duplicate_topics_last_21_days`.

DATA RISET NYATA:
{json.dumps(context, ensure_ascii=False, indent=2)}

ATURAN WAJIB:
1. Buat tepat {n_pitches} ide Reels dalam array `pitches` yang beragam dan saling melengkapi:
   - Minimal 2 ide category `"viral_repo"` (repo GitHub trending/baru nyata dengan `source_url` GitHub persis & angka stars di `verified_facts`)
   - Minimal 1 ide category `"breaking_tech"` (berita AI terbaru / model baru / reset kuota Gemini/Claude/Antigravity / outage besar)
   - Minimal 1 ide category `"bug_cve"` (CVE / bug kritis internasional nyata dari `cisa_critical_cves` atau `breaking_rss_news` / HN)
   - Sisanya `"ai_tool"` atau `"dev_workflow"` berpotensi saves & shares tinggi.
   Urutkan dari prioritas dampak tertinggi ke terendah (`pitches[0]` WAJIB `"viral_repo"` terbaik hari ini!).
2. TENTUKAN SENDIRI **JAM POSTING TERBAIK (`recommended_post_time_wib`)** untuk tiap ide!
   - Format `"HH:MM"` WIB (antara `"06:30"` sampai `"23:00"`), sesuaikan dengan hari ({day_name}, weekend={is_weekend}), jenis konten, & `historical_post_hour_engagement_wib`.
   - Jarak antar jam posting minimal **3 jam ({cfg.min_publish_gap_minutes} menit)** supaya tidak kena spam filter & tidak kanibal reach!
   - Tulis alasan singkat `post_time_reason` (contoh: "Scroll pagi sebelum kerja", "Istirahat makan siang", "Prime time santai malam").
3. Isi teks thumbnail cover tajam untuk tiap ide: `cover_kicker` (2-4 kata), `cover_headline` (2-4 kata KAPITAL), `cover_badge` (1-2 kata/angka pendek seperti "173K ★", "CVE KRITIS", "MODEL BARU").
4. `recommended_style`: rotasikan dari `"saas_editorial"`, `"dark_terminal"`, dan `"neo_brutalist"`.
5. Gunakan `reference_accounts_preferences` dan `oss_reference_github_repos` sebagai inspirasi kurasi repo open-source (mis. self-hosted, AI agents, UI components, workflow automation) — HANYA sebagai referensi arah bahan konten; jangan mengarang fakta dan JANGAN menyebut handle akun referensi di judul/hook/angle.

Kembalikan HANYA JSON object valid dengan struktur persis:
{{
  "pitches": [
    {{
      "id": 1,
      "category": "viral_repo",
      "title": "judul tajam <= 65 karakter",
      "hook": "hook 0-3 detik gaya ngobrol Indonesia santai",
      "angle": "kenapa audiens Indonesia bakal save & share",
      "recommended_style": "saas_editorial",
      "source_url": "https://github.com/owner/repo",
      "impact_score": 90,
      "cover_kicker": "Repo lagi viral",
      "cover_headline": "UI LEVEL PRO",
      "cover_badge": "173K ★",
      "recommended_post_time_wib": "07:10",
      "post_time_reason": "Scroll pagi sebelum kerja untuk developer",
      "verified_facts": ["fakta 1 dengan angka nyata", "fakta 2"]
    }}
  ],
  "strategy_note": "1-2 kalimat alasan pemilihan topik & jam posting hari ini ({day_name}) untuk target viral 90 hari"
}}"""

    raw_text = call_agy_text(cfg, prompt, timeout=max(cfg.agy_timeout, 150))
    parsed = parse_json_loose(raw_text)
    if not isinstance(parsed, dict):
        raise RuntimeError("Deep daily research output is not a JSON object")

    raw_pitches = parsed.get("pitches")
    if isinstance(raw_pitches, list) and raw_pitches:
        pitches = [_sanitize_pitch(x, "viral_repo" if i == 1 else "dev_workflow", i) for i, x in enumerate(raw_pitches[:n_pitches], start=1)]
    elif parsed.get("mandatory_repo_pitch"):
        pitches = [_sanitize_pitch(parsed["mandatory_repo_pitch"], "viral_repo", 1)]
        if parsed.get("breaking_tech_pitch"):
            pitches.append(_sanitize_pitch(parsed["breaking_tech_pitch"], "breaking_tech", 2))
        for i, alt in enumerate(parsed.get("alternates") or [], start=3):
            pitches.append(_sanitize_pitch(alt, "viral_repo", i))
    else:
        raise RuntimeError("Deep daily research output missing pitches")

    mandatory_repo = next((p for p in pitches if p["category"] == "viral_repo"), pitches[0])
    breaking_tech = next((p for p in pitches if p["category"] in ("breaking_tech", "bug_cve")), None)

    payload = {
        "run_date": today_str,
        "day_of_week": day_name,
        "source_summary": source_summary,
        "pitches": pitches,
        "mandatory_repo_pitch": mandatory_repo,
        "breaking_tech_pitch": breaking_tech,
        "alternates": [p for p in pitches if p is not mandatory_repo and p is not breaking_tech][:4],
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
    prefs = load_content_preferences(cfg)
    ref_accounts_context = [
        {
            "handle": a.get("handle", ""),
            "url": a.get("url", ""),
            "focus": a.get("focus", ""),
            "use_as": a.get("use_as", ""),
        }
        for a in (prefs.get("reference_accounts") or [])
        if isinstance(a, dict) and a.get("enabled", True)
    ]

    context = {
        "brand_niche": cfg.brand_niche,
        "reference_accounts_preferences": ref_accounts_context,
        "editorial_notes": prefs.get("editorial_notes") or [],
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
