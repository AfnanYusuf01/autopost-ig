---
name: growth-evaluator-skill
description: Autonomous 90-day Instagram growth loop running nightly research/render (01:00 WIB), morning video briefing (06:00 WIB), hourly publish/Auto-DM/snapshot (:15), and evening executive report (18:00 WIB).
---

# Growth Evaluator Skill (`bot/skills/growth_evaluator.py`)

Drives the full autonomous content and growth flywheel on `Asia/Jakarta` (WIB):

- **`cron-nightly` (01:00 WIB):** Runs deep multi-source research, picks the mandatory viral GitHub repo (+ breaking tech when `impact_score >= 80`), writes 3-hook script, renders MP4 with QA (`ffprobe` + `volumedetect`), saves 72h online preview token, upserts Auto-DM rule, schedules prime-time slot (`12:00` / `19:00 WIB`).
- **`cron-morning` (06:00 WIB):** Refreshes preview TTL and pushes Telegram briefing with clickable `/watch/{token}` online player link, direct MP4 link, and Studio Dashboard link. Self-heals if nightly failed.
- **`cron-hourly` (`:15` WIB):** Publishes due scheduled Reels, polls comments for Auto-DM keywords (safe hourly throttle), snapshots live IG metrics, updates `data/growth_memory.json`, and scans HN breaking spikes.
- **`cron-evening` (18:00 WIB):** Pulls live stats + 24h deltas, asks `agy` to evaluate progress on the 90-day roadmap (Days 1–30 calibration, 31–60 scale, 61–90 authority), stores 2 concrete lessons in SQLite `growth_lessons`, and pushes the Indonesian report to Telegram.
