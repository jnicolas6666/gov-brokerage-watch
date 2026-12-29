# CLI, Daily Scheduler & Alerts

## CLI Reference (`main.py`)

Run all commands from the project root (`gov-brokerage-watch`):

```powershell
# Full bilingual watch cycle (fetch -> clean -> diff -> brain -> digest -> dashboard)
python main.py run

# Test a single topic without firing external webhooks/emails
python main.py run --topic tfsa-limits --dry-run

# Force re-fetch ignoring ETag / If-Modified-Since headers
python main.py run --force

# Inspect watchlist health, official modified dates, and linked KB references
python main.py status

# Full-text search across all cleaned FR & EN pages in the Personal Brain
python main.py query "plafond celi"
python main.py query "withholding"
python main.py query "7 500"

# View reverse-chronological change log
python main.py history --limit 20

# Rebuild the interactive HTML dashboard
python main.py report
```

---

## Daily Scheduling (Windows Task Scheduler)

Register an automatic daily job (default **07:00 AM local time**):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_daily_schedule.ps1 -RunTime "07:00"
```

What this registers:
- **Task name:** `CanGovWatch-Daily-GovWatch`
- **Wrapper:** `scripts/run_daily.bat`
- **Logs:** Daily rotated logs written to `output/logs/run_YYYY-MM-DD.log`
- **Resilience:** Configured with `-StartWhenAvailable` so if your computer was asleep at 07:00, it runs as soon as it wakes up.

To trigger manually or remove later:

```powershell
Start-ScheduledTask -TaskName "CanGovWatch-Daily-GovWatch"
Unregister-ScheduledTask -TaskName "CanGovWatch-Daily-GovWatch" -Confirm:$false
```

---

## Automated Verification Suite

Run the isolated end-to-end test suite (uses a temporary directory and never modifies your live `brain/`):

```powershell
python tests/test_pipeline.py
```

Verifies:
1. Canada.ca HTML boilerplate stripping (`header`, `nav`, `footer`, feedback widgets) and Markdown table preservation.
2. Quiet re-runs produce `0` changes and `0` alerts (`NO_CHANGE`).
3. Simulated TFSA limit increase (`$7,000 -> $7,500`) on EN only triggers `CRITICAL` + `FR_EN_DESYNC` + stakeholder notifications.
4. FR catch-up (`7 000 $ -> 7 500 $`) updates the brain and passes SQLite FTS5 bilingual search.
