# Personal Brain & Data Model

CanGovWatch maintains a dual-layer **Personal Brain** inside `brain/` — combining **human-readable Markdown files** (compatible with GitBook and any Markdown-based knowledge base) with a **SQLite database + FTS5 full-text search index** for deterministic diffing and auditability.

## Directory Layout

```text
brain/
├── regwatch.db                      # SQLite state, snapshots, changes, notifications, FTS5 search
├── CHANGELOG.md                     # Human-readable master bilingual change log
├── changes.jsonl                    # Machine-readable audit stream (for Power BI / automation)
├── pages/
│   └── <topic_id>/
│       ├── fr.md                    # Latest cleaned French page with YAML frontmatter
│       └── en.md                    # Latest cleaned English page with YAML frontmatter
└── snapshots/
    └── <topic_id>/
        └── YYYYMMDD_HHMMSS_fr.md    # Immutable timestamped archive on every detected change
```

## Frontmatter Standard

Every cleaned Markdown page stored in `brain/pages/<topic_id>/` includes canonical metadata:

```yaml
---
topic_id: registered-plan-limits
lang: fr
title: "Plafonds des CD, des PD, des REER, des RPDB, des RVDAA, des CELI, MGAP et le MSGAP"
organism: "CRA / ARC"
category: tax-limits
source_url: "https://www.canada.ca/fr/agence-revenu/..."
kb_references: [R-RF-02, R-ACC-01, R-ACC-03]
official_date_modified: "2026-12-01"
last_verified: "2026-12-29T17:35:42+00:00"
content_hash: "bcb13e2a1705..."
word_count: 1319
---
```

## SQLite Schema (`brain/regwatch.db`)

| Table | Purpose |
| --- | --- |
| `runs` | Every scheduled or manual execution: mode, timestamps, topics checked, changes, desyncs, errors, alerts sent |
| `page_state` | Current state per `(topic_id, lang)`: ETag, Last-Modified, official gov date, SHA-256 hash, consecutive failure count |
| `snapshots` | Full historical Markdown text, extracted numeric facts JSON, and archive path for every version |
| `changes` | Structured change event: severity, FR/EN parity status, numeric deltas JSON, EN/FR summaries, unified diffs, linked KB IDs |
| `notifications` | Complete distribution audit trail: recipient, role, channel, delivery status, timestamp |
| `pages_fts` | SQLite FTS5 virtual table powering instant bilingual search (`python main.py query`) |
