"""
Skill 2: Copywriting & Creative Director Skill
Turns a topic + verified facts into a validated `DirectorJob` JSON with viral Indonesian script,
3-hook internal competition, smart visual style rotation, high-CTR cover metadata,
strict <=5 hashtags cap, real source_url in Auto-DM, and clean TTS phrasing.
"""
import re
from typing import Any

from bot.config import Config
from bot.skills.agy_client import call_agy_text, parse_json_loose
from bot.skills.research import load_content_preferences

VALID_STYLES = ("saas_editorial", "neo_brutalist", "dark_terminal")
VALID_CARDS = (
    "vs_compare",
    "list_checklist",
    "flow_nodes",
    "click_steps",
    "bar_leaderboard",
    "code_or_quote",
    "big_metric",
    "outro_cta",
)
VALID_PIPS = ("hook-square", "pip-right", "pip-left", "none", "outro-full")
VALID_EMOTIONS = ("shock", "suspense", "hype", "deadpan", "urgent", "warm")
VALID_TRANSITIONS = ("slam_zoom", "whip_left", "whip_right", "glitch_cut", "flip_up", "zoom_through")
VALID_LAYOUTS = ("classic", "spotlight_impact", "split_screen", "alert_banner", "kinetic_quote")

_ARC_EMOTIONS = ("shock", "suspense", "hype", "deadpan", "urgent", "hype", "warm")
_ARC_TRANSITIONS = ("slam_zoom", "glitch_cut", "whip_left", "flip_up", "whip_right", "slam_zoom", "zoom_through")
_ARC_LAYOUTS = ("spotlight_impact", "alert_banner", "classic", "kinetic_quote", "classic", "split_screen", "classic")

CATEGORY_LABELS = {
    "viral_repo": "VIRAL GITHUB",
    "breaking_tech": "BREAKING AI",
    "bug_cve": "BUG & CVE",
    "ai_tool": "AI TOOL",
    "dev_workflow": "DEV TIPS",
}


def _clean_narration_for_tts(text: str, brand_handle: str) -> str:
    s = str(text or "").strip()
    spoken_brand = brand_handle.lstrip("@").replace("_", " ").replace(".", " ").strip()
    if brand_handle and brand_handle in s:
        s = s.replace(brand_handle, spoken_brand)
    s = s.replace("@", "")
    return re.sub(r"\s+", " ", s).strip()


def _sanitize_director_job(
    raw: dict[str, Any],
    cfg: Config,
    preferred_style: str,
    category: str = "viral_repo",
    source_url: str = "",
    avoid_style: str | None = None,
    cover_defaults: dict[str, str] | None = None,
) -> dict[str, Any]:
    style = preferred_style if preferred_style in VALID_STYLES else str(raw.get("style", "saas_editorial"))
    if style not in VALID_STYLES:
        style = "saas_editorial"
    # Smart style rotation when auto
    if preferred_style not in VALID_STYLES and avoid_style in VALID_STYLES and style == avoid_style:
        rotation = [s for s in VALID_STYLES if s != avoid_style]
        style = rotation[0]

    scenes_in = raw.get("scenes") or []
    scenes_out = []
    for idx, sc in enumerate(scenes_in[:9], start=1):
        card_type = str(sc.get("cardType", "list_checklist"))
        if card_type not in VALID_CARDS:
            card_type = "list_checklist"
        mode = "dark" if str(sc.get("mode", "dark")).lower() == "dark" else "light"
        if style == "dark_terminal":
            mode = "dark"
        pip = str(sc.get("pip", "pip-right"))
        if pip not in VALID_PIPS:
            pip = "pip-right"
        if idx == 1:
            pip = "hook-square"
        narration = _clean_narration_for_tts(sc.get("narration", ""), cfg.brand_handle)
        if not narration:
            continue
        is_outro = card_type == "outro_cta"
        arc_i = len(scenes_out)
        em = str(sc.get("emotion", "")).lower().strip()
        if em not in VALID_EMOTIONS:
            em = "warm" if is_outro else _ARC_EMOTIONS[arc_i % len(_ARC_EMOTIONS)]
        tr = str(sc.get("transition", "")).lower().strip()
        if tr not in VALID_TRANSITIONS:
            tr = "zoom_through" if is_outro else _ARC_TRANSITIONS[arc_i % len(_ARC_TRANSITIONS)]
        ly = str(sc.get("layout", "")).lower().strip()
        if ly not in VALID_LAYOUTS or is_outro:
            ly = "classic" if is_outro else _ARC_LAYOUTS[arc_i % len(_ARC_LAYOUTS)]
        if scenes_out and not is_outro:
            if em == scenes_out[-1]["emotion"]:
                em = next(x for x in VALID_EMOTIONS if x != em and x != "warm")
            if ly == scenes_out[-1]["layout"]:
                ly = next(x for x in ("spotlight_impact", "split_screen", "alert_banner", "kinetic_quote", "classic") if x != ly)

        scenes_out.append(
            {
                "id": f"s{len(scenes_out) + 1}",
                "mode": "dark" if is_outro else mode,
                "pip": "outro-full" if is_outro else pip,
                "eyebrow": None if is_outro else (sc.get("eyebrow") or None),
                "serifLead": None if is_outro else (sc.get("serifLead") or None),
                "headline": None if is_outro else (sc.get("headline") or None),
                "subPill": None if is_outro else (sc.get("subPill") or None),
                "narration": narration,
                "voiceStyle": str(sc.get("voiceStyle", "warm, confident young Indonesian male creator, neutral Jakarta accent")),
                "highlights": [str(h) for h in (sc.get("highlights") or []) if str(h).strip()][:6],
                "cardType": card_type,
                "cardData": sc.get("cardData") if isinstance(sc.get("cardData"), dict) else {},
                "emotion": em,
                "transition": tr,
                "layout": ly,
            }
        )

    dm_kw = str(raw.get("dmKeyword", "INFO")).upper().replace(" ", "")
    dm_kw = re.sub(r"[^A-Z0-9_]", "", dm_kw)[:16] or "INFO"

    # Ensure last scene is outro_cta with clean empty header fields
    if scenes_out:
        last = scenes_out[-1]
        if last["cardType"] != "outro_cta":
            spoken_brand = cfg.brand_handle.lstrip("@").replace("_", " ").replace(".", " ").strip()
            scenes_out.append(
                {
                    "id": f"s{len(scenes_out) + 1}",
                    "mode": "dark",
                    "pip": "outro-full",
                    "eyebrow": None,
                    "serifLead": None,
                    "headline": None,
                    "subPill": None,
                    "narration": f"Mau info dan link lengkapnya? Komen {dm_kw}, nanti langsung aku kirim ke DM kamu. Jangan lupa ikuti {spoken_brand} ya!",
                    "voiceStyle": "warm, smiling, inviting young Indonesian male tech creator wrapping up directly to camera",
                    "highlights": [dm_kw],
                    "cardType": "outro_cta",
                    "cardData": {
                        "keyword": dm_kw,
                        "dmSentText": "Link lengkap terkirim ke DM ✓",
                        "followLabel": f"+ Ikuti {cfg.brand_handle}",
                    },
                    "emotion": "warm",
                    "transition": "zoom_through",
                    "layout": "classic",
                }
            )
        else:
            last["pip"] = "outro-full"
            last["mode"] = "dark"
            last["eyebrow"] = None
            last["serifLead"] = None
            last["headline"] = None
            last["subPill"] = None
            last["emotion"] = "warm"
            last["transition"] = "zoom_through"
            last["layout"] = "classic"

    dm_reply = str(raw.get("dmReplyText", f"Halo! Ini link & info yang kamu minta ya: {source_url or ''}")).strip()
    if source_url:
        if "[LINK]" in dm_reply:
            dm_reply = dm_reply.replace("[LINK]", source_url)
        elif source_url not in dm_reply:
            dm_reply = f"{dm_reply}\n\n🔗 {source_url}"
    else:
        dm_reply = dm_reply.replace("[LINK]", "").strip()
    if "link bio" not in dm_reply.lower() and "link di bio" not in dm_reply.lower():
        dm_reply = f"{dm_reply}\n\n📂 Cari arsip repo & berita AI lainnya di link bio!".strip()

    # Instagram official best practice: strictly <= 5 relevant hashtags per post
    raw_tags = raw.get("hashtags") or ["#aitools", "#tipsai", "#developer", "#github", "#teknologi"]
    hashtags = [str(h) if str(h).startswith("#") else f"#{h}" for h in raw_tags if str(h).strip()][:5]

    cd = cover_defaults or {}
    first_scene = scenes_out[0] if scenes_out else {}
    cover_kicker = str(raw.get("coverKicker") or cd.get("kicker") or first_scene.get("serifLead") or "Wajib tahu hari ini").strip()[:42]
    cover_headline = str(raw.get("coverHeadline") or cd.get("headline") or first_scene.get("headline") or raw.get("topic") or "REPO VIRAL").upper().strip()[:32]
    cover_badge = str(raw.get("coverBadge") or cd.get("badge") or "").strip()[:18]
    category_label = str(raw.get("categoryLabel") or CATEGORY_LABELS.get(category, "VIRAL AI & TECH")).upper().strip()[:24]

    return {
        "topic": str(raw.get("topic", "Konten Reels Viral")).strip(),
        "style": style,
        "brandHandle": cfg.brand_handle,
        "caption": str(raw.get("caption", "")).strip(),
        "hashtags": hashtags,
        "dmKeyword": dm_kw,
        "dmReplyText": dm_reply,
        "sourceUrl": source_url,
        "coverKicker": cover_kicker,
        "coverHeadline": cover_headline,
        "coverBadge": cover_badge,
        "categoryLabel": category_label,
        "scenes": scenes_out,
    }


def generate_director_job(
    cfg: Config,
    topic: str,
    verified_facts: list[str] | None = None,
    preferred_style: str = "auto",
    scene_count: int = 7,
    category: str = "viral_repo",
    source_url: str = "",
    growth_lessons: list[str] | None = None,
    avoid_style: str | None = None,
    cover_defaults: dict[str, str] | None = None,
) -> dict[str, Any]:
    style_hint = (
        f'WAJIB gunakan style: "{preferred_style}".'
        if preferred_style in VALID_STYLES
        else (
            'Pilih style paling cocok secara kreatif: "saas_editorial" (tools AI/SaaS/repo populer), '
            '"neo_brutalist" (bisnis/strategi/edukasi/keuangan/berita besar), atau "dark_terminal" (coding/VPS/Docker/bug/CVE/benchmark dev).'
            + (f' Usahakan jangan sama dengan "{avoid_style}" agar tampilan feed bervariasi.' if avoid_style in VALID_STYLES else "")
        )
    )

    facts_block = "\n".join(f"- {f}" for f in (verified_facts or [])) or "- Gunakan hanya pengetahuan umum yang akurat, jangan mengarang angka statistik spesifik."
    lessons_block = "\n".join(f"- {l}" for l in (growth_lessons or [])) or "- Fokus retensi 3 detik pertama, saves & shares."
    prefs = load_content_preferences(cfg)
    enabled_refs = [
        a for a in (prefs.get("reference_accounts") or [])
        if isinstance(a, dict) and a.get("enabled", True)
    ]
    ref_lines: list[str] = []
    for a in enabled_refs:
        handle = str(a.get("handle") or "").strip()
        focus = str(a.get("focus") or "").strip()
        if focus:
            ref_lines.append(f"- Fokus referensi ({handle}): {focus}" if handle else f"- Fokus referensi: {focus}")
    for note in prefs.get("editorial_notes") or []:
        ref_lines.append(f"- {note}")
    ref_lines.append("- ATURAN PENTING: Akun referensi hanya untuk arah bahan konten; JANGAN pernah menyebut handle akun referensi di dalam narration atau caption.")
    prefs_block = "\n".join(ref_lines) if (enabled_refs or prefs.get("editorial_notes")) else ""
    prefs_section = f"\nPREFERENSI REFERENSI KONTEN:\n{prefs_block}\n" if prefs_block else ""
    url_hint = f"SOURCE URL RESMI (masukkan langsung ke dmReplyText, JANGAN pakai [LINK]): {source_url}" if source_url else "Sertakan pesan DM ramah."

    prompt = f"""Kamu adalah Creative Director & Viral Scriptwriter Instagram Reels Indonesia terbaik (target pertumbuhan akun viral dalam 90 hari).
Buat naskah video vertikal 9:16 ber-retensi tinggi yang PADAT & CEPAT (~40–55 detik, tepat {scene_count} adegan) dalam Bahasa Indonesia santai, tajam, konsisten memakai sapaan "aku/kamu" (JANGAN campur "gue/lu" dan "aku/kamu", JANGAN pakai simbol "@" di dalam `narration` agar suara TTS natural).

KATEGORI: {category}
TOPIK: {topic}
BRAND HANDLE: {cfg.brand_handle}
{style_hint}
{url_hint}

FAKTA TERVERIFIKASI:
{facts_block}

PELAJARAN GROWTH EVALUATOR:
{lessons_block}
{prefs_section}
PROSES INTERNAL SEBELUM MENULIS:
1. Buat 3 kandidat hook 0-3 detik (pattern interrupt / angka spesifik / curiosity gap).
2. Pilih 1 hook TERKUAT untuk adegan `s1`.
3. Buat teks thumbnail cover (`coverKicker`, `coverHeadline` 2–4 kata KAPITAL super tajam untuk grid 1:1, `coverBadge` 1–2 kata/angka pendek seperti "173K ★", "CVE KRITIS", "GRATIS").

ATURAN ROLLERCOASTER EMOSI & VISUAL (WAJIB!):
- Setiap adegan WAJIB memiliki `emotion`, `transition`, dan `layout` yang BERVARIASI (JANGAN pernah mengulang `emotion` atau `layout` yang sama di 2 adegan berurutan!):
  - `emotion`: `"shock"` (cepat + tinggi + Vine Boom), `"suspense"` (lambat + dalam + musik merendah), `"hype"` (semangat + tinggi), `"deadpan"` (datar kering + record scratch + rimshot), `"urgent"` (cepat + breaking alert), `"warm"` (hangat untuk outro).
  - `transition`: `"slam_zoom"` (zoom keras + getar kamera + flash), `"glitch_cut"` (glitch RGB + scanline), `"whip_left"`, `"whip_right"`, `"flip_up"` (tilt 3D), `"zoom_through"`.
  - `layout`: `"spotlight_impact"` (layar penuh angka/headline raksasa + bracket dramatis), `"split_screen"` (layar terbelah atas-vs-bawah kontras tinggi!), `"alert_banner"` (ticker berita darurat atas-bawah), `"kinetic_quote"` (avatar besar di tengah + kartu kutipan/punchline), `"classic"` (kartu utama + avatar sudut).
- Pola rollercoaster ideal 7 adegan:
  s1 (shock + spotlight_impact + slam_zoom) -> s2 (suspense + alert_banner + glitch_cut) -> s3 (hype + classic + whip_left) -> s4 (deadpan + kinetic_quote + flip_up) -> s5 (urgent + classic + whip_right) -> s6 (hype + split_screen + slam_zoom) -> s7 (warm + classic/outro_cta + zoom_through).

ATURAN STRUKTUR:
- Adegan 1: hook terkuat 0-3 detik, pip="hook-square", cardType="vs_compare" atau "big_metric", serifLead italic + headline kapital maks 3 kata.
- Adegan tengah: variasi bergantian mode "light" dan "dark" (kecuali dark_terminal semua dark) serta variasikan cardType dari daftar berikut:
  1. "vs_compare": {{"left":{{"icon":"💳","title":"...","badge":"..."}},"right":{{"icon":"⚡","title":"...","badge":"..."}}}}
  2. "list_checklist": {{"title":"...","items":[{{"icon":"✅","label":"...","sub":"...","badge":"..."}}],"ctaPill":"..."}} (maks 4 item)
  3. "flow_nodes": {{"hub":"...","nodes":[{{"icon":"...","label":"...","sub":"..."}}]}} (tepat 3 node)
  4. "click_steps": {{"title":"...","steps":[{{"title":"...","sub":"..."}}]}} (tepat 3 step, narasi WAJIB menyebut kata "klik" 3 kali!)
  5. "bar_leaderboard": {{"title":"...","rows":[{{"label":"...","value":"...","pct":85}}]}} (maks 4 baris)
  6. "code_or_quote": {{"title":"terminal.sh","lines":["$ cmd 1","output 2"]}} (maks 4 baris valid)
  7. "big_metric": {{"value":"100%","caption":"..."}}
- Adegan terakhir: pip="outro-full", mode="dark", eyebrow=null, serifLead=null, headline=null, subPill=null, cardType="outro_cta", cardData={{"keyword":"1_KATA_KAPITAL","dmSentText":"... ✓","followLabel":"+ Ikuti {cfg.brand_handle}"}}.
- Tiap adegan "narration" 1-2 kalimat ringkas bertenaga (total semua adegan 110–145 kata agar completion rate tinggi!).
- "highlights": 1 frasa kunci (1-3 kata persis ada di narration) untuk diberi kotak highlight!
- "hashtags": TEPAT 5 hashtag paling relevan (aturan Instagram terbaru maks 5 hashtag!).

Kembalikan HANYA JSON object valid:
{{
  "topic": "{topic}",
  "style": "saas_editorial",
  "coverKicker": "frasa pemicu 2-4 kata",
  "coverHeadline": "JUDUL COVER TAJAM",
  "coverBadge": "173K ★",
  "categoryLabel": "{CATEGORY_LABELS.get(category, 'VIRAL AI & TECH')}",
  "dmKeyword": "KATAKUNCI",
  "dmReplyText": "pesan DM ramah lengkap dengan link asli (tanpa placeholder [LINK])",
  "caption": "caption Instagram menarik siap post + ajakan komen keyword",
  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5"],
  "scenes": [ ... ]
}}"""

    last_err: Exception | None = None
    for _attempt in range(2):
        try:
            raw = parse_json_loose(call_agy_text(cfg, prompt))
            if not isinstance(raw, dict):
                raise RuntimeError("Copywriter output is not a JSON object")
            return _sanitize_director_job(
                raw,
                cfg,
                preferred_style,
                category=category,
                source_url=source_url,
                avoid_style=avoid_style,
                cover_defaults=cover_defaults,
            )
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Copywriter JSON parse gagal: {last_err}")
