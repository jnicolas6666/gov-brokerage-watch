# Personal Brain & Data Model

CanGovWatch separates **human-readable cleaned regulatory documents** (Markdown with YAML frontmatter) from **structured operational state and audit logs**, allowing the exact same schema to run locally on SQLite or in AWS production on **Amazon S3 + Amazon DynamoDB + Amazon Bedrock Knowledge Bases**.

---

## 1. Canonical Document Format (Identical in AWS & Local)

Every fetched government page is stripped of HTML boilerplate and stored as clean Markdown with standardized YAML frontmatter:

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

Why Markdown + YAML frontmatter:
- **AI-ready chunking:** Headings (`#`, `##`) and Markdown tables preserve tax brackets and annual limit tables cleanly for RAG and **Amazon Bedrock Knowledge Bases**.
- **Channel-agnostic:** Syncs natively to GitBook, internal wikis, or downstream enterprise search without lock-in.
- **Deterministic hashing:** Hashing canonical Markdown ignores dynamic scripts, session tokens, and CSS changes on government sites.

---

## 2. AWS Production Storage Architecture (`ca-central-1`)

### Document & Audit Store — Amazon S3 (SSE-KMS + Versioning)
- `s3://<bucket>/pages/current/<topic_id>/<lang>.md` — Latest verified clean Markdown (indexed by **Amazon Bedrock Knowledge Base**).
- `s3://<bucket>/snapshots/<topic_id>/<YYYY>/<MM>/<timestamp>_<lang>.md` — Immutable historical version written only when content changes (lifecycle to S3 Glacier Instant Retrieval after 90 days).
- `s3://<bucket>/changelog/changes.jsonl` — Append-only structured audit log (queryable via **Amazon Athena** or **QuickSight**).
- `s3://<bucket>/digests/<YYYY>/<MM>/digest_<YYYY-MM-DD>.html` — Archived daily bilingual digests.

### Operational State & Audit — Amazon DynamoDB
| Entity | AWS DynamoDB Table | Local SQLite Table | Purpose |
| --- | --- | --- | --- |
| Execution runs | `CanGovWatch-Runs` | `runs` | Run ID, mode, UTC start/end timestamps, counts (checked, changed, desync, errors, alerts) |
| Per-page state | `CanGovWatch-PageState` | `page_state` | Current SHA-256 hash, ETag, Last-Modified, official gov date, consecutive error counter |
| Snapshots | S3 `/snapshots/` + URI ref | `snapshots` | Historical cleaned text, extracted numeric facts JSON (`dollars`, `percents`, `years`) |
| Detected changes | `CanGovWatch-ChangeEvents` | `changes` | Severity, FR/EN parity status, numeric deltas, bilingual EN/FR summaries, linked KB IDs |
| Delivery audit | `CanGovWatch-NotificationAudit` | `notifications` | Recipient ID, role, channel (`SES`/`Teams`/`Digest`), delivery status, timestamp |
| Bilingual search | **Amazon Bedrock Knowledge Base** | `pages_fts` (SQLite FTS5) | Instant FR/EN keyword & semantic retrieval over latest verified government pages |

---

## 3. Local Reference Prototype Layout (`brain/`)

When running locally without AWS:

```text
brain/
├── regwatch.db                      # SQLite database + FTS5 full-text search index
├── CHANGELOG.md                     # Human-readable reverse-chronological bilingual changelog
├── changes.jsonl                    # Machine-readable audit stream
├── pages/<topic_id>/fr.md & en.md   # Current clean bilingual Markdown snapshots
└── snapshots/<topic_id>/            # Timestamped archive saved on every detected change
```
