# Operations, Scheduling & Verification

This guide covers operating **CanGovWatch** both in **AWS Production** and locally using the included Python reference prototype.

---

## 1. AWS Production Operations

### Daily Schedule & Manual Replay
- **Scheduled trigger:** **Amazon EventBridge Scheduler** triggers the Step Functions workflow daily at `07:00 America/Toronto` (handles EST/EDT daylight saving automatically).
- **On-demand / single-topic run:** Start a Step Functions execution from the AWS Console or AWS CLI passing a topic override payload:

```bash
aws stepfunctions start-execution \
  --region ca-central-1 \
  --state-machine-arn arn:aws:states:ca-central-1:<ACCOUNT_ID>:stateMachine:CanGovWatch-Daily \
  --input '{"topic_filter": "tfsa-limits", "force": true, "dry_run": false}'
```

### Incident Runbooks
| Incident / Alarm | Root Cause | Operational Action |
| --- | --- | --- |
| **Broken Government Link (`ConsecutiveFetchErrors >= 3`)** | Agency moved or retired a page URL (404/410) | Locate the replacement FR + EN twin pages, update `WatchlistConfig`, re-run with `topic_filter` |
| **Persistent `FR_EN_DESYNC` (> 72h)** | Government updated one official language without the other | Hold bilingual client publication or issue internal caveat noting which language is authoritative |
| **Notification SQS DLQ > 0** | Expired Teams/Slack webhook or SES bounce | Rotate webhook in **AWS Secrets Manager** or verify SES recipient, then redrive SQS DLQ |
| **Bedrock Throttling / Outage** | Temporary regional quota or service event | Automatic fallback to deterministic numeric-delta brief keeps alerts flowing; no data loss |

### CI/CD Pipeline Checklist
1. Pull request runs `pytest` / `tests/test_pipeline.py` (HTML cleaning, table preservation, numeric delta detection, `FR_EN_DESYNC` detection, and routing rules).
2. Validate `watchlist.yaml` schema (every topic must specify both `fr` and `en` URLs and valid `kb_references`).
3. Deploy IaC (`cdk diff` → `cdk deploy` or `terraform plan` → `terraform apply`) to `staging` first, execute a `--dry-run` smoke execution, then promote to `prod`.

---

## 2. Local Reference Prototype CLI (`main.py`)

Use the local Python implementation to test new government URLs, inspect HTML cleaning quality, or prototype changes before promoting them to AWS:

```powershell
cd gov-brokerage-watch

# Full bilingual watch cycle (fetch -> clean -> diff -> brain -> digest -> dashboard)
python main.py run

# Test a single topic safely without sending external webhooks/emails
python main.py run --topic tfsa-limits --dry-run

# Force re-fetch ignoring ETag / If-Modified-Since cache
python main.py run --force

# Inspect watchlist health, official modified dates, and linked KB references
python main.py status

# Full-text search across all cleaned FR & EN pages in the local Personal Brain
python main.py query "plafond celi"
python main.py query "withholding"

# View reverse-chronological change log
python main.py history --limit 20

# Rebuild the standalone interactive HTML dashboard
python main.py report
```

### Local Daily Scheduler (Windows PoC)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_daily_schedule.ps1 -RunTime "07:00"
```

---

## 3. Automated End-to-End Test Suite

Run the isolated verification suite (uses a temporary directory and never modifies `brain/`):

```powershell
python tests/test_pipeline.py
```

Verifies:
1. Government HTML boilerplate stripping (`header`, `nav`, `footer`, Canada.ca feedback widgets) and Markdown table preservation.
2. Unchanged re-runs short-circuit to `NO_CHANGE` with `0` LLM calls and `0` alerts.
3. Simulated TFSA limit increase (`$7,000 -> $7,500`) on EN only triggers `CRITICAL` + `FR_EN_DESYNC` + stakeholder routing.
4. French catch-up (`7 000 $ -> 7 500 $`) updates the brain and passes bilingual full-text search.
