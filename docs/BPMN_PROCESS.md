# BPMN 2.0 Process Map

This page maps the end-to-end daily regulatory watch workflow across **5 BPMN swimlanes**, linking every step directly to both its **AWS Production Service** (`ca-central-1`) and its **Local Python Prototype Module** (`src/`).

> **Tip:** You can also open the interactive standalone viewer locally at `docs/bpmn_viewer.html` or edit the native BPMN 2.0 XML diagram in `docs/bpmn_process.drawio` (diagrams.net).

## End-to-End Swimlane Diagram (AWS Production Flow)

```mermaid
flowchart LR
    subgraph L1["1. TRIGGER & ORCHESTRATOR (EventBridge + Step Functions)"]
        direction TB
        T1(("Timer Start\nEventBridge Scheduler\nDaily 07:00 America/Toronto"))
        T2["Load Bilingual Watchlist\n& Distribution Rules\n(DynamoDB / S3 Config)"]
        T3["Start Run Audit Record\n(DynamoDB Runs table)"]
        T4["Finalize Run Metrics &\nPublish CloudWatch / Dashboard"]
        T5(("End Event\nRun Logged"))
        T1 --> T2 --> T3
        T4 --> T5
    end

    subgraph L2["2. ACQUISITION & CLEANING (Lambda / ECS Fargate)"]
        direction TB
        A1["Fetch FR & EN Gov Pages\n(Lambda HTTP + ETag / Retry;\nFargate Playwright for WAF)"]
        G1{"HTTP\nStatus?"}
        A2["Log Fetch Error in DynamoDB\n& CloudWatch Alarm if\n>= 3 Consecutive Fails"]
        A3["Clean Gov HTML Chrome\n(Strip nav, header, footer,\nportal feedback widgets)"]
        A4["Convert to Clean Markdown\n+ Extract Official Date\n+ Extract Numbers/Tables"]
        A1 --> G1
        G1 -- "304 Not Modified" --> B1
        G1 -- "4xx / 5xx / Timeout" --> A2
        G1 -- "200 OK" --> A3 --> A4
    end

    subgraph L3["3. PERSONAL BRAIN & AUDIT (S3 + DynamoDB + Bedrock KB)"]
        direction TB
        B1["No Content Change\nUpdate last_checked_at"]
        B2["Compute SHA-256 Hash\nCompare vs DynamoDB PageState"]
        G2{"Hash\nChanged?"}
        B3["Write Clean Markdown to S3\n/pages/current/topic/fr|en.md"]
        B4["Archive Immutable Snapshot\nS3 /snapshots/ + Sync Bedrock KB"]
        B5["Write ChangeEvent Record\nDynamoDB + S3 CHANGELOG"]
        B2 --> G2
        G2 -- "No (Identical)" --> B1
        G2 -- "Yes (New or Updated)" --> B3 --> B4 --> B5
    end

    subgraph L4["4. INTELLIGENCE & BILINGUAL PARITY (Lambda + Bedrock)"]
        direction TB
        I1["Compute Unified Diff &\nNumeric/Rate/Year Delta\n(e.g. $7,000 -> $7,500)"]
        I2{"FR & EN\nBoth Updated?"}
        I3["Flag FR_EN_DESYNC\n(One language lagging)"]
        I4["Classify Severity\nCRITICAL | MODERATE | MINOR"]
        I5{"Amazon Bedrock\nEnabled?"}
        I6["Deterministic Business Brief\n(Numeric deltas + diff excerpts)"]
        I7["Amazon Bedrock (Claude)\nFR/EN Impact Brief +\nCross-Lang Parity Check"]
        I1 --> I2
        I2 -- "Only 1 Lang" --> I3 --> I4
        I2 -- "Both / Baseline" --> I4
        I4 --> I5
        I5 -- "Fallback" --> I6
        I5 -- "Prod Default" --> I7
    end

    subgraph L5["5. DISTRIBUTION & GOVERNANCE (SNS + SES + Webhooks)"]
        direction TB
        D1["Resolve Stakeholders &\nLinked KB Reference IDs\n(SNS Filter Policies)"]
        D2["Generate Daily Digest\nS3 /digests/ (HTML + MD)"]
        D3{"Meets Alert\nThreshold?"}
        D4["Dispatch Alerts\nSES Email · Teams/Slack Lambda\n· Optional Jira/ServiceNow"]
        D5["Log Delivery Audit in DynamoDB\n(+ SQS DLQ on Delivery Failure)"]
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

## Swimlane-to-Implementation Traceability

| Swimlane | AWS Production Service (`ca-central-1`) | Local Reference Prototype | Key Outputs |
| --- | --- | --- | --- |
| **1. Trigger & Orchestrator** | EventBridge Scheduler + AWS Step Functions | `main.py`, `src/runner.py`, `scripts/setup_daily_schedule.ps1` | Run audit record, CloudWatch metrics, status dashboard |
| **2. Acquisition & Cleaning** | AWS Lambda (`requests`/`bs4`) + ECS Fargate (Playwright) | `src/fetcher.py`, `src/cleaner.py` | Clean Markdown, official `Date modified`, extracted dollar/rate/year tokens |
| **3. Personal Brain** | Amazon S3 (versioned + KMS) + DynamoDB + Bedrock KB | `src/brain.py` (SQLite + FTS5 + flat Markdown) | Current FR/EN pages, immutable snapshots, changelog, searchable index |
| **4. Intelligence & Parity** | AWS Lambda (Diff/Severity) + Amazon Bedrock (Claude) | `src/differ.py`, `src/analyzer.py` | `CRITICAL` / `MODERATE` / `MINOR` event + `FR_EN_DESYNC` flag + bilingual brief |
| **5. Distribution & Governance** | Amazon SNS + Amazon SES + Webhook Lambda + SQS DLQ | `src/notifier.py`, `src/dashboard.py` | Daily HTML/MD digests, Teams/Slack/Email alerts, delivery audit trail |
