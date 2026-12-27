"""Mobile-first Dark Dev-Editorial HTML renderer for the @dev.nan_ public Bio Resource Hub."""
import html
import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from bot.config import Config

CATEGORY_META: dict[str, tuple[str, str, str]] = {
    "viral_repo": ("Repo GitHub", "#38bdf8", "rgba(56,189,248,0.12)"),
    "breaking_tech": ("Breaking AI", "#f97316", "rgba(249,115,22,0.14)"),
    "bug_cve": ("Bug & CVE", "#f43f5e", "rgba(244,63,94,0.14)"),
    "ai_tool": ("AI Tools", "#a78bfa", "rgba(167,139,250,0.14)"),
    "dev_workflow": ("Dev Tips", "#34d399", "rgba(52,211,153,0.12)"),
}

_MONTHS_ID = (
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "Mei",
    "Jun",
    "Jul",
    "Agu",
    "Sep",
    "Okt",
    "Nov",
    "Des",
)


def _fmt_date_id(ts: float | None, tz_name: str) -> str:
    if not ts:
        return ""
    try:
        dt = datetime.fromtimestamp(float(ts), ZoneInfo(tz_name))
        return f"{dt.day} {_MONTHS_ID[dt.month]} {dt.year}"
    except Exception:
        return ""


def _resolve_ig_url(cfg: Config) -> str:
    if cfg.bio_ig_url:
        return cfg.bio_ig_url
    handle = cfg.brand_handle.lstrip("@").strip() or "dev.nan_"
    return f"https://www.instagram.com/{handle}/"


def _serialize_item(r: dict[str, Any], tz_name: str) -> dict[str, Any]:
    cat = str(r.get("category") or "viral_repo")
    cat_label, cat_color, cat_bg = CATEGORY_META.get(cat, ("Resource", "#94a3b8", "rgba(148,163,184,0.12)"))
    cover_fn = str(r.get("cover_filename") or "").strip()
    return {
        "id": int(r["id"]),
        "title": str(r.get("title") or ""),
        "summary": str(r.get("summary") or ""),
        "source_url": str(r.get("source_url") or ""),
        "source_domain": str(r.get("source_domain") or ""),
        "category": cat,
        "cat_label": cat_label,
        "cat_color": cat_color,
        "cat_bg": cat_bg,
        "dm_keyword": str(r.get("dm_keyword") or ""),
        "hashtags": str(r.get("hashtags") or ""),
        "ig_permalink": str(r.get("ig_permalink") or ""),
        "cover_url": f"/bio-covers/{cover_fn}" if cover_fn else "",
        "is_pinned": bool(r.get("is_pinned")),
        "click_count": int(r.get("click_count") or 0),
        "date_label": _fmt_date_id(r.get("published_at") or r.get("created_at"), tz_name),
        "search_text": str(r.get("search_text") or "").lower(),
    }


def render_bio_hub_html(cfg: Config, resources: list[dict[str, Any]]) -> str:
    items = [_serialize_item(r, cfg.timezone) for r in resources]
    items_json = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    handle_clean = cfg.brand_handle.strip() or "@dev.nan_"
    display_name = cfg.bio_display_name.strip() or handle_clean
    tagline = cfg.bio_tagline.strip() or "Kurasi Repo GitHub Viral, Berita AI & Dev Automation"
    ig_url = _resolve_ig_url(cfg)
    total_count = len(items)
    canonical = cfg.bio_public_url or ""
    meta_og_url = f'<meta property="og:url" content="{html.escape(canonical)}">' if canonical else ""
    meta_og_img = f'<meta property="og:image" content="{html.escape(canonical)}/static/avatar.jpg">' if canonical else ""

    return f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
  <meta name="theme-color" content="#090d16">
  <link rel="icon" type="image/jpeg" href="/static/avatar.jpg">
  <title>{html.escape(display_name)} — Arsip Repo, Berita AI &amp; Sumber Reels</title>
  <meta name="description" content="{html.escape(tagline)}. Cari link repo GitHub, berita AI terbaru, dan sumber lengkap setiap video {html.escape(handle_clean)}.">
  <meta property="og:title" content="{html.escape(display_name)} — Arsip Sumber Reels">
  <meta property="og:description" content="{html.escape(tagline)}">
  <meta property="og:type" content="website">
  {meta_og_url}
  {meta_og_img}
  <style>
    :root {{
      --bg: #090d16;
      --bg-soft: #0f1624;
      --card: #111827;
      --card-hover: #151f33;
      --border: #1f2937;
      --border-strong: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --dim: #64748b;
      --orange: #f97316;
      --orange-hover: #fb923c;
      --cyan: #38bdf8;
      --green: #34d399;
      --rose: #f43f5e;
      --radius: 16px;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; background: var(--bg); }}
    body {{
      margin: 0;
      min-height: 100vh;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: var(--text);
      background:
        radial-gradient(640px 320px at 15% -6%, rgba(249,115,22,0.16), transparent 60%),
        radial-gradient(560px 300px at 88% 2%, rgba(56,189,248,0.14), transparent 60%),
        var(--bg);
      -webkit-font-smoothing: antialiased;
    }}
    .wrap {{
      max-width: 680px;
      margin: 0 auto;
      padding: 20px 16px 56px;
    }}
    /* Header / Profile */
    .hero {{
      background: linear-gradient(160deg, rgba(17,24,39,0.92), rgba(11,16,28,0.94));
      border: 1px solid var(--border);
      border-radius: 22px;
      padding: 22px 20px 18px;
      position: relative;
      overflow: hidden;
    }}
    .hero::after {{
      content: "";
      position: absolute;
      inset: 0;
      background-image: linear-gradient(rgba(148,163,184,0.03) 1px, transparent 1px),
                        linear-gradient(90deg, rgba(148,163,184,0.03) 1px, transparent 1px);
      background-size: 28px 28px;
      pointer-events: none;
    }}
    .hero-top {{
      position: relative;
      z-index: 1;
      display: flex;
      gap: 14px;
      align-items: center;
    }}
    .avatar {{
      flex: 0 0 64px;
      width: 64px;
      height: 64px;
      border-radius: 50%;
      object-fit: cover;
      object-position: center;
      border: 2px solid rgba(249,115,22,0.7);
      box-shadow: 0 8px 24px rgba(0,0,0,0.45);
      background: #0f172a;
    }}
    .hero-info {{ min-width: 0; flex: 1; }}
    .hero-name-row {{
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .hero-name {{
      margin: 0;
      font-size: 17.5px;
      font-weight: 800;
      letter-spacing: -0.02em;
      color: #fff;
      line-height: 1.2;
    }}
    .verified-pill {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11px;
      font-weight: 700;
      color: var(--cyan);
      background: rgba(56,189,248,0.12);
      border: 1px solid rgba(56,189,248,0.28);
      padding: 2px 8px;
      border-radius: 999px;
    }}
    .hero-tagline {{
      margin: 6px 0 0;
      font-size: 13.5px;
      line-height: 1.45;
      color: var(--muted);
    }}
    .hero-actions {{
      position: relative;
      z-index: 1;
      display: flex;
      margin-top: 16px;
    }}
    .hero-actions .btn {{
      width: 100%;
    }}
    .btn {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      padding: 11px 14px;
      border-radius: 12px;
      font-size: 13.5px;
      font-weight: 700;
      text-decoration: none;
      border: 1px solid transparent;
      cursor: pointer;
      transition: transform 0.12s ease, background 0.15s ease, border-color 0.15s ease;
      font-family: inherit;
    }}
    .btn:active {{ transform: scale(0.98); }}
    .btn-primary {{
      background: var(--orange);
      color: #fff;
      box-shadow: 0 6px 18px rgba(249,115,22,0.24);
    }}
    .btn-primary:hover {{ background: var(--orange-hover); }}
    .btn-ghost {{
      background: rgba(15,23,42,0.82);
      color: var(--text);
      border-color: var(--border-strong);
    }}
    .btn-ghost:hover {{ background: #1e293b; border-color: #475569; }}
    .btn-sm {{
      padding: 8px 12px;
      font-size: 12.5px;
      border-radius: 10px;
    }}
    /* Sticky Search Bar */
    .search-dock {{
      position: sticky;
      top: 0;
      z-index: 30;
      margin: 14px -16px 0;
      padding: 12px 16px 10px;
      background: rgba(9,13,22,0.86);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border-bottom: 1px solid rgba(31,41,55,0.65);
    }}
    .search-box {{
      position: relative;
      display: flex;
      align-items: center;
    }}
    .search-icon {{
      position: absolute;
      left: 14px;
      color: var(--dim);
      pointer-events: none;
      display: grid;
      place-items: center;
    }}
    .search-input {{
      width: 100%;
      background: var(--card);
      border: 1px solid var(--border-strong);
      border-radius: 14px;
      color: #fff;
      font-size: 14.5px;
      padding: 12px 40px 12px 42px;
      outline: none;
      font-family: inherit;
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }}
    .search-input::placeholder {{ color: var(--dim); }}
    .search-input:focus {{
      border-color: var(--orange);
      box-shadow: 0 0 0 3px rgba(249,115,22,0.16);
    }}
    .clear-btn {{
      position: absolute;
      right: 10px;
      width: 26px;
      height: 26px;
      border-radius: 999px;
      border: none;
      background: #1f2937;
      color: var(--muted);
      font-size: 16px;
      line-height: 1;
      cursor: pointer;
      display: none;
      align-items: center;
      justify-content: center;
    }}
    .clear-btn.show {{ display: inline-flex; }}
    .chips {{
      display: flex;
      gap: 7px;
      overflow-x: auto;
      padding: 10px 0 2px;
      scrollbar-width: none;
      -ms-overflow-style: none;
    }}
    .chips::-webkit-scrollbar {{ display: none; }}
    .chip {{
      flex: 0 0 auto;
      border: 1px solid var(--border);
      background: var(--bg-soft);
      color: var(--muted);
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      font-family: inherit;
      transition: all 0.15s ease;
    }}
    .chip:hover {{ color: #fff; border-color: var(--border-strong); }}
    .chip.active {{
      background: #fff;
      color: #090d16;
      border-color: #fff;
    }}
    .status-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin: 14px 2px 10px;
      font-size: 12.5px;
      color: var(--muted);
    }}
    .status-row strong {{ color: var(--text); }}
    /* Cards */
    .list {{
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .res-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px;
      transition: border-color 0.15s ease, background 0.15s ease;
    }}
    .res-card:hover {{
      border-color: var(--border-strong);
      background: var(--card-hover);
    }}
    .res-card.pinned {{
      border-color: rgba(249,115,22,0.45);
      box-shadow: 0 0 0 1px rgba(249,115,22,0.12);
    }}
    .card-top {{
      display: flex;
      gap: 12px;
      align-items: flex-start;
    }}
    .thumb {{
      flex: 0 0 76px;
      width: 76px;
      height: 76px;
      border-radius: 12px;
      overflow: hidden;
      background: #0b1120;
      border: 1px solid var(--border);
      display: grid;
      place-items: center;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-weight: 800;
      font-size: 12px;
      letter-spacing: 0.04em;
      text-align: center;
      padding: 4px;
    }}
    .thumb img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: center;
      display: block;
    }}
    .card-body {{ min-width: 0; flex: 1; }}
    .meta-pills {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 5px;
      margin-bottom: 6px;
    }}
    .pill {{
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
      line-height: 1.4;
    }}
    .pill-pin {{
      background: rgba(249,115,22,0.16);
      color: #fdba74;
      border: 1px solid rgba(249,115,22,0.3);
    }}
    .pill-kw {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      background: rgba(251,191,36,0.12);
      color: #fbbf24;
      border: 1px solid rgba(251,191,36,0.24);
    }}
    .card-title {{
      margin: 0;
      font-size: 15.5px;
      font-weight: 750;
      line-height: 1.32;
      color: #fff;
      word-break: break-word;
    }}
    .card-summary {{
      margin: 5px 0 0;
      font-size: 13px;
      line-height: 1.48;
      color: var(--muted);
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }}
    .card-meta-foot {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      margin-top: 10px;
      padding-top: 10px;
      border-top: 1px solid rgba(31,41,55,0.85);
      font-size: 11.5px;
      color: var(--dim);
    }}
    .domain-txt {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      color: var(--cyan);
      max-width: 100%;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}
    .card-actions {{
      display: flex;
      gap: 8px;
      margin-top: 10px;
      flex-wrap: wrap;
    }}
    .card-actions .btn-sm {{ flex: 1 1 130px; }}
    .empty {{
      text-align: center;
      padding: 36px 20px;
      border: 1px dashed var(--border-strong);
      border-radius: var(--radius);
      color: var(--muted);
      background: rgba(17,24,39,0.5);
    }}
    .empty h3 {{ margin: 0 0 6px; color: #fff; font-size: 16px; }}
    .empty p {{ margin: 0 0 14px; font-size: 13.5px; }}
    /* DM Callout Section */
    .contact {{
      margin-top: 26px;
      background: linear-gradient(170deg, rgba(17,24,39,0.92), rgba(10,15,26,0.96));
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 20px;
      text-align: center;
    }}
    .contact h2 {{
      margin: 0 0 6px;
      font-size: 16.5px;
      font-weight: 800;
      color: #fff;
    }}
    .contact-sub {{
      margin: 0 auto 14px;
      max-width: 460px;
      font-size: 13.5px;
      line-height: 1.5;
      color: var(--muted);
    }}
    footer {{
      text-align: center;
      font-size: 12px;
      color: var(--dim);
      margin-top: 22px;
      line-height: 1.6;
    }}
    footer a {{ color: var(--cyan); text-decoration: none; }}
    @media (min-width: 520px) {{
      .thumb {{ flex: 0 0 90px; width: 90px; height: 90px; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <div class="hero-top">
        <img class="avatar" src="/static/avatar.jpg" alt="{html.escape(handle_clean)}">
        <div class="hero-info">
          <div class="hero-name-row">
            <h1 class="hero-name">{html.escape(display_name)}</h1>
            <span class="verified-pill">{total_count} sumber</span>
          </div>
          <p class="hero-tagline">{html.escape(tagline)}</p>
        </div>
      </div>
      <div class="hero-actions">
        <a class="btn btn-primary" href="{html.escape(ig_url)}" target="_blank" rel="noopener">DM Instagram {html.escape(handle_clean)} ↗</a>
      </div>
    </header>

    <div class="search-dock">
      <div class="search-box">
        <span class="search-icon" aria-hidden="true">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
        </span>
        <input id="q" class="search-input" type="search" autocomplete="off" placeholder='Cari repo, codex reset, atau keyword...'>
        <button id="clearBtn" class="clear-btn" type="button" aria-label="Hapus pencarian">×</button>
      </div>
      <div class="chips" id="chips" role="tablist" aria-label="Filter kategori">
        <button class="chip active" data-cat="all" type="button">Semua</button>
        <button class="chip" data-cat="viral_repo" type="button">Repo GitHub</button>
        <button class="chip" data-cat="breaking_tech" type="button">Breaking AI</button>
        <button class="chip" data-cat="bug_cve" type="button">Bug &amp; CVE</button>
        <button class="chip" data-cat="ai_tool" type="button">AI Tools</button>
        <button class="chip" data-cat="dev_workflow" type="button">Dev Tips</button>
      </div>
    </div>

    <div class="status-row">
      <span id="countText">Menampilkan <strong>{total_count}</strong> sumber terbaru</span>
      <span id="hintText">Ketik bebas · otomatis update</span>
    </div>

    <main id="list" class="list"></main>

    <section id="kontak" class="contact">
      <h2>Butuh sesuatu atau mau kolaborasi?</h2>
      <p class="contact-sub">Untuk jasa web/app, AI automation, endorse, atau tanya seputar konten, langsung DM saja ke Instagram <strong>{html.escape(handle_clean)}</strong>.</p>
      <a class="btn btn-primary" href="{html.escape(ig_url)}" target="_blank" rel="noopener">DM {html.escape(handle_clean)} ↗</a>
    </section>

    <footer>
      Semua sumber disinkronkan otomatis dari video Reels <a href="{html.escape(ig_url)}" target="_blank" rel="noopener">{html.escape(handle_clean)}</a>.
    </footer>
  </div>

  <script>
    const ALL_ITEMS = {items_json};
    let activeCat = "all";

    const qInput = document.getElementById("q");
    const clearBtn = document.getElementById("clearBtn");
    const listEl = document.getElementById("list");
    const countText = document.getElementById("countText");
    const chips = document.querySelectorAll("#chips .chip");

    function esc(s) {{
      return String(s || "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
    }}

    function fallbackLabel(cat) {{
      if (cat === "viral_repo") return "REPO";
      if (cat === "breaking_tech") return "NEWS";
      if (cat === "bug_cve") return "CVE";
      if (cat === "ai_tool") return "AI";
      if (cat === "dev_workflow") return "TIPS";
      return "LINK";
    }}

    function render() {{
      const q = (qInput.value || "").trim().toLowerCase();
      clearBtn.classList.toggle("show", q.length > 0);
      const tokens = q ? q.split(/\\s+/).filter(Boolean) : [];

      const filtered = ALL_ITEMS.filter(it => {{
        if (activeCat !== "all" && it.category !== activeCat) return false;
        if (!tokens.length) return true;
        return tokens.every(tok => it.search_text.includes(tok));
      }});

      const labelExtra = q ? ` untuk "<strong>${{esc(q)}}</strong>"` : "";
      countText.innerHTML = `Menampilkan <strong>${{filtered.length}}</strong> dari ${{ALL_ITEMS.length}} sumber${{labelExtra}}`;

      if (!filtered.length) {{
        listEl.innerHTML = `
          <div class="empty">
            <h3>Sumber tidak ditemukan</h3>
            <p>Coba kata kunci lain seperti <b>repo</b>, <b>github</b>, <b>ai</b>, atau reset filter kategori.</p>
            <button type="button" class="btn btn-ghost btn-sm" id="resetFilters">Reset Pencarian</button>
          </div>`;
        const rb = document.getElementById("resetFilters");
        if (rb) rb.onclick = () => {{ qInput.value = ""; activeCat = "all"; syncChips(); syncUrl(); render(); }};
        return;
      }}

      listEl.innerHTML = filtered.map(it => {{
        const thumb = it.cover_url
          ? `<img src="${{esc(it.cover_url)}}" alt="${{esc(it.title)}}" loading="lazy" onerror="this.remove(); this.parentElement.textContent='${{fallbackLabel(it.category)}}';">`
          : `<span style="color:${{esc(it.cat_color)}}">${{fallbackLabel(it.category)}}</span>`;
        const pinPill = it.is_pinned ? `<span class="pill pill-pin">★ Pilihan</span>` : "";
        const kwPill = it.dm_keyword ? `<span class="pill pill-kw">Komen: ${{esc(it.dm_keyword)}}</span>` : "";
        const reelBtn = it.ig_permalink
          ? `<a class="btn btn-ghost btn-sm" href="${{esc(it.ig_permalink)}}" target="_blank" rel="noopener">Tonton Reel ▶</a>`
          : "";
        const srcBtn = it.source_url
          ? `<a class="btn btn-primary btn-sm" href="/go/${{it.id}}" target="_blank" rel="noopener">Buka Sumber ↗</a>`
          : "";
        const domain = it.source_domain ? `<span class="domain-txt">${{esc(it.source_domain)}}</span>` : `<span></span>`;
        const metaRight = [it.date_label, `${{it.click_count}} klik`].filter(Boolean).join(" · ");

        return `
          <article class="res-card ${{it.is_pinned ? "pinned" : ""}}">
            <div class="card-top">
              <div class="thumb">${{thumb}}</div>
              <div class="card-body">
                <div class="meta-pills">
                  ${{pinPill}}
                  <span class="pill" style="color:${{esc(it.cat_color)}};background:${{esc(it.cat_bg)}}">${{esc(it.cat_label)}}</span>
                  ${{kwPill}}
                </div>
                <h2 class="card-title">${{esc(it.title)}}</h2>
                ${{it.summary ? `<p class="card-summary">${{esc(it.summary)}}</p>` : ""}}
              </div>
            </div>
            <div class="card-meta-foot">
              ${{domain}}
              <span>${{esc(metaRight)}}</span>
            </div>
            <div class="card-actions">
              ${{srcBtn}}
              ${{reelBtn}}
            </div>
          </article>`;
      }}).join("");
    }}

    function syncChips() {{
      chips.forEach(c => c.classList.toggle("active", c.dataset.cat === activeCat));
    }}

    function syncUrl() {{
      const u = new URL(location.href);
      const q = (qInput.value || "").trim();
      if (q) u.searchParams.set("q", q); else u.searchParams.delete("q");
      if (activeCat !== "all") u.searchParams.set("cat", activeCat); else u.searchParams.delete("cat");
      history.replaceState(null, "", u.pathname + u.search + u.hash);
    }}

    chips.forEach(chip => {{
      chip.addEventListener("click", () => {{
        activeCat = chip.dataset.cat || "all";
        syncChips();
        syncUrl();
        render();
      }});
    }});

    qInput.addEventListener("input", () => {{ syncUrl(); render(); }});
    clearBtn.addEventListener("click", () => {{ qInput.value = ""; syncUrl(); render(); qInput.focus(); }});

    // Hydrate initial query from URL (?q=...&cat=...)
    const initParams = new URLSearchParams(location.search);
    if (initParams.get("q")) qInput.value = initParams.get("q");
    if (initParams.get("cat")) {{
      activeCat = initParams.get("cat");
      syncChips();
    }}
    render();
  </script>
</body>
</html>"""
