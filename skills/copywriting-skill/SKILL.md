---
name: copywriting-skill
description: Indonesian viral Reels scriptwriter and Creative Director with 3-hook competition, smart style rotation, clean TTS phrasing, and verified source URL injection into Auto-DM replies.
---

# Copywriting Skill (`bot/skills/copywriter.py`)

Produces a validated `DirectorJob` JSON targeting high retention, saves, and shares:
- Generates 3 hook candidates internally and selects the strongest 0–3s hook for `s1`.
- Rotates visual styles (`saas_editorial`, `neo_brutalist`, `dark_terminal`) automatically when `auto`.
- Enforces consistent `aku/kamu` Indonesian spoken style and strips `@` from TTS narration.
- Always injects the real verified `source_url` into `dmReplyText` (never `[LINK]`).
- Keeps `outro_cta` header fields empty so the presenter avatar is never overlapped.
