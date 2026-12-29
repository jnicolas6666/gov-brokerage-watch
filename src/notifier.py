"""Stakeholder distribution engine: HTML/MD digests, Teams webhook, SMTP email, and audit log."""

from __future__ import annotations

import html
import os
import smtplib
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from .brain import PersonalBrain
from .models import ChangeEvent, Subscriber


class NotificationEngine:
    def __init__(
        self,
        base_dir: Path,
        channels_cfg: Dict[str, Any],
        subscribers: List[Subscriber],
        brain: PersonalBrain,
    ) -> None:
        self.base_dir = base_dir
        self.channels_cfg = channels_cfg
        self.subscribers = subscribers
        self.brain = brain
        self.digests_dir = base_dir / channels_cfg.get("digest_html", {}).get("output_dir", "output/digests")
        self.digests_dir.mkdir(parents=True, exist_ok=True)

    def match_subscribers(self, event: ChangeEvent) -> List[Subscriber]:
        return [
            s
            for s in self.subscribers
            if s.matches(event.topic.category, event.severity, event.parity_status)
        ]

    def dispatch(
        self,
        run_id: int,
        events: List[ChangeEvent],
        broken_links: List[Dict[str, Any]],
        dry_run: bool = False,
    ) -> Tuple[int, Optional[Path]]:
        """Generate digests, dispatch channel alerts, and log every delivery to SQLite."""
        if not events and not broken_links:
            return 0, None

        digest_html_path, digest_md_path = self._write_digests(run_id, events, broken_links)
        alerts_sent = 0

        for event in events:
            matched = self.match_subscribers(event)
            for sub in matched:
                for channel in sub.channels:
                    ch_cfg = self.channels_cfg.get(channel, {})
                    if not ch_cfg.get("enabled", False):
                        self.brain.record_notification(
                            run_id,
                            event.change_id,
                            sub.id,
                            sub.name,
                            channel,
                            "SKIPPED_DISABLED",
                            "Channel disabled in distribution.yaml",
                        )
                        continue

                    if channel == "digest_html":
                        self.brain.record_notification(
                            run_id,
                            event.change_id,
                            sub.id,
                            sub.name,
                            channel,
                            "RECORDED",
                            str(digest_html_path.name),
                        )
                        alerts_sent += 1

                    elif channel == "console":
                        print(
                            f"  [ALERT -> {sub.name} ({sub.role})] "
                            f"[{event.severity}] {event.topic.id} ({event.parity_status}): {event.summary_en}"
                        )
                        self.brain.record_notification(
                            run_id,
                            event.change_id,
                            sub.id,
                            sub.name,
                            channel,
                            "SENT_DRY_RUN" if dry_run else "SENT",
                            event.summary_en[:160],
                        )
                        alerts_sent += 1

                    elif channel == "teams_webhook":
                        status, detail = self._send_teams(event, sub, dry_run)
                        self.brain.record_notification(
                            run_id, event.change_id, sub.id, sub.name, channel, status, detail
                        )
                        if status.startswith("SENT"):
                            alerts_sent += 1

                    elif channel == "email_smtp":
                        status, detail = self._send_email(event, sub, dry_run)
                        self.brain.record_notification(
                            run_id, event.change_id, sub.id, sub.name, channel, status, detail
                        )
                        if status.startswith("SENT"):
                            alerts_sent += 1

        # Broken-link alerts for stewards
        for bl in broken_links:
            for sub in self.subscribers:
                if sub.notify_on_broken_link:
                    print(
                        f"  [BROKEN LINK -> {sub.name}] {bl['topic_id']} ({bl['lang']}): "
                        f"{bl['consecutive_errors']} consecutive failures ({bl['error']})"
                    )
                    self.brain.record_notification(
                        run_id,
                        None,
                        sub.id,
                        sub.name,
                        "console",
                        "SENT",
                        f"BROKEN_LINK {bl['topic_id']}/{bl['lang']}: {bl['error']}",
                    )
                    alerts_sent += 1

        return alerts_sent, digest_html_path

    def _send_teams(self, event: ChangeEvent, sub: Subscriber, dry_run: bool) -> Tuple[str, str]:
        env_var = self.channels_cfg.get("teams_webhook", {}).get("env_var", "TEAMS_WEBHOOK_URL")
        webhook_url = os.getenv(env_var, "").strip()
        if not webhook_url:
            return "SKIPPED_NO_CONFIG", f"{env_var} not set in .env"
        if dry_run:
            return "SENT_DRY_RUN", f"Would POST Teams card for {event.topic.id}"

        color_map = {"CRITICAL": "DC2626", "MODERATE": "EA580C", "MINOR": "0284C7"}
        payload = {
            "@type": "MessageCard",
            "@context": "http://schema.org/extensions",
            "themeColor": color_map.get(event.severity, "0284C7"),
            "summary": f"CanGovWatch [{event.severity}] {event.topic.name_en}",
            "sections": [
                {
                    "activityTitle": f"CanGovWatch [{event.severity}] — {event.topic.name_en}",
                    "activitySubtitle": f"{event.topic.organism} | Parity: {event.parity_status} | Recipient: {sub.name}",
                    "facts": [
                        {"name": "Linked KB Pages", "value": ", ".join(event.topic.kb_references) or "None"},
                        {"name": "Summary (EN)", "value": event.summary_en},
                        {"name": "Résumé (FR)", "value": event.summary_fr},
                        {"name": "FR URL", "value": event.topic.urls.get("fr", "")},
                        {"name": "EN URL", "value": event.topic.urls.get("en", "")},
                    ],
                }
            ],
        }
        try:
            r = requests.post(webhook_url, json=payload, timeout=15)
            r.raise_for_status()
            return "SENT", f"HTTP {r.status_code}"
        except Exception as exc:
            return "FAILED", str(exc)[:200]

    def _send_email(self, event: ChangeEvent, sub: Subscriber, dry_run: bool) -> Tuple[str, str]:
        host = os.getenv("SMTP_HOST", "").strip()
        port = int(os.getenv("SMTP_PORT", "587"))
        user = os.getenv("SMTP_USER", "").strip()
        password = os.getenv("SMTP_PASSWORD", "").strip()
        sender = os.getenv("SMTP_FROM", user).strip()

        if not (host and user and password and sub.email):
            return "SKIPPED_NO_CONFIG", "SMTP credentials not configured in .env"
        if dry_run:
            return "SENT_DRY_RUN", f"Would email {sub.email}"

        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"[CanGovWatch {event.severity}] {event.topic.name_en} / {event.topic.name_fr}"
        msg["From"] = sender
        msg["To"] = sub.email

        text_body = (
            f"CanGovWatch Regulatory Alert — {event.severity}\n"
            f"Topic: {event.topic.name_en} / {event.topic.name_fr}\n"
            f"Organism: {event.topic.organism} | Parity: {event.parity_status}\n"
            f"Linked KB: {', '.join(event.topic.kb_references)}\n\n"
            f"EN: {event.summary_en}\n"
            f"FR: {event.summary_fr}\n\n"
            f"FR URL: {event.topic.urls.get('fr', '')}\n"
            f"EN URL: {event.topic.urls.get('en', '')}\n"
        )
        msg.attach(MIMEText(text_body, "plain", "utf-8"))

        try:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.starttls()
                server.login(user, password)
                server.sendmail(sender, [sub.email], msg.as_string())
            return "SENT", f"Emailed {sub.email}"
        except Exception as exc:
            return "FAILED", str(exc)[:200]

    def _write_digests(
        self,
        run_id: int,
        events: List[ChangeEvent],
        broken_links: List[Dict[str, Any]],
    ) -> Tuple[Path, Path]:
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
        md_path = self.digests_dir / f"digest_{date_str}.md"
        html_path = self.digests_dir / f"digest_{date_str}.html"

        # Markdown digest
        md_lines = [
            f"# CanGovWatch Daily Regulatory Digest — Run #{run_id}",
            f"_Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}_\n",
        ]
        for ev in events:
            subs = ", ".join(s.name for s in self.match_subscribers(ev)) or "None"
            md_lines.extend(
                [
                    f"## [{ev.severity}] {ev.topic.name_en} / {ev.topic.name_fr}",
                    f"- **Organism:** {ev.topic.organism} | **Parity:** `{ev.parity_status}` | **KB Refs:** `{', '.join(ev.topic.kb_references)}`",
                    f"- **Distribution:** {subs}",
                    f"- **EN:** {ev.summary_en}",
                    f"- **FR:** {ev.summary_fr}",
                    f"- **Links:** [FR]({ev.topic.urls.get('fr', '')}) | [EN]({ev.topic.urls.get('en', '')})\n",
                ]
            )
        if broken_links:
            md_lines.append("## Broken / Failing Government Links\n")
            for bl in broken_links:
                md_lines.append(
                    f"- `{bl['topic_id']}` ({bl['lang'].upper()}): {bl['consecutive_errors']} consecutive errors — {bl['error']} ({bl['url']})"
                )
        md_path.write_text("\n".join(md_lines), encoding="utf-8")

        # HTML digest
        cards_html = []
        badge_colors = {"CRITICAL": "#dc2626", "MODERATE": "#ea580c", "MINOR": "#0284c7"}
        for ev in events:
            color = badge_colors.get(ev.severity, "#0284c7")
            subs = ", ".join(s.name for s in self.match_subscribers(ev)) or "None"
            kb_tags = " ".join(
                f"<span style='background:#e2e8f0;padding:2px 7px;border-radius:4px;font-size:12px;'>{html.escape(k)}</span>"
                for k in ev.topic.kb_references
            )
            diff_preview = ""
            if ev.en_diff and ev.en_diff.changed and not ev.en_diff.is_baseline:
                diff_preview += f"<pre style='background:#0f172a;color:#e2e8f0;padding:10px;border-radius:6px;overflow-x:auto;font-size:12px;'>{html.escape(ev.en_diff.unified_diff[:1800])}</pre>"
            if ev.fr_diff and ev.fr_diff.changed and not ev.fr_diff.is_baseline:
                diff_preview += f"<pre style='background:#0f172a;color:#e2e8f0;padding:10px;border-radius:6px;overflow-x:auto;font-size:12px;'>{html.escape(ev.fr_diff.unified_diff[:1800])}</pre>"

            cards_html.append(
                f"""
                <div style="background:#fff;border:1px solid #e2e8f0;border-left:5px solid {color};border-radius:10px;padding:18px;margin-bottom:16px;">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                    <h2 style="margin:0;font-size:17px;color:#0f172a;">{html.escape(ev.topic.name_en)} <span style="color:#64748b;font-weight:400;">/ {html.escape(ev.topic.name_fr)}</span></h2>
                    <div>
                      <span style="background:{color};color:#fff;padding:3px 9px;border-radius:999px;font-size:11px;font-weight:700;">{ev.severity}</span>
                      <span style="background:#f1f5f9;color:#334155;padding:3px 9px;border-radius:999px;font-size:11px;font-weight:600;margin-left:4px;">{ev.parity_status}</span>
                    </div>
                  </div>
                  <p style="font-size:13px;color:#475569;margin:8px 0;"><strong>Organism:</strong> {html.escape(ev.topic.organism)} &nbsp;|&nbsp; <strong>KB Refs:</strong> {kb_tags}</p>
                  <p style="font-size:13.5px;margin:6px 0;"><strong>EN:</strong> {html.escape(ev.summary_en)}</p>
                  <p style="font-size:13.5px;margin:6px 0;"><strong>FR:</strong> {html.escape(ev.summary_fr)}</p>
                  <p style="font-size:12.5px;color:#64748b;margin:8px 0;"><strong>Distribution:</strong> {html.escape(subs)}</p>
                  <p style="font-size:12.5px;margin:6px 0;">
                    <a href="{html.escape(ev.topic.urls.get('fr',''))}" style="color:#0284c7;">Official FR Page</a> &nbsp;·&nbsp;
                    <a href="{html.escape(ev.topic.urls.get('en',''))}" style="color:#0284c7;">Official EN Page</a>
                  </p>
                  {diff_preview}
                </div>
                """
            )

        html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>CanGovWatch Digest — Run #{run_id}</title></head>
<body style="font-family:'Segoe UI',system-ui,sans-serif;background:#f8fafc;color:#0f172a;padding:28px;max-width:960px;margin:0 auto;">
  <h1 style="margin:0 0 4px 0;">CanGovWatch — Daily Regulatory Change Digest</h1>
  <p style="color:#64748b;margin:0 0 22px 0;">Run #{run_id} · Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} · {len(events)} change(s) detected</p>
  {''.join(cards_html)}
</body>
</html>"""
        html_path.write_text(html_doc, encoding="utf-8")
        return html_path, md_path
