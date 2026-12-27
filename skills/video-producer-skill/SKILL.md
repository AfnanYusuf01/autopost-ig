---
name: video-producer-skill
description: Menghasilkan sulih suara tanpa API key (edge-tts dengan prosodi per adegan / Voice Note asli + faster-whisper lokal), BGM 3 mood, SFX foley, dan render MP4 1080x1920 via Remotion multi-gaya.
---

# Video Producer Skill (`bot/skills/audio_engine.py` & `video_producer.py`)

## Opsi Suara (100% Tanpa API Key!)
1. **AI Voice Gratis Unlimited (`edge-tts`):**
   - `id-ID-ArdiNeural` (pria) atau `id-ID-GadisNeural` (wanita)
   - Otomatis mengatur `rate` & `pitch` berbeda per adegan (hook semangat, klik ceria, metric dramatis, outro hangat) + timestamp `WordBoundary` presisi.
2. **Voice Note Sendiri (Paling Natural):**
   - Balas draft di Telegram dengan *voice note* `.ogg` → dikonversi `ffmpeg`, lalu ditranskrip 100% lokal dengan `faster-whisper` (fallback proporsional otomatis jika belum terinstall).

## Mood Musik Otomatis per Gaya
- `saas_editorial` → `upbeat_tech` (116 BPM)
- `neo_brutalist` → `brutalist_groove` (108 BPM)
- `dark_terminal` → `dark_cyber` (122 BPM)

## Render Mode
- Desktop lokal: `REMOTION_GL=angle`
- VPS CPU tanpa GPU: `REMOTION_GL=swangle`
