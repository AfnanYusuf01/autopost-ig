---
name: ig-manager-skill
description: Mengelola 1 akun Instagram (upload Reels, penjadwalan, Insights, balas komentar, Auto-DM kata kunci) dengan arsitektur Dual-Driver (Official Meta Graph API atau instagrapi).
---

# IG Manager Skill (`bot/skills/ig_manager.py`)

## Dual-Driver Adapter (`IG_DRIVER` di `.env`)

### Mode 1: `IG_DRIVER=graph_api` (Resmi — Direkomendasikan)
- Gratis \$0 & aman dari blokir IP VPS.
- Cukup **Development Mode** di Meta App (tidak perlu App Review untuk 1 akun milik sendiri!).
- Mendukung: 2-step Reels publish lewat URL HTTPS sementara (`Caddy` + `/media/{token}.mp4`), perpanjang token 60 hari otomatis, Insights resmi, balas komentar, & **Private Reply Auto-DM resmi** via webhook.

### Mode 2: `IG_DRIVER=instagrapi` (Tidak Resmi — Tes Cepat)
- Langsung upload file MP4 dari disk (`clip_upload`) tanpa butuh domain/Meta App.
- Menyimpan sesi ke `data/ig_session.json`, mendukung `IG_PROXY` dan `IG_TOTP_SECRET` (2FA).
- Dilengkapi *rate-limiter* bawaan (`IG_MAX_DMS_PER_HOUR=15`) untuk mengurangi risiko checkpoint.
- **Peringatan:** Gunakan hati-hati untuk akun eksperimen; untuk akun utama jangka panjang selalu utamakan `graph_api`.
