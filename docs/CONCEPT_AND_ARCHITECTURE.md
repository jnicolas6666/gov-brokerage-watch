# CanGovWatch — Canadian Government Brokerage Regulatory Watch Agent

## 1. Concept & Problem Statement

In a Canadian self-directed brokerage, front-line agents, operations, compliance, and internal knowledge bases rely on facts that **we do not own**:
- TFSA / CELI annual contribution limits & cumulative room
- RRSP / REER, FHSA / CELIAPP, RESP / REEE, RDSP / REEI limits and rules
- Federal (CRA) and provincial (Revenu Québec) withholding tax brackets on registered withdrawals
- RRIF / FERR minimum withdrawal schedules & provincial lock-in rules (LIRA/LIF)
- CIRO / OCRI and AMF regulatory notices

Today, those pages change silently. Deep links rot, internal internal wiki reference pages go stale, and **French and English government pages frequently update out of sync** (e.g., CRA updates EN before FR, or vice versa).

**CanGovWatch** is an autonomous daily Python agent that:
1. **Queries** a curated bilingual watchlist (FR + EN) of Canadian government & regulator pages on a set daily schedule.
2. **Cleans** noisy government HTML chrome (headers, nav menus, banners, feedback forms) into crisp, structured Markdown while preserving tables, numbers, dates, and official `Date modified` metadata.
3. **Stores** everything in its **Personal Brain** (versioned Markdown files + SQLite database with full-text search + chronological `CHANGELOG.md`).
4. **Detects & Analyzes** real content changes — ignoring HTML noise, flagging **numeric/rate/limit changes** as `CRITICAL`, checking **FR/EN parity**, and optionally generating plain-language business summaries via Claude.
5. **Distributes & Logs** targeted notifications to the right stakeholders (KB Steward, Fiscal SME, Compliance, Operations) via HTML/Markdown digests, Microsoft Teams webhook, or Email — keeping a complete audit trail of who was notified, when, and which internal KB pages (`R-RF-01`, `R-RF-02`, etc.) need review.

---

## 2. End-to-End BPMN Architecture (5 Swimlanes)

See visual diagrams in:
- `docs/bpmn_viewer.html` — open directly in your browser for an interactive BPMN 2.0 swimlane diagram
- `docs/bpmn_process.drawio` — editable native BPMN 2.0 XML for draw.io / diagrams.net
- `docs/bpmn_process.mermaid` — Mermaid source for Markdown

### Swimlanes
1. **Trigger & Orchestrator** — Daily timer event (e.g., 07:00 ET via Windows Task Scheduler) or manual CLI trigger loads the bilingual watchlist and iterates topics.
2. **Acquisition & Cleaning** — Fetches FR and EN URLs politely (ETag / If-Modified-Since, retry/backoff), strips government chrome (`header`, `nav`, `footer`, Canada.ca feedback widgets), normalizes tables/numbers to Markdown, extracts official modified date and numeric facts.
3. **Personal Brain (Memory & State)** — Computes SHA-256 content hash, compares against last stored snapshot in SQLite + `brain/pages/<topic>/`, archives timestamped snapshots on change, updates FTS5 search index, appends to `CHANGELOG.md` and `changes.jsonl`.
4. **Intelligence & Bilingual Parity** — Filters noise, extracts numeric/rate/date deltas (`$7,000 -> $7,500`), checks **FR vs EN parity** (flags `FR_EN_DESYNC` if only one language updated), assigns severity (`CRITICAL` / `MODERATE` / `MINOR`), and produces a bilingual impact brief (deterministic fallback + optional Claude API).
5. **Distribution & Governance** — Looks up topic subscribers and linked internal KB pages (`R-RF-01`, `R-RF-02`, etc.) in `config/distribution.yaml`, generates daily HTML/MD digest, dispatches alerts (Teams webhook / Email / Console), logs every delivery to `notifications` table, and refreshes the interactive HTML dashboard.

---

## 3. Key Design Decisions & Future Extensions

### Built-in right now (v1)
- **Zero-cost baseline**: Deterministic HTML cleaning, hash/diff, numeric/rate extraction, FR/EN parity detection, SQLite FTS5 brain search, HTML digest & dashboard work **without any LLM API key**.
- **Optional LLM upgrade**: Drop `ANTHROPIC_API_KEY` into `.env` and the analyzer automatically adds executive FR/EN impact summaries and cross-language numeric verification.
- **KB Reference Mapping**: Every watched topic maps directly to internal knowledge base reference IDs (`R-RF-01`, `R-RF-02`, `R-ACC-03`, etc.) so alerts immediately tell the steward *which internal page to update*.
- **Auditability**: Every run, HTTP status, hash, diff, and notification recipient is stored in SQLite (`brain/regwatch.db`) + flat Markdown (`brain/CHANGELOG.md`).

### Natural Next Steps (v2 ideas to think about together)
1. **PDF & Circular Watching**: Extend the fetcher to hash & extract text from CRA/CIRO/AMF PDF bulletins and RSS feeds (not just HTML pages).
2. **any Markdown wiki or internal knowledge base Auto-Flagging**: Automatically add a `needs_review: true` flag or open a Teams/Jira task whenever a linked Reference page (`R-RF-01`) has a `CRITICAL` upstream change.
3. **Structured Fact Ledger**: Maintain a `facts.json` table (e.g., `tfsa_annual_limit_2026: 7000`, `rrsp_withholding_qc_tier1: 19%`) that other internal tools (internal AI assistants, calculators, demos) can validate against.
4. **Cross-Language Reconciliation Follow-up**: When `FR_EN_DESYNC` is detected (e.g., EN changed today, FR didn't), keep the topic on a watch-state until FR catches up, then notify "FR now synced with EN".
5. **Q&A Mode over the Brain**: Hook `python main.py ask "Quel est le plafond CELI?"` to Claude + FTS5 retrieval over the agent's cleaned personal brain with exact citations to official FR/EN government URLs and `last_verified` timestamps.
