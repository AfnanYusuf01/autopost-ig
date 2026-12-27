---
name: research-skill
description: Riset topik viral nyata dari GitHub Trending, Hacker News, GitHub Search API, dan riwayat Insights Instagram akun sendiri sebelum membuat naskah Reels.
---

# Research Skill (`bot/skills/research.py`)

## Tugas Utama
Menghasilkan 4 ide konten Reels Indonesia berbasis **fakta terverifikasi** (bukan karangan AI), dengan mempertimbangkan topik/gaya yang paling tinggi *saves* & *shares* di akun Instagram.

## Sumber Data Langsung (Gratis, Tanpa API Berbayar)
1. **GitHub Trending** (`github.com/trending`) — repo viral hari ini, bahasa, deskripsi, *stars today*, total *stars*.
2. **GitHub Search API** — dipakai otomatis saat user memberi topik spesifik (contoh: `/riset AI agent`).
3. **Hacker News Top Stories** — tren teknologi/bisnis/startup yang sedang ramai dibahas developer global.
4. **SQLite Insights History** — metrik akun sendiri (jika sudah terhubung IG) sebagai *feedback loop* topik.

## Format Output
Daftar 4 pitch JSON:
- `title`: judul singkat memancing penasaran
- `hook`: kalimat pembuka 0–3 detik
- `angle`: sudut bahasan yang relevan untuk audiens Indonesia
- `recommended_style`: `saas_editorial` | `neo_brutalist` | `dark_terminal`
- `verified_facts`: list fakta/angka/nama repo nyata
