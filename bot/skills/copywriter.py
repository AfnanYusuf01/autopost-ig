"""
Skill 2: Copywriting & Creative Director Skill
Turns a topic + verified facts into a validated `DirectorJob` JSON with viral Indonesian script,
smart visual style choice, varied card archetypes, highlight words, caption, hashtags, and Auto-DM keyword.
"""
import json
from typing import Any

from bot.config import Config
from bot.skills.agy_client import call_agy_text, parse_json_loose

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


def _sanitize_director_job(raw: dict[str, Any], cfg: Config, preferred_style: str) -> dict[str, Any]:
    style = preferred_style if preferred_style in VALID_STYLES else str(raw.get("style", "saas_editorial"))
    if style not in VALID_STYLES:
        style = "saas_editorial"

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
        narration = str(sc.get("narration", "")).strip()
        if not narration:
            continue
        scenes_out.append(
            {
                "id": f"s{len(scenes_out) + 1}",
                "mode": mode,
                "pip": pip,
                "eyebrow": sc.get("eyebrow") or None,
                "serifLead": sc.get("serifLead") or None,
                "headline": sc.get("headline") or None,
                "subPill": sc.get("subPill") or None,
                "narration": narration,
                "voiceStyle": str(sc.get("voiceStyle", "warm, confident young Indonesian male creator, neutral Jakarta accent")),
                "highlights": [str(h) for h in (sc.get("highlights") or []) if str(h).strip()][:6],
                "cardType": card_type,
                "cardData": sc.get("cardData") if isinstance(sc.get("cardData"), dict) else {},
            }
        )

    # Ensure last scene is outro_cta
    if scenes_out:
        last = scenes_out[-1]
        if last["cardType"] != "outro_cta":
            kw = str(raw.get("dmKeyword", "INFO")).upper().strip() or "INFO"
            scenes_out.append(
                {
                    "id": f"s{len(scenes_out) + 1}",
                    "mode": "dark",
                    "pip": "outro-full",
                    "eyebrow": None,
                    "serifLead": None,
                    "headline": None,
                    "subPill": None,
                    "narration": f"Mau info dan link lengkapnya? Komen {kw}, nanti aku kirim langsung ke DM kamu. Jangan lupa ikuti ya!",
                    "voiceStyle": "warm, smiling, inviting young Indonesian male tech creator wrapping up directly to camera",
                    "highlights": [kw],
                    "cardType": "outro_cta",
                    "cardData": {
                        "keyword": kw,
                        "dmSentText": "Link lengkap terkirim ke DM ✓",
                        "followLabel": f"+ Ikuti {cfg.brand_handle}",
                    },
                }
            )
        else:
            last["pip"] = "outro-full"
            last["mode"] = "dark"

    dm_kw = str(raw.get("dmKeyword", "INFO")).upper().replace(" ", "")[:16] or "INFO"
    hashtags = [str(h) if str(h).startswith("#") else f"#{h}" for h in (raw.get("hashtags") or ["#aitools", "#tipsai", "#developer"])][:8]

    return {
        "topic": str(raw.get("topic", "Konten Reels Viral")).strip(),
        "style": style,
        "brandHandle": cfg.brand_handle,
        "caption": str(raw.get("caption", "")).strip(),
        "hashtags": hashtags,
        "dmKeyword": dm_kw,
        "dmReplyText": str(raw.get("dmReplyText", f"Halo! Ini info & link yang kamu minta ya 🚀")).strip(),
        "scenes": scenes_out,
    }


def generate_director_job(
    cfg: Config,
    topic: str,
    verified_facts: list[str] | None = None,
    preferred_style: str = "auto",
    scene_count: int = 7,
) -> dict[str, Any]:
    style_hint = (
        f"WAJIB gunakan style: \"{preferred_style}\"."
        if preferred_style in VALID_STYLES
        else "Pilih style paling cocok secara kreatif: \"saas_editorial\" (tools AI/SaaS/repo populer), \"neo_brutalist\" (bisnis/strategi/edukasi/keuangan), atau \"dark_terminal\" (coding/VPS/Docker/benchmark dev)."
    )

    facts_block = "\n".join(f"- {f}" for f in (verified_facts or [])) or "- Gunakan hanya pengetahuan umum yang akurat, jangan mengarang angka statistik spesifik."

    prompt = f"""Kamu adalah Creative Director & Scriptwriter Instagram Reels Indonesia terbaik.
Buat naskah video vertikal 9:16 ber-retensi tinggi (~50–70 detik, tepat {scene_count} adegan) dalam Bahasa Indonesia santai gaya kreator Jakarta (seperti @ridho.kreator — tajam, padat, tanpa basa-basi "halo guys").

TOPIK: {topic}
BRAND HANDLE: {cfg.brand_handle}
{style_hint}
FAKTA TERVERIFIKASI:
{facts_block}

ATURAN STRUKTUR:
- Adegan 1: hook kuat 0-3 detik, pip="hook-square", cardType="vs_compare" atau "big_metric", serifLead italic + headline kapital maks 3 kata.
- Adegan tengah: variasi bergantian mode "light" dan "dark" (kecuali dark_terminal semua dark) serta variasikan cardType dari daftar berikut:
  1. "vs_compare": {{"left":{{"icon":"💳","title":"...","badge":"..."}},"right":{{"icon":"⚡","title":"...","badge":"..."}}}}
  2. "list_checklist": {{"title":"...","items":[{{"icon":"✅","label":"...","sub":"...","badge":"..."}}],"ctaPill":"..."}} (maks 4-5 item)
  3. "flow_nodes": {{"hub":"...","nodes":[{{"icon":"...","label":"...","sub":"..."}}]}} (tepat 3 node)
  4. "click_steps": {{"title":"...","steps":[{{"title":"...","sub":"..."}}]}} (tepat 3 step, narasi WAJIB menyebut kata "klik" 3 kali!)
  5. "bar_leaderboard": {{"title":"...","rows":[{{"label":"...","value":"...","pct":85}}]}} (maks 5 baris)
  6. "code_or_quote": {{"title":"terminal.sh","lines":["$ cmd 1","output 2"]}} (maks 4 baris)
  7. "big_metric": {{"value":"100%","caption":"..."}}
- Adegan terakhir: pip="outro-full", mode="dark", cardType="outro_cta", cardData={{"keyword":"1_KATA_KAPITAL","dmSentText":"... ✓","followLabel":"+ Ikuti {cfg.brand_handle}"}}.
- Tiap adegan "narration" 1-2 kalimat singkat yang enak diucapkan (total semua adegan 135-185 kata).
- "highlights": 1 frasa kunci (1-3 kata persis ada di narration) untuk diberi kotak highlight!

Kembalikan HANYA JSON object valid:
{{
  "topic": "{topic}",
  "style": "saas_editorial",
  "dmKeyword": "KATAKUNCI",
  "dmReplyText": "pesan DM ramah lengkap dengan placeholder [LINK]",
  "caption": "caption Instagram menarik siap post",
  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5"],
  "scenes": [ ... ]
}}"""

    last_err: Exception | None = None
    for _attempt in range(2):
        try:
            raw = parse_json_loose(call_agy_text(cfg, prompt))
            if not isinstance(raw, dict):
                raise RuntimeError("Copywriter output is not a JSON object")
            return _sanitize_director_job(raw, cfg, preferred_style)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Copywriter JSON parse gagal: {last_err}")
