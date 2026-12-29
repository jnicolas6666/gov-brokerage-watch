# Configuration & Bilingual Watchlist

CanGovWatch is driven by two YAML files inside `config/` and optional credentials in `.env`.

## 1. Bilingual Watchlist (`config/watchlist.yaml`)

Every watched topic defines **both French (`fr`) and English (`en`) official URLs**, the governing organism, category, and the internal **Knowledge Base Reference IDs** (`kb_references`) that must be reviewed when a page changes.

### Current Watched Topics (16 Bilingual Pages)

| Topic ID | Organism | Category | Linked KB Refs | What It Tracks |
| --- | --- | --- | --- | --- |
| `tfsa-limits` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-03` | TFSA / CELI contributions & room guidance |
| `registered-plan-limits` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-01`, `R-ACC-03` | Official annual limits table (TFSA/CELI, RRSP/REER, MP/CD, DB/PD, DPSP/RPDB, ALDA/RVDAA, YMPE/MGAP) |
| `fhsa-limits` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-04` | FHSA / CELIAPP annual ($8,000) & lifetime ($40,000) rules |
| `rrsp-contributions` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-01` | RRSP / REER contribution & deduction rules |
| `rrsp-withholding-tax` | CRA / ARC | `withholding-tax` | `R-RF-01`, `P-MM-02`, `P-MM-03` | Federal & Quebec RRSP withdrawal withholding brackets (10%/20%/30% and 5%/10%/15% QC federal) |
| `rrif-minimums` | CRA / ARC | `retirement-rules` | `R-ACC-05`, `R-TAX-09` | RRIF / FERR minimum withdrawal rules & factors |
| `resp-limits` | CRA / ARC | `tax-limits` | `R-RF-02`, `R-ACC-06` | RESP / REEE $50,000 lifetime contribution limit & over-contribution rules |
| `hbp-rules` | CRA / ARC | `retirement-rules` | `R-ACC-01`, `P-MM-02` | Home Buyers' Plan / RAP withdrawal & repayment limits |

### Adding a New Government Page

Append an entry to `config/watchlist.yaml`:

```yaml
  - id: rdsp-limits
    name_en: "RDSP — Contribution Limits"
    name_fr: "REEI — Plafonds de cotisation"
    organism: "CRA / ARC"
    category: "tax-limits"
    frequency: "daily"
    kb_references: ["R-RF-02", "R-ACC-07"]
    key_terms: ["RDSP", "REEI", "200,000", "200 000"]
    urls:
      fr: "https://www.canada.ca/fr/agence-revenu/..."
      en: "https://www.canada.ca/en/revenue-agency/..."
```

> **Canada.ca User-Agent tip:** Always keep an honest, descriptive `user_agent` (like `CanGovWatch-BrokerageWatch/1.0`) with `delay_between_requests_sec: 1.0`. Impersonating Chrome without full browser TLS fingerprints triggers Akamai read timeouts on `canada.ca`.

---

## 2. Stakeholder Distribution (`config/distribution.yaml`)

Controls **who** gets notified, on **which categories**, at **what minimum severity**, and via **which channels**.

| Severity | Trigger Rule | Default Routing |
| --- | --- | --- |
| `CRITICAL` | Dollar limit, percentage rate, or effective year added/removed | Knowledge Steward, Tax SME, Compliance, Front-Line Ops |
| `MODERATE` | Substantive text change (>= 6 diff lines) OR `FR_EN_DESYNC` | Knowledge Steward, Tax SME |
| `MINOR` | Small wording/editorial change or initial `BASELINE` capture | Knowledge Steward (Digest + Console) |

### Channels

- `digest_html`: Always-on local HTML & Markdown daily digests saved in `output/digests/`.
- `console`: Structured stdout alert log (captured in `output/logs/run_YYYY-MM-DD.log` when scheduled).
- `teams_webhook`: Posts an Adaptive/MessageCard to Microsoft Teams when enabled + `TEAMS_WEBHOOK_URL` is set in `.env`.
- `email_smtp`: Sends bilingual alert emails via SMTP (e.g. Microsoft 365 `smtp.office365.com:587`) when enabled + `SMTP_*` vars are set in `.env`.

---

## 3. Environment Variables (`.env`)

Copy `.env.example` to `.env`:

```env
# Optional — enables Claude semantic impact summaries (deterministic fallback works with zero key)
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-sonnet-4-6

# Optional — Microsoft Teams webhook
TEAMS_WEBHOOK_URL=

# Optional — SMTP email dispatch
SMTP_HOST=smtp.office365.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
```
