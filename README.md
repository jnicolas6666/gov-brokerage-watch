# CanGovWatch — Bilingual Canadian Government Regulatory Watch Agent

**CanGovWatch** is a generalized, production-ready **AWS serverless reference architecture** (with a runnable local Python prototype) that continuously monitors official Canadian government and financial regulator websites in **both French and English**.

Built for regulated financial teams — brokerages, wealth managers, fintechs, and knowledge stewards — it converts noisy government HTML pages into clean structured Markdown, maintains an auditable **Personal Brain**, detects numeric/rate/limit changes (e.g. *TFSA/CELI contribution limits, RRSP/REER withholding brackets*), flags **FR/EN desynchronization**, and distributes targeted alerts to stakeholders.

---

## Documentation Map

### Architecture & AWS Production Design
- **[Concept & Production Architecture (AWS)](docs/CONCEPT_AND_ARCHITECTURE.md)** — Problem statement, design principles, full AWS architecture diagram (`ca-central-1`), and PoC-to-AWS service mapping.
- **[AWS Production Deployment Blueprint](docs/AWS_PRODUCTION_DEPLOYMENT.md)** — Step Functions workflow, S3 & DynamoDB schemas, SNS/SES alert fan-out, IAM/KMS security baseline, IaC structure, CloudWatch alarms, and monthly cost estimate (~$5–$10/mo serverless core).
- **[BPMN 2.0 Process Map](docs/BPMN_PROCESS.md)** — 5-swimlane BPMN process diagram tracing every step to both AWS services and local Python modules.
- **[Agent System Prompt](docs/SYSTEM_PROMPT.md)** — Canonical zero-hallucination bilingual prompts for **Amazon Bedrock (Converse API)** change analysis and **Bedrock Knowledge Base** Q&A.

### Configuration, Operations & Data
- **[Configuration & Bilingual Watchlist](docs/CONFIGURATION.md)** — Watchlist schema, severity thresholds, stakeholder routing, and AWS Secrets Manager / local `.env` setup.
- **[Operations, Scheduling & Verification](docs/OPERATIONS.md)** — EventBridge Scheduler, incident runbooks, CI/CD checklist, local CLI commands, and automated tests.
- **[Personal Brain & Data Model](docs/PERSONAL_BRAIN.md)** — YAML frontmatter standard, S3/DynamoDB production schema, and local SQLite FTS5 layout.
- **[Master Regulatory Change Log](brain/CHANGELOG.md)** — Live chronological record of captured and updated bilingual government pages.

---

## AWS Production Stack at a Glance (`ca-central-1`)

| Layer | AWS Managed Services |
| --- | --- |
| **Scheduling & Orchestration** | Amazon EventBridge Scheduler + AWS Step Functions (`Map` fan-out) |
| **Acquisition & Cleaning** | AWS Lambda (`requests`/`bs4`) + optional ECS Fargate (Playwright for WAF sites) |
| **Personal Brain & Audit** | Amazon S3 (versioned + KMS) + Amazon DynamoDB + Amazon Bedrock Knowledge Base |
| **AI Semantic Analysis** | Amazon Bedrock (Claude via Converse API, IAM auth, zero training retention) |
| **Distribution & Observability** | Amazon SNS + Amazon SES + Webhook Lambda (Teams/Slack/Jira) + SQS DLQ + CloudWatch |

---

## Try the Local Reference Prototype in 60 Seconds

```powershell
cd gov-brokerage-watch

# 1. Run end-to-end verification tests (isolated temp workspace)
python tests/test_pipeline.py

# 2. Run a live bilingual watch cycle across 8 CRA topics (16 FR+EN pages)
python main.py run --dry-run

# 3. Inspect watchlist health & search the cleaned Personal Brain
python main.py status
python main.py query "plafond celi"
```
