# IG Reels Studio — 100% Antigravity CLI (`agy`) + Telegram + VPS + Instagram

Studio Reels Instagram otomatis & *self-hosted* berbasis **Google Antigravity CLI (`agy`) + Remotion + Python + 4 Skill Modular** — **TANPA `GEMINI_API_KEY` sama sekali**.

## Kenapa Tanpa API Key?
- **Riset & Copywriting** dijalankan langsung lewat **`agy -p`** (memakai akun Antigravity yang sudah kamu login-kan sekali dengan `agy login`).
- **Suara AI** memakai **`edge-tts`** gratis tanpa limit (`id-ID-ArdiNeural` / `id-ID-GadisNeural`) dengan variasi prosodi per adegan, **atau** kirim **Voice Note asli kamu** via Telegram (disinkronkan lokal dengan `faster-whisper`!).
- **Musik BGM 3 mood, SFX foley, & render video 1080×1920** 100% lokal di VPS.

---

## 1. Setup Cepat di VPS Ubuntu (1x Login Antigravity)
Spesifikasi disarankan: **4 vCPU, 8 GB RAM, 50 GB SSD** (Ubuntu 24.04).

```bash
cp .env.example .env
nano .env   # isi TELEGRAM_BOT_TOKEN, ADMIN_TELEGRAM_ID, dan config IG (tanpa GEMINI_API_KEY!)

# Build image (sudah otomatis install Antigravity CLI `agy`)
docker compose build

# Login akun Antigravity SEKALI saja (tersimpan permanen di Docker volume `agy_auth`)
docker compose run --rm bot agy login

# Jalankan bot + webhook + HTTPS Caddy
PUBLIC_DOMAIN=reels.domainkamu.com docker compose up -d
```

*(Bonus: di VPS kamu juga bisa memantau/remote sesi Antigravity langsung lewat web/HP dengan perintah `agy remote-control start`!)*

---

## 2. Setup Telegram Bot (`@BotFather`)
1. Buka **@BotFather** di Telegram → `/newbot` → salin `TELEGRAM_BOT_TOKEN`.
2. Buka **@userinfobot** → salin angka ID milikmu ke `ADMIN_TELEGRAM_ID`.

## 3. Menyambungkan 1 Akun Instagram
- **Opsi A (Direkomendasikan — Resmi & Gratis):** `IG_DRIVER=graph_api` (Meta App **Development Mode**, tidak perlu App Review untuk 1 akun milik sendiri!).
- **Opsi B (Tes Cepat — Tidak Resmi):** `IG_DRIVER=instagrapi` (isi `IG_USERNAME` & `IG_PASSWORD`; sesi tersimpan di `data/ig_session.json`).

---

## 4. Perintah Telegram Harian
- `/riset [topik]` — Cari 4 ide viral nyata (GitHub Trending + Hacker News) via `agy`
- `/buat [topik]` — Bikin naskah FYP + storyboard + tombol `[Render AI Voice]`, `[Ganti Gaya]`, `[Pakai Voice Note Sendiri]`
- `/gaya [auto|saas_editorial|neo_brutalist|dark_terminal]` — Ubah gaya default
- `/stats` — Insights akun Instagram
- `/auto_dm REPO Ini link 5 repo-nya: https://...` — Pasang rule Auto-DM kata kunci
- `/queue` — Lihat riwayat & jadwal tayang

## 5. Tes Lokal via CLI (Tanpa API Key)
```bash
uv run python3 -m bot.cli research "AI developer tools"
uv run python3 -m bot.cli draft "3 trik hemat VPS" --style dark_terminal --out data/agy_draft.json
uv run python3 -m bot.cli render data/agy_draft.json --voice-name id-ID-ArdiNeural --out demo.mp4
```
