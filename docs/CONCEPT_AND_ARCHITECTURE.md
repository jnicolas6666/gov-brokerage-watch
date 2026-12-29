# Concept & Production Architecture (AWS)

## 1. Problem Statement & General Use Case

Organizations in regulated industries — such as **Canadian self-directed brokerages, wealth managers, fintechs, and financial institutions** — maintain internal procedures, client FAQs, and AI assistants that depend on external facts they **do not own**:

- Registered account contribution limits (TFSA / CELI, RRSP / REER, FHSA / CELIAPP, RESP / REEE, RDSP / REEI)
- Federal and provincial withholding tax schedules and withdrawal rules
- Retirement minimum withdrawal schedules (RRIF / FERR) and lock-in regulations (LIRA / LIF)
- Regulatory notices, rule updates, and bulletins (federal and provincial agencies)

When official government pages change silently:
1. Internal knowledge bases and front-line scripts drift out of date.
2. Downstream AI copilots serve stale figures with high confidence.
3. Deep links rot without warning.
4. **Bilingual divergence occurs** — Canadian agencies frequently update the English page hours or days before the French twin (or vice versa).

**CanGovWatch** solves this with a repeatable, event-driven regulatory watch pattern that runs unattended in **AWS production** (and includes a lightweight local Python reference implementation for rapid prototyping).

---

## 2. Core Design Principles

1. **Zero-Noise Change Detection:** Strip government HTML chrome (headers, navigation, feedback widgets, footers) into canonical Markdown and compare SHA-256 hashes before invoking any LLM or sending any alert.
2. **Bilingual FR/EN Parity as a First-Class Check:** Every watched topic tracks both official language URLs as a linked pair and automatically flags `FR_EN_DESYNC` when only one language changes.
3. **Deterministic Fact Guardrails + Semantic AI:** Regex/table extractors deterministically flag any added or removed dollar amount, percentage, age, or tax year as `CRITICAL`; **Amazon Bedrock** adds plain-language bilingual business impact briefs only when a real change occurs.
4. **Immutable Auditability:** Every run, snapshot, diff, and notification delivery is persisted in versioned **Amazon S3** and **Amazon DynamoDB** for compliance audit trails.
5. **Canadian Data Residency & Tenant Isolation:** All compute, storage, secrets, and LLM inference stay inside AWS (`ca-central-1` Montreal) under least-privilege IAM roles with zero model-training data retention.

---

## 3. AWS Production Reference Architecture

```mermaid
flowchart TB
    subgraph SCHED["1. Trigger & Orchestration (ca-central-1)"]
        EB["Amazon EventBridge Scheduler\nDaily 07:00 America/Toronto"]
        SFN["AWS Step Functions\nWatch Orchestrator (Map fan-out)"]
        EB --> SFN
    end

    subgraph ACQ["2. Acquisition & Cleaning"]
        L_FETCH["AWS Lambda\nFetch & Clean (FR + EN)\nETag · Retry · HTML->MD"]
        ECS["ECS Fargate (Optional)\nPlaywright / RSS Adapter\nfor WAF-protected sites"]
        GOV[("Official Gov Websites\nCanada.ca · Provincial · Regulators")]
        SFN --> L_FETCH
        SFN -. "WAF / JS sites" .-> ECS
        L_FETCH --> GOV
        ECS --> GOV
    end

    subgraph BRAIN["3. Personal Brain & Audit Store"]
        S3[("Amazon S3 (Versioned + KMS)\n/pages/current/ & /snapshots/")]
        DDB[("Amazon DynamoDB\nPageState · ChangeEvents ·\nNotificationAudit · Watchlist")]
        KB["Amazon Bedrock Knowledge Base\n(Bilingual Semantic + FTS Search)"]
        L_FETCH --> S3
        L_FETCH --> DDB
        ECS --> S3
        S3 --> KB
    end

    subgraph INTEL["4. Diff, Bilingual Parity & AI Analysis"]
        L_DIFF["AWS Lambda\nDiff · Numeric Deltas ·\nFR/EN Parity · Severity"]
        BR["Amazon Bedrock (Claude)\nBilingual Business Brief\n(Zero Data Retention)"]
        SFN --> L_DIFF
        L_DIFF --> DDB
        L_DIFF -- "On hash change only" --> BR
        BR --> DDB
    end

    subgraph DIST["5. Stakeholder Distribution & Observability"]
        SNS["Amazon SNS\nTopic Fan-Out by Category/Severity"]
        SES["Amazon SES\nBilingual HTML Email Digests"]
        L_HOOK["AWS Lambda\nTeams / Slack / Jira Dispatcher"]
        DASH["Internal Web Dashboard\nS3 + CloudFront + Cognito/SSO"]
        CW["CloudWatch Logs, Metrics &\nBroken-Link Alarms + SQS DLQ"]
        L_DIFF --> SNS
        SNS --> SES
        SNS --> L_HOOK
        DDB --> DASH
        S3 --> DASH
        SFN --> CW
    end
```

---

## 4. Local Prototype vs. AWS Production Mapping

Every module in this repository maps directly to its managed AWS production counterpart, allowing teams to validate the domain logic locally and promote cleanly to AWS:

| Capability | AWS Production Service (`ca-central-1`) | Local Reference Prototype |
| --- | --- | --- |
| **Daily Schedule** | Amazon EventBridge Scheduler | Windows Task Scheduler (`scripts/setup_daily_schedule.ps1`) |
| **Orchestration** | AWS Step Functions (`Map` parallel fan-out) | `src/runner.py` |
| **Watchlist & Routing Config** | DynamoDB (`WatchlistConfig`, `Subscribers`) or S3 + AppConfig | `config/watchlist.yaml`, `config/distribution.yaml` |
| **HTTP Fetch & HTML Cleaning** | AWS Lambda (+ ECS Fargate/Playwright for WAF sites) | `src/fetcher.py`, `src/cleaner.py` |
| **Clean Markdown & Snapshots** | Amazon S3 (versioned, SSE-KMS, Glacier lifecycle) | `brain/pages/`, `brain/snapshots/` |
| **State, Diff & Audit Tables** | Amazon DynamoDB (`PageState`, `ChangeEvents`, `NotificationAudit`) | `brain/regwatch.db` (SQLite) |
| **Bilingual Brain Search** | Amazon Bedrock Knowledge Bases (or OpenSearch Serverless) | SQLite FTS5 (`pages_fts`) |
| **Semantic Impact Analysis** | Amazon Bedrock (Claude via Converse API, IAM auth) | `src/analyzer.py` (deterministic + optional Claude API) |
| **Alert Routing & Digests** | Amazon SNS + Amazon SES + Lambda Webhook (Teams/Slack/Jira) | `src/notifier.py`, `output/digests/` |
| **Monitoring & Error Handling** | CloudWatch Alarms + SQS Dead-Letter Queues | Console logs + SQLite `consecutive_errors` |
| **Status & Change Dashboard** | S3 + CloudFront + Cognito/Entra SSO (or QuickSight) | `output/dashboard.html` |

---

## 5. Production Extension Patterns

1. **Automated Ticketing & KB Sync:** Subscribe a Lambda to the `CRITICAL` SNS topic to automatically create Jira / ServiceNow / Azure DevOps tasks pre-populated with the exact `kb_references` (`R-RF-01`, `R-RF-02`) and FR/EN diff.
2. **PDF & Bulletin Monitoring:** Add an S3 + Amazon Textract / `pypdf` branch in Step Functions for regulatory PDFs, circulars, and RSS feeds.
3. **Structured Fact Ledger:** Maintain a validated DynamoDB `FactLedger` table (e.g., `tfsa_annual_limit_2027: 7500`) exposed via an internal read-only API Gateway endpoint so downstream calculators and chatbots validate against a single source of truth.
4. **Downstream Enterprise Q&A:** Sync the S3 `/pages/current/` prefix directly into an **Amazon Bedrock Knowledge Base** paired with the [Personal Brain Q&A System Prompt](SYSTEM_PROMPT.md).
