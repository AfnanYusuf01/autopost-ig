---
name: research-skill
description: Deep daily multi-source trend research (GitHub Trending daily/weekly, GitHub Search, Google News AI/bugs RSS, tech RSS, Hacker News, Reddit, CISA KEV) with anti-duplicate filtering and growth memory.
---

# Research Skill (`bot/skills/research.py`)

Gathers verified live signals without requiring any paid API keys:
1. **Mandatory Viral GitHub Repos:** Daily & weekly GitHub Trending + recent high-star AI/dev repos.
2. **Breaking AI & Tech News:** Google News RSS for Gemini/Claude/Antigravity/OpenAI updates, quota resets, model releases, outages + TechCrunch AI, The Verge AI, Ars Technica, OpenAI RSS.
3. **Developer Pulse:** Hacker News Top Stories + Reddit (`r/LocalLLaMA`, `r/MachineLearning`, `r/programming`).
4. **International Critical Bugs / CVEs:** CISA Known Exploited Vulnerabilities JSON catalog.

Feeds anti-duplicate history (21 days) and `growth_lessons` into `agy` to produce `mandatory_repo_pitch`, `breaking_tech_pitch` (with `impact_score` 0–100), and 2 backup pitches.

## Content Reference Preferences (`data/content_preferences.json`)

Stores curated reference accounts (e.g., `@gittrend.io`) and editorial notes used strictly as directional inspiration for open-source content curation (never copied or named in scripts/captions). Manage via:
- `python3 -m bot.cli refs list`
- `python3 -m bot.cli refs add <handle> --url <url> --focus <focus> [--use-as <text>] [--platform instagram]`
- `python3 -m bot.cli refs remove <handle>`

When `reference_accounts` define `github_queries`, research automatically queries GitHub Search API for matching open-source repos (`RECENT_30D` / `RECENT_90D` placeholders) and opportunistically attempts official Meta Graph API `business_discovery` (silently skipped if app permission is unavailable).
