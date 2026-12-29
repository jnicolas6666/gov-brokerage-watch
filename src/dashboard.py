"""Interactive standalone HTML dashboard generator for CanGovWatch's Personal Brain."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from .brain import PersonalBrain


def build_dashboard(base_dir: Path, brain: PersonalBrain) -> Path:
    output_dir = base_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    dash_path = output_dir / "dashboard.html"

    states = brain.get_all_page_states()
    changes = brain.get_recent_changes(limit=50)
    runs = brain.get_recent_runs(limit=10)
    notifications = brain.get_recent_notifications(limit=50)

    # Group page states by topic_id for bilingual side-by-side table
    topics_map: Dict[str, Dict[str, Any]] = {}
    for row in states:
        tid = row["topic_id"]
        if tid not in topics_map:
            topics_map[tid] = {
                "topic_id": tid,
                "organism": row.get("organism") or "",
                "category": row.get("category") or "",
                "kb_refs": json.loads(row.get("kb_references_json") or "[]"),
                "fr": None,
                "en": None,
            }
        topics_map[tid][row["lang"]] = row

    total_topics = len(topics_map)
    total_pages = len(states)
    err_pages = sum(1 for r in states if r.get("last_status") == "ERROR")
    crit_changes = sum(1 for c in changes if c.get("severity") == "CRITICAL")
    desync_changes = sum(1 for c in changes if c.get("parity_status") == "FR_EN_DESYNC")
    last_run_str = runs[0]["started_at"][:19].replace("T", " ") + " UTC" if runs else "Never"

    def _status_pill(row: Dict[str, Any] | None) -> str:
        if not row:
            return "<span class='pill muted'>MISSING</span>"
        st = row.get("last_status") or "UNKNOWN"
        cls = {
            "NO_CHANGE": "ok",
            "BASELINE": "info",
            "UPDATED": "warn",
            "ERROR": "crit",
        }.get(st, "muted")
        mod = row.get("official_date_modified") or "—"
        words = row.get("word_count") or 0
        url = html.escape(row.get("url") or "#")
        err_tip = f" title='{html.escape(row.get('last_error') or '')}'" if st == "ERROR" else ""
        return (
            f"<span class='pill {cls}'{err_tip}>{html.escape(st)}</span> "
            f"<span class='sub'>{words}w · mod {html.escape(mod)} · "
            f"<a href='{url}' target='_blank'>open</a></span>"
        )

    topic_rows = []
    for tid, info in sorted(topics_map.items()):
        kb_html = " ".join(f"<code>{html.escape(k)}</code>" for k in info["kb_refs"]) or "—"
        topic_rows.append(
            f"""<tr>
              <td><strong>{html.escape(tid)}</strong><br><span class="sub">{html.escape(info['organism'])} · {html.escape(info['category'])}</span></td>
              <td>{kb_html}</td>
              <td>{_status_pill(info['fr'])}</td>
              <td>{_status_pill(info['en'])}</td>
            </tr>"""
        )

    change_cards = []
    for c in changes:
        sev = c["severity"]
        sev_cls = {"CRITICAL": "crit", "MODERATE": "warn", "MINOR": "info"}.get(sev, "muted")
        kb_refs = json.loads(c.get("kb_references_json") or "[]")
        kb_html = " ".join(f"<code>{html.escape(k)}</code>" for k in kb_refs) or "—"
        deltas = json.loads(c.get("numeric_deltas_json") or "{}")
        delta_parts = []
        for lg, d in deltas.items():
            if d.get("added") or d.get("removed"):
                delta_parts.append(
                    f"<strong>{lg.upper()}:</strong> -{html.escape(str(d.get('removed',[])))} / +{html.escape(str(d.get('added',[])))}"
                )
        delta_html = (
            f"<div class='delta'>{' &nbsp;|&nbsp; '.join(delta_parts)}</div>" if delta_parts else ""
        )
        diff_block = ""
        combined_diff = "\n\n".join(x for x in [c.get("diff_fr") or "", c.get("diff_en") or ""] if x.strip())
        if combined_diff:
            diff_block = f"<details><summary>Inspect Diff</summary><pre>{html.escape(combined_diff[:4000])}</pre></details>"

        change_cards.append(
            f"""<div class="change-card" data-sev="{html.escape(sev)}">
              <div class="cc-head">
                <div>
                  <span class="pill {sev_cls}">{html.escape(sev)}</span>
                  <span class="pill muted">{html.escape(c['parity_status'])}</span>
                  <strong style="margin-left:6px;">{html.escape(c['topic_name_en'])}</strong>
                  <span class="sub">({html.escape(c['topic_id'])})</span>
                </div>
                <span class="sub">{html.escape(c['detected_at'][:19].replace('T',' '))} UTC</span>
              </div>
              <p><strong>EN:</strong> {html.escape(c['summary_en'])}</p>
              <p><strong>FR:</strong> {html.escape(c['summary_fr'])}</p>
              {delta_html}
              <div class="cc-foot">Organism: {html.escape(c['organism'])} · Linked KB: {kb_html} · Analyzer: <code>{html.escape(c['analyzer_mode'])}</code></div>
              {diff_block}
            </div>"""
        )

    notif_rows = []
    for n in notifications:
        notif_rows.append(
            f"""<tr>
              <td>{html.escape((n['sent_at'] or '')[:19].replace('T',' '))}</td>
              <td>{html.escape(n['subscriber_name'])}</td>
              <td><code>{html.escape(n['channel'])}</code></td>
              <td><span class="pill {'ok' if str(n['status']).startswith('SENT') or n['status']=='RECORDED' else 'muted'}">{html.escape(n['status'])}</span></td>
              <td class="sub">{html.escape((n['detail'] or '')[:120])}</td>
            </tr>"""
        )

    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>CanGovWatch — Personal Brain & Regulatory Watch Dashboard</title>
<style>
  :root {{ --bg:#0f172a; --surf:#1e293b; --surf2:#263449; --bdr:#334155; --txt:#f1f5f9; --mut:#94a3b8; --acc:#38bdf8; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ font-family:"Segoe UI",system-ui,sans-serif; background:var(--bg); color:var(--txt); padding:26px; line-height:1.5; }}
  header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:14px; border-bottom:1px solid var(--bdr); padding-bottom:16px; margin-bottom:22px; }}
  h1 {{ font-size:24px; }} h1 span {{ color:var(--acc); }}
  .sub {{ color:var(--mut); font-size:12.5px; }}
  a {{ color:var(--acc); text-decoration:none; }} a:hover {{ text-decoration:underline; }}
  code {{ background:var(--surf2); color:var(--acc); padding:1px 6px; border-radius:4px; font-size:12px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin-bottom:24px; }}
  .kpi {{ background:var(--surf); border:1px solid var(--bdr); border-radius:10px; padding:14px 16px; }}
  .kpi .val {{ font-size:26px; font-weight:700; color:var(--acc); }}
  .kpi .lbl {{ font-size:12px; color:var(--mut); margin-top:2px; }}
  section {{ margin-bottom:28px; }}
  h2 {{ font-size:17px; margin-bottom:12px; color:#e2e8f0; display:flex; align-items:center; justify-content:space-between; }}
  table {{ width:100%; border-collapse:collapse; background:var(--surf); border:1px solid var(--bdr); border-radius:10px; overflow:hidden; font-size:13px; }}
  th, td {{ padding:10px 12px; text-align:left; border-bottom:1px solid var(--bdr); vertical-align:top; }}
  th {{ background:var(--surf2); color:var(--acc); font-weight:600; }}
  tr:last-child td {{ border-bottom:none; }}
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
  .pill.ok {{ background:rgba(34,197,94,.2); color:#4ade80; }}
  .pill.info {{ background:rgba(56,189,248,.2); color:#38bdf8; }}
  .pill.warn {{ background:rgba(251,146,60,.2); color:#fb923c; }}
  .pill.crit {{ background:rgba(248,113,113,.2); color:#f87171; }}
  .pill.muted {{ background:rgba(148,163,184,.18); color:#cbd5e1; }}
  .filters {{ display:flex; gap:6px; }}
  .fbtn {{ background:var(--surf); border:1px solid var(--bdr); color:var(--mut); padding:4px 10px; border-radius:6px; cursor:pointer; font-size:12px; }}
  .fbtn.active {{ background:var(--acc); color:#0f172a; border-color:var(--acc); font-weight:700; }}
  .change-card {{ background:var(--surf); border:1px solid var(--bdr); border-radius:10px; padding:14px 16px; margin-bottom:12px; }}
  .cc-head {{ display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px; margin-bottom:8px; }}
  .change-card p {{ font-size:13.5px; margin-bottom:4px; }}
  .delta {{ background:rgba(248,113,113,.12); border:1px solid rgba(248,113,113,.3); border-radius:6px; padding:6px 10px; margin:8px 0; font-size:12.5px; color:#fecaca; }}
  .cc-foot {{ margin-top:8px; font-size:12px; color:var(--mut); }}
  details {{ margin-top:8px; }}
  summary {{ cursor:pointer; color:var(--acc); font-size:12.5px; }}
  pre {{ background:#0b1220; color:#cbd5e1; padding:10px; border-radius:6px; overflow-x:auto; font-size:11.5px; margin-top:6px; }}
</style>
</head>
<body>
<header>
  <div>
    <h1><span>CanGovWatch</span> — Personal Brain &amp; Watch Dashboard</h1>
    <div class="sub">Last run: {html.escape(last_run_str)} · Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}</div>
  </div>
  <div class="sub">
    <a href="../docs/bpmn_viewer.html">Open BPMN Process Map →</a> &nbsp;·&nbsp;
    <a href="../brain/CHANGELOG.md">Open Master CHANGELOG.md →</a>
  </div>
</header>

<div class="kpis">
  <div class="kpi"><div class="val">{total_topics}</div><div class="lbl">Watched Topics</div></div>
  <div class="kpi"><div class="val">{total_pages}</div><div class="lbl">Bilingual Pages in Brain</div></div>
  <div class="kpi"><div class="val">{len(changes)}</div><div class="lbl">Logged Change Events</div></div>
  <div class="kpi"><div class="val" style="color:#f87171;">{crit_changes}</div><div class="lbl">Critical (Numeric/Rate)</div></div>
  <div class="kpi"><div class="val" style="color:#fb923c;">{desync_changes}</div><div class="lbl">FR/EN Desync Flags</div></div>
  <div class="kpi"><div class="val" style="color:{'#f87171' if err_pages else '#4ade80'};">{err_pages}</div><div class="lbl">Fetch Errors</div></div>
</div>

<section>
  <h2>Bilingual Watchlist Status (FR + EN)</h2>
  <table>
    <thead><tr><th>Topic / Organism</th><th>Linked KB Refs</th><th>French (FR)</th><th>English (EN)</th></tr></thead>
    <tbody>{''.join(topic_rows) or '<tr><td colspan="4" class="sub">No pages fetched yet. Run `python main.py run`.</td></tr>'}</tbody>
  </table>
</section>

<section>
  <h2>
    <span>Change Log</span>
    <span class="filters">
      <button class="fbtn active" onclick="filterSev('ALL', this)">All</button>
      <button class="fbtn" onclick="filterSev('CRITICAL', this)">Critical</button>
      <button class="fbtn" onclick="filterSev('MODERATE', this)">Moderate</button>
      <button class="fbtn" onclick="filterSev('MINOR', this)">Minor</button>
    </span>
  </h2>
  <div id="changes-list">
    {''.join(change_cards) or '<p class="sub">No change events logged yet.</p>'}
  </div>
</section>

<section>
  <h2>Distribution &amp; Notification Audit</h2>
  <table>
    <thead><tr><th>Timestamp (UTC)</th><th>Recipient</th><th>Channel</th><th>Status</th><th>Detail</th></tr></thead>
    <tbody>{''.join(notif_rows) or '<tr><td colspan="5" class="sub">No notifications recorded yet.</td></tr>'}</tbody>
  </table>
</section>

<script>
function filterSev(sev, btn) {{
  document.querySelectorAll('.fbtn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('.change-card').forEach(c => {{
    c.style.display = (sev === 'ALL' || c.dataset.sev === sev) ? 'block' : 'none';
  }});
}}
</script>
</body>
</html>"""

    dash_path.write_text(page_html, encoding="utf-8")
    return dash_path
