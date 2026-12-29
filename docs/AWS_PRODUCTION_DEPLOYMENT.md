# AWS Production Deployment Blueprint

This guide provides a complete, generalized production architecture for deploying **CanGovWatch** on **AWS** (`ca-central-1` — Canada Central / Montreal) so any engineering or platform team can adopt, deploy, and operate it safely in a regulated enterprise environment.

---

## 1. Region, Residency & Security Baseline

| Control | Production Standard |
| --- | --- |
| **Primary AWS Region** | `ca-central-1` (Montreal) — ensures all snapshots, audit logs, and metadata remain in Canada |
| **Encryption at Rest** | Customer-Managed Key (**AWS KMS**) on S3 buckets, DynamoDB tables, SQS DLQs, SNS topics, and CloudWatch Log Groups |
| **Encryption in Transit** | TLS 1.2+ enforced on all S3 bucket policies, outbound HTTP fetches, and webhook dispatches |
| **Authentication & Secrets** | **IAM least-privilege roles** per Lambda/ECS task; webhook URLs (Teams/Slack/Jira) stored in **AWS Secrets Manager** (never environment variables) |
| **AI Privacy (Amazon Bedrock)** | Invoked via IAM role with VPC PrivateLink endpoint; zero prompt/response retention and zero model training on customer data |
| **Network Egress (Optional)** | Run Fetch Lambdas/Fargate inside private subnets with a **NAT Gateway + Egress Allowlist** restricted to approved government domains (`*.canada.ca`, `*.gc.ca`, provincial/regulator domains) |

---

## 2. Step Functions Orchestration Workflow

Model the daily watch cycle as an **AWS Step Functions Standard Workflow** triggered by **Amazon EventBridge Scheduler** (`cron(0 7 * * ? *)` with timezone `America/Toronto`):

```mermaid
stateDiagram-v2
    [*] --> LoadWatchlist: EventBridge Daily 07:00 ET
    LoadWatchlist --> TopicFanOut: List active topics (max concurrency = 4)
    state TopicFanOut {
        [*] --> FetchAndCleanPair
        FetchAndCleanPair --> CheckHttpStatus
        CheckHttpStatus --> RecordFetchError: 4xx / 5xx / Timeout
        CheckHttpStatus --> UpdateVerifiedTimestamp: 304 Not Modified
        CheckHttpStatus --> CompareContentHash: 200 OK
        CompareContentHash --> UpdateVerifiedTimestamp: Hash Unchanged
        CompareContentHash --> StoreS3AndDiff: Hash Changed
        StoreS3AndDiff --> EvaluateParityAndSeverity
        EvaluateParityAndSeverity --> InvokeBedrockBrief: New or Updated
        InvokeBedrockBrief --> PersistChangeEvent
        PersistChangeEvent --> PublishToSNS
        RecordFetchError --> [*]
        UpdateVerifiedTimestamp --> [*]
        PublishToSNS --> [*]
    }
    TopicFanOut --> BuildDailyDigest: All topics processed
    BuildDailyDigest --> TriggerKBResync: If >= 1 page updated
    TriggerKBResync --> FinalizeRunMetrics
    FinalizeRunMetrics --> [*]
```

### Handling WAF / Bot-Protected Regulator Sites
- **Standard HTML pages (`canada.ca`, open government portals):** Handled by lightweight Python **AWS Lambda** (512 MB RAM, 60s timeout) using `requests` + `BeautifulSoup4` + `lxml`, honoring `ETag` / `If-Modified-Since` and polite per-domain rate limits.
- **Strict WAF / JS-rendered regulator sites:** Routed by a `fetch_mode: browser | rss` attribute on the topic record to either an **RSS/Atom Lambda** or an on-demand **Amazon ECS Fargate** container running headless Playwright.

---

## 3. Production Data Layer (S3 + DynamoDB)

### Amazon S3 Bucket Layout (`s3://<org>-cangovwatch-brain-prod/`)

```text
s3://<org>-cangovwatch-brain-prod/
├── config/
│   ├── watchlist.yaml                        # GitOps-synced watchlist (optional alternative to DynamoDB)
│   └── distribution.yaml                     # Subscriber routing rules
├── pages/
│   └── current/
│       └── <topic_id>/
│           ├── fr.md                         # Canonical cleaned FR Markdown (with YAML frontmatter)
│           └── en.md                         # Canonical cleaned EN Markdown (with YAML frontmatter)
├── snapshots/
│   └── <topic_id>/
│       └── <YYYY>/<MM>/<timestamp>_fr.md     # Immutable historical archive (Object Lock optional)
├── digests/
│   └── <YYYY>/<MM>/digest_<YYYY-MM-DD>.html  # Daily HTML & Markdown digests
└── changelog/
    ├── CHANGELOG.md                          # Rebuilt master changelog
    └── changes.jsonl                         # Partitioned audit log (queryable via Amazon Athena)
```

**Lifecycle policy:** Keep `/pages/current/` in S3 Standard; transition `/snapshots/` older than 90 days to S3 Glacier Instant Retrieval for multi-year regulatory compliance retention.

### Amazon DynamoDB Tables

| Table | Partition Key (PK) | Sort Key (SK) | Key Attributes |
| --- | --- | --- | --- |
| `CanGovWatch-Runs` | `run_id` (String ULID) | — | `started_at`, `finished_at`, `topics_checked`, `changes_detected`, `desync_count`, `errors_count`, `status` |
| `CanGovWatch-PageState` | `topic_id` | `lang` (`fr` \| `en`) | `url`, `etag`, `last_modified_header`, `official_date_modified`, `content_hash`, `word_count`, `consecutive_errors`, `last_checked_at`, `last_changed_at`, `last_status` |
| `CanGovWatch-ChangeEvents` | `topic_id` | `detected_at` (ISO-8601) | `change_id`, `run_id`, `severity`, `parity_status`, `numeric_deltas`, `summary_en`, `summary_fr`, `kb_references`, `s3_diff_uri`, `analyzer_mode` |
| `CanGovWatch-NotificationAudit` | `run_id` | `notif_id` | `change_id`, `subscriber_id`, `channel`, `status`, `sent_at`, `detail` |

*(Add a GSI on `CanGovWatch-ChangeEvents` with PK `severity` + SK `detected_at` for instant dashboard filtering.)*

---

## 4. Notification & Stakeholder Fan-Out

Use **Amazon SNS** with **message filter policies** so each downstream channel only receives matching alerts:

- **Message Attributes published by Step Functions:** `severity` (`CRITICAL` | `MODERATE` | `MINOR`), `category` (`tax-limits` | `withholding-tax` | `retirement-rules` | `regulatory`), `parity_status` (`SYNCED` | `FR_EN_DESYNC` | `BASELINE`).
- **Subscribers:**
  1. **Amazon SES Dispatcher Lambda:** Sends formatted bilingual HTML emails to Tax SMEs, Compliance, and Operations mailing lists.
  2. **Chat Webhook Lambda (Microsoft Teams / Slack):** Reads webhook URL from Secrets Manager and posts an Adaptive Card with old → new numeric deltas, FR/EN parity badge, linked KB IDs, and direct official links.
  3. **Ticketing Integration Lambda (Optional — Jira / ServiceNow / Azure DevOps):** Automatically opens a review ticket on `CRITICAL` changes assigned to the page's Content Owner.
  4. **SQS Dead-Letter Queue (DLQ):** Captures any failed webhook/email deliveries and triggers a CloudWatch Alarm so no regulatory alert is ever silently dropped.

---

## 5. Infrastructure-as-Code (IaC) Repository Layout

Recommended structure when packaging CanGovWatch for CI/CD deployment with **AWS CDK (Python/TypeScript)** or **Terraform**:

```text
infra/
├── cdk/ (or terraform/)
│   ├── storage_stack.py        # KMS key, S3 bucket (versioning + lifecycle), 4 DynamoDB tables
│   ├── compute_stack.py        # Lambda layers, Fetch/Clean/Diff/Analyze/Notify Lambdas, Step Functions
│   ├── ai_stack.py             # Bedrock IAM policy + optional Bedrock Knowledge Base over S3 /pages/current/
│   ├── notify_stack.py         # SNS topic, filter policies, SES identity, SQS DLQs, Secrets Manager refs
│   └── observability_stack.py  # CloudWatch Dashboard, Alarms (broken links, Lambda errors, DLQ depth)
├── docker/
│   └── fargate-playwright/     # Optional container image for WAF/JS-heavy regulator sites
└── .github/workflows/
    └── deploy.yml              # Lint -> Unit tests (pytest) -> IaC diff -> Deploy staging/prod
```

---

## 6. Observability, SLAs & Cost Estimate

### CloudWatch Alarms (Minimum Production Set)
1. **Run Failure Alarm:** Step Functions execution `Failed` or `TimedOut` ≥ 1.
2. **Broken Government Link Alarm:** Custom metric `ConsecutiveFetchErrors >= 3` for any `(topic_id, lang)`.
3. **Bilingual Desync SLA Alarm:** Topic stays in `FR_EN_DESYNC` state for > 72 hours (notifies Knowledge Steward).
4. **Notification DLQ Depth Alarm:** `ApproximateNumberOfMessagesVisible > 0` on alert SQS DLQ.

### Estimated Monthly AWS Cost (20–50 Watched Bilingual Pages, Daily Cadence)

| Service | Usage Pattern | Est. Monthly Cost (USD) |
| --- | --- | --- |
| EventBridge Scheduler + Step Functions | ~30 runs/month, ~1,500 state transitions | < $0.50 |
| AWS Lambda (Fetch, Clean, Diff, Notify) | ~3,000 invocations/month @ 512 MB | < $0.20 (often Free Tier) |
| Amazon S3 + DynamoDB (On-Demand) | < 1 GB storage, low read/write volume | < $1.00 |
| Amazon Bedrock (Claude Sonnet) | Invoked **only on actual content changes** (~5–20 diffs/month) | $0.50 – $3.00 |
| Amazon SNS + Amazon SES | Low-volume internal alerts & daily digests | < $0.50 |
| CloudWatch Logs + Secrets Manager + KMS | 1 KMS key + 1–2 secrets + log retention (90d) | ~$3.00 – $5.00 |
| **Total Serverless Core** | **Without always-on OpenSearch / NAT Gateway** | **~$5 – $10 / month** |

*(Adding a NAT Gateway adds ~$35/month; adding an OpenSearch Serverless collection for Bedrock Knowledge Bases adds ~$175–$350/month, or use S3 Vectors / DynamoDB + Lambda keyword search to keep total cost under $15/month.)*
