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
