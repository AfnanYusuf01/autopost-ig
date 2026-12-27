---
name: copywriting-skill
description: Penulis naskah Reels FYP bahasa Indonesia & Creative Director otomatis yang mengubah topik + fakta menjadi JSON DirectorJob tervalidasi untuk 3 gaya visual berbeda.
---

# Copywriting Skill (`bot/skills/copywriter.py`)

## Prinsip Naskah Retensi Tinggi
1. **Hook 0–3 detik** (*pattern interrupt*): pertanyaan tajam, kontras harga, atau fakta mengejutkan — langsung ke inti tanpa basa-basi *"halo guys"*.
2. **Ritme 1 ide per adegan** (6–9 adegan, total 45–75 detik, ~140–190 kata): kalimat pendek, natural gaya ngobrol Jakarta.
3. **Pemilihan Gaya Otomatis (Creative Director):**
   - `saas_editorial` — Review AI tools, SaaS, aplikasi, framework keuangan, daftar repo populer.
   - `neo_brutalist` — Edukasi bisnis, strategi marketing, psikologi uang, studi kasus, tips produktivitas.
   - `dark_terminal` — Coding, VPS/Linux, Docker, perbandingan model AI, workflow developer mendalam.
4. **Variasi Kartu Visual:** Wajib memvariasikan archetype (`vs_compare`, `list_checklist`, `flow_nodes`, `click_steps`, `bar_leaderboard`, `code_or_quote`, `big_metric`, `outro_cta`).
5. **CTA Konversi Komentar:** Tutup dengan kata kunci singkat 1 kata (contoh: `REPO`, `TEMPLATE`, `VPS`) yang nyambung dengan rule Auto-DM.

## Output JSON (`DirectorJob`)
Berisi `style`, `brandHandle`, `caption`, `hashtags`, `dmKeyword`, `dmReplyText`, dan array `scenes[]` lengkap dengan `narration`, `highlights`, `cardType`, dan `cardData`.
