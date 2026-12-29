# CanGovWatch — Canadian Government Brokerage Regulatory Watch Agent

**CanGovWatch** is an autonomous daily bilingual (**FR + EN**) Python agent built for Canadian self-directed brokerage teams. It queries official Canadian government pages (**CRA / ARC**), strips HTML noise into clean Markdown, maintains a searchable **Personal Brain** (Markdown + SQLite FTS5), detects numeric/rate/limit changes (e.g. *plafond de contribution CELI / TFSA limit*), flags **FR/EN desynchronization**, and distributes targeted alerts with a complete audit trail.

## What's Inside This Documentation

- **[Concept & System Architecture](docs/CONCEPT_AND_ARCHITECTURE.md)** — Problem statement, 5-swimlane architecture, design decisions, and v2 roadmap.
- **[BPMN 2.0 Process Map](docs/BPMN_PROCESS.md)** — End-to-end Mermaid BPMN swimlane diagram and 1-to-1 Python module traceability.
- **[Agent System Prompt](docs/SYSTEM_PROMPT.md)** — Canonical bilingual change-analysis prompt (active in `src/analyzer.py`) and Personal Brain Q&A prompt.
- **[Configuration & Bilingual Watchlist](docs/CONFIGURATION.md)** — How `watchlist.yaml`, `distribution.yaml`, and `.env` drive the agent.
- **[CLI, Daily Scheduler & Alerts](docs/OPERATIONS.md)** — Commands, Windows Task Scheduler daily automation, and automated test suite.
- **[Personal Brain & Data Model](docs/PERSONAL_BRAIN.md)** — Markdown frontmatter standard, versioned snapshots, and SQLite/FTS5 schema.
- **[Master Regulatory Change Log](brain/CHANGELOG.md)** — Live chronological record of captured and updated government pages.

## Quick Start

```powershell
cd gov-brokerage-watch

# 1. Run a full bilingual check (populates brain/, CHANGELOG.md, and output/dashboard.html)
python main.py run

# 2. Check watchlist health & bilingual parity
python main.py status

# 3. Search the agent's Personal Brain in FR or EN
python main.py query "plafond celi"
python main.py query "withholding"

# 4. Inspect change log
python main.py history

# 5. Schedule automatic daily run at 07:00
powershell -ExecutionPolicy Bypass -File .\scripts\setup_daily_schedule.ps1 -RunTime "07:00"
```

## Optional Upgrades (`.env`)

Copy `.env.example` to `.env`:
- **Claude Semantic Summaries:** set `ANTHROPIC_API_KEY` (without it, the deterministic numeric/diff analyzer runs at zero cost).
- **Microsoft Teams Alerts:** set `TEAMS_WEBHOOK_URL` and enable `teams_webhook` in `config/distribution.yaml`.
- **Email Alerts:** configure `SMTP_*` and enable `email_smtp` in `config/distribution.yaml`.
