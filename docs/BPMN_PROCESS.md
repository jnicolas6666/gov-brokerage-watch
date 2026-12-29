# BPMN 2.0 Process Map

This page documents the end-to-end daily regulatory watch workflow across **5 BPMN swimlanes**, mapping every process step directly to its Python module in `src/`.

> **Tip:** You can also open the interactive standalone viewer locally at `docs/bpmn_viewer.html` or edit the native BPMN 2.0 XML diagram in `docs/bpmn_process.drawio` (diagrams.net).

## End-to-End Swimlane Diagram

```mermaid
flowchart LR
    subgraph L1["1. TRIGGER & ORCHESTRATOR"]
        direction TB
        T1(("Timer Start\nDaily 07:00 ET\n(or Manual CLI)"))
        T2["Load Bilingual Watchlist\n& Distribution Rules\n(watchlist.yaml)"]
        T3["Start Run Record\n(run_id, timestamp)"]
        T4["Finalize Run Summary\n& Refresh Dashboard"]
        T5(("End Event\nRun Logged"))
        T1 --> T2 --> T3
        T4 --> T5
    end

    subgraph L2["2. ACQUISITION & CLEANING (FR + EN)"]
        direction TB
        A1["Fetch FR & EN Pages\n(ETag / Retry / Timeout)"]
        G1{"HTTP\nStatus?"}
        A2["Log Fetch Error\n& Alert Steward if\n>= 3 Consecutive Fails"]
        A3["Clean Gov HTML Chrome\n(Strip nav, header, footer,\nCanada.ca widgets)"]
        A4["Convert to Clean Markdown\n+ Extract Official Date\n+ Extract Numbers/Tables"]
        A1 --> G1
        G1 -- "304 Not Modified" --> B1
        G1 -- "4xx / 5xx / Timeout" --> A2
        G1 -- "200 OK" --> A3 --> A4
    end

    subgraph L3["3. PERSONAL BRAIN (MEMORY & AUDIT)"]
        direction TB
        B1["No Content Change\nUpdate last_checked_at"]
        B2["Compute SHA-256 Hash\nCompare vs Latest Snapshot"]
        G2{"Hash\nChanged?"}
        B3["Save Clean Markdown\nbrain/pages/topic/fr|en.md"]
        B4["Archive Timestamped Snapshot\n+ Update SQLite & FTS5 Index"]
        B5["Append to CHANGELOG.md\n& changes.jsonl"]
        B2 --> G2
        G2 -- "No (Identical)" --> B1
        G2 -- "Yes (New or Updated)" --> B3 --> B4 --> B5
    end

    subgraph L4["4. INTELLIGENCE & BILINGUAL PARITY"]
        direction TB
        I1["Compute Unified Diff\n& Numeric/Rate Delta\n(e.g. $7,000 -> $7,500)"]
        I2{"FR & EN\nBoth Updated?"}
        I3["Flag FR_EN_DESYNC\n(One language ahead)"]
        I4["Classify Severity\nCRITICAL | MODERATE | MINOR"]
        I5{"LLM API Key\nConfigured?"}
        I6["Deterministic Business Brief\n(Numeric deltas + diff excerpts)"]
        I7["Claude Semantic Summary\n(FR/EN impact + parity check)"]
        I1 --> I2
        I2 -- "Only 1 Lang" --> I3 --> I4
        I2 -- "Both / Baseline" --> I4
        I4 --> I5
        I5 -- "No (Offline)" --> I6
        I5 -- "Yes" --> I7
    end

    subgraph L5["5. DISTRIBUTION & GOVERNANCE"]
        direction TB
        D1["Resolve Stakeholders &\nLinked KB Pages\n(e.g. R-RF-01, R-RF-02)"]
        D2["Generate Daily Digest\n(HTML + Markdown)"]
        D3{"Severity >=\nSubscriber\nThreshold?"}
        D4["Dispatch Alerts\n(Teams Webhook / Email / Console)"]
        D5["Record Delivery Audit\nin SQLite notifications"]
        D1 --> D2 --> D3
        D3 -- "Yes" --> D4 --> D5
        D3 -- "No (Digest only)" --> D5
    end

    T3 --> A1
    A4 --> B2
    B1 --> T4
    A2 --> T4
    B5 --> I1
    I6 --> D1
    I7 --> D1
    D5 --> T4
```

## Swimlane-to-Code Traceability

| Swimlane | Responsibility | Python Module(s) | Key Outputs |
| --- | --- | --- | --- |
| **1. Trigger & Orchestrator** | Daily 07:00 ET schedule or CLI execution, run lifecycle | `main.py`, `src/runner.py`, `scripts/setup_daily_schedule.ps1` | SQLite `runs` row, `output/dashboard.html` |
| **2. Acquisition & Cleaning** | Polite FR + EN HTTP GET with ETag/retry; strip Canada.ca chrome | `src/fetcher.py`, `src/cleaner.py` | Clean Markdown, official `Date modified`, extracted dollar/rate/year tokens |
| **3. Personal Brain** | SHA-256 deduplication, versioned history, FTS5 search index | `src/brain.py` | `brain/pages/<id>/fr\|en.md`, `brain/snapshots/`, `brain/regwatch.db`, `brain/CHANGELOG.md` |
| **4. Intelligence & Parity** | Unified diff, numeric/rate delta, FR/EN parity guard, severity & brief | `src/differ.py`, `src/analyzer.py` | `CRITICAL` / `MODERATE` / `MINOR` event + `FR_EN_DESYNC` flag |
| **5. Distribution & Governance** | Stakeholder matching, daily digest generation, Teams/Email dispatch | `src/notifier.py`, `src/dashboard.py` | `output/digests/digest_*.html`, Teams card, SMTP email, `notifications` audit |
