# Configuration & Bilingual Watchlist

CanGovWatch is completely configuration-driven so any organization can adapt the watched government pages, internal KB mappings, severity thresholds, and stakeholder channels without modifying core code.

---

## 1. Bilingual Watchlist Schema

In the local prototype, topics live in `config/watchlist.yaml`. In **AWS Production**, store this configuration either in a **DynamoDB `WatchlistConfig` table** or **GitOps-managed S3 (`s3://<bucket>/config/watchlist.yaml`)** validated by CI before deployment.

### Starter Canadian Brokerage Watchlist (8 Topics · 16 Bilingual Pages)

| Topic ID | Organism | Category | Linked KB Refs | What It Tracks |
| --- | --- | --- | --- | --- |
| `tfsa-limits` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-03` | TFSA / CELI contributions & room guidance |
| `registered-plan-limits` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-01`, `R-ACC-03` | Official annual limits table (TFSA/CELI, RRSP/REER, MP/CD, DB/PD, DPSP/RPDB, ALDA/RVDAA, YMPE/MGAP) |
| `fhsa-limits` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-04` | FHSA / CELIAPP annual & lifetime contribution rules |
| `rrsp-contributions` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-01` | RRSP / REER contribution & deduction rules |
| `rrsp-withholding-tax` | CRA / ARC | `withholding-tax` | `R-RF-01`, `P-MM-02`, `P-MM-03` | Federal & Quebec RRSP withdrawal withholding brackets |
| `rrif-minimums` | CRA / ARC | `retirement-rules` | `R-ACC-05`, `R-TAX-09` | RRIF / FERR minimum withdrawal rules & factors |
| `resp-limits` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-06` | RESP / REEE lifetime contribution limit & over-contribution rules |
| `hbp-rules` | CRA / ARC | `retirement-rules` | `R-ACC-01`, `P-MM-02` | Home Buyers' Plan / RAP withdrawal & repayment rules |

### Topic Entry Template

```yaml
  - id: rdsp-limits
    name_en: "RDSP — Contribution Limits"
    name_fr: "REEI — Plafonds de cotisation"
    organism: "CRA / ARC"
    category: "tax-limits"
    frequency: "daily"
    fetch_mode: "http"        # AWS prod: "http" (Lambda) | "browser" (ECS Fargate Playwright) | "rss"
    kb_references: ["R-RF-02", "R-ACC-07"]
    key_terms: ["RDSP", "REEI", "200,000", "200 000"]
    urls:
      fr: "https://www.canada.ca/fr/agence-revenu/..."
      en: "https://www.canada.ca/en/revenue-agency/..."
```

> **Canada.ca User-Agent tip:** Always use an honest, descriptive `user_agent` (e.g. `CanGovWatch-BrokerageWatch/1.0`) with a polite delay (`>= 1.0s` per domain). Impersonating Chrome without full browser TLS fingerprints triggers Akamai read timeouts on `canada.ca`.

---

## 2. Stakeholder Distribution & Routing Rules

Controls **who** gets notified, on **which categories**, at **what minimum severity**, and via **which channels**.

| Severity | Trigger Rule | Default Stakeholder Routing |
| --- | --- | --- |
| `CRITICAL` | Dollar limit, percentage rate, age threshold, or effective year added/removed | Knowledge Steward, Tax SME, Compliance, Front-Line Ops (+ optional auto-ticket) |
| `MODERATE` | Substantive policy text change (`>= 6` diff lines) OR `FR_EN_DESYNC` | Knowledge Steward, Tax SME |
| `MINOR` | Small editorial/wording tweak or initial `BASELINE` capture | Knowledge Steward (Daily Digest only — no noisy push ping) |

### Production vs. Local Channel Mapping

| Channel | AWS Production Implementation | Local Prototype (`config/distribution.yaml`) |
| --- | --- | --- |
| **Daily Digest** | Archived in S3 `/digests/` + emailed via **Amazon SES** | Local HTML + MD in `output/digests/` |
| **Team Chat** | **SNS → Webhook Lambda** reading URL from **AWS Secrets Manager** (Teams / Slack) | `teams_webhook` + `TEAMS_WEBHOOK_URL` in `.env` |
| **Email Alerts** | **SNS → Amazon SES** verified domain identity | `email_smtp` + `SMTP_*` in `.env` |
| **Ticketing (Optional)** | **SNS (`CRITICAL`) → Jira / ServiceNow Lambda** | Future hook |
| **Audit Trail** | **DynamoDB `NotificationAudit`** + **SQS DLQ** | SQLite `notifications` table |

---

## 3. Secrets & Environment Management

- **AWS Production:** Never store secrets in environment variables or Git. Store webhook URLs and third-party API tokens in **AWS Secrets Manager** (KMS-encrypted) and authenticate Bedrock, S3, DynamoDB, SNS, and SES strictly via **IAM Task/Execution Roles**.
- **Local Development:** Copy `.env.example` to `.env` (gitignored) for optional `ANTHROPIC_API_KEY`, `TEAMS_WEBHOOK_URL`, or `SMTP_*` testing.
