"""Personal Brain storage layer: SQLite state + FTS5 search + versioned Markdown + CHANGELOG."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import ChangeEvent, CleanedPage, WatchedTopic


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    mode TEXT NOT NULL,
    topics_checked INTEGER DEFAULT 0,
    pages_fetched INTEGER DEFAULT 0,
    changes_detected INTEGER DEFAULT 0,
    desync_count INTEGER DEFAULT 0,
    errors_count INTEGER DEFAULT 0,
    alerts_sent INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS page_state (
    topic_id TEXT NOT NULL,
    lang TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT,
    organism TEXT,
    category TEXT,
    kb_references_json TEXT,
    etag TEXT,
    last_modified_header TEXT,
    official_date_modified TEXT,
    content_hash TEXT,
    word_count INTEGER DEFAULT 0,
    consecutive_errors INTEGER DEFAULT 0,
    last_error TEXT,
    last_status TEXT,
    last_checked_at TEXT,
    last_changed_at TEXT,
    PRIMARY KEY (topic_id, lang)
);

CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    topic_id TEXT NOT NULL,
    lang TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    official_date_modified TEXT,
    content_hash TEXT NOT NULL,
    word_count INTEGER NOT NULL,
    markdown_text TEXT NOT NULL,
    facts_json TEXT NOT NULL,
    snapshot_path TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    detected_at TEXT NOT NULL,
    topic_id TEXT NOT NULL,
    topic_name_en TEXT NOT NULL,
    topic_name_fr TEXT NOT NULL,
    organism TEXT NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    parity_status TEXT NOT NULL,
    fr_changed INTEGER NOT NULL,
    en_changed INTEGER NOT NULL,
    numeric_deltas_json TEXT NOT NULL,
    summary_en TEXT NOT NULL,
    summary_fr TEXT NOT NULL,
    diff_fr TEXT,
    diff_en TEXT,
    kb_references_json TEXT NOT NULL,
    analyzer_mode TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    change_id INTEGER,
    sent_at TEXT NOT NULL,
    subscriber_id TEXT NOT NULL,
    subscriber_name TEXT NOT NULL,
    channel TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
    topic_id,
    lang,
    title,
    organism,
    category,
    kb_references,
    content
);
"""


class PersonalBrain:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.brain_dir = base_dir / "brain"
        self.pages_dir = self.brain_dir / "pages"
        self.snapshots_dir = self.brain_dir / "snapshots"
        self.db_path = self.brain_dir / "regwatch.db"
        self.changelog_path = self.brain_dir / "CHANGELOG.md"
        self.jsonl_path = self.brain_dir / "changes.jsonl"

        self.pages_dir.mkdir(parents=True, exist_ok=True)
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
        if not self.changelog_path.exists():
            self.changelog_path.write_text(
                "# CanGovWatch — Master Regulatory Change Log\n\n"
                "> Chronological record of detected changes on Canadian government & regulator brokerage pages (FR + EN).\n\n",
                encoding="utf-8",
            )

    # --- Run lifecycle ---

    def start_run(self, mode: str) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO runs (started_at, mode) VALUES (?, ?)",
                (now, mode),
            )
            return int(cur.lastrowid)

    def finish_run(
        self,
        run_id: int,
        topics_checked: int,
        pages_fetched: int,
        changes_detected: int,
        desync_count: int,
        errors_count: int,
        alerts_sent: int,
    ) -> str:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE runs
                SET finished_at = ?, topics_checked = ?, pages_fetched = ?,
                    changes_detected = ?, desync_count = ?, errors_count = ?, alerts_sent = ?
                WHERE run_id = ?
                """,
                (
                    now,
                    topics_checked,
                    pages_fetched,
                    changes_detected,
                    desync_count,
                    errors_count,
                    alerts_sent,
                    run_id,
                ),
            )
        return now

    # --- Page state & snapshots ---

    def get_page_state(self, topic_id: str, lang: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM page_state WHERE topic_id = ? AND lang = ?",
                (topic_id, lang),
            ).fetchone()
            return dict(row) if row else None

    def get_latest_snapshot(self, topic_id: str, lang: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM snapshots
                WHERE topic_id = ? AND lang = ?
                ORDER BY id DESC LIMIT 1
                """,
                (topic_id, lang),
            ).fetchone()
            return dict(row) if row else None

    def record_no_change(
        self,
        topic: WatchedTopic,
        lang: str,
        url: str,
        checked_at: str,
        status: str = "NO_CHANGE",
        etag: Optional[str] = None,
        last_modified: Optional[str] = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE page_state
                SET url = ?, etag = COALESCE(?, etag),
                    last_modified_header = COALESCE(?, last_modified_header),
                    consecutive_errors = 0, last_error = NULL,
                    last_status = ?, last_checked_at = ?
                WHERE topic_id = ? AND lang = ?
                """,
                (url, etag, last_modified, status, checked_at, topic.id, lang),
            )

    def record_fetch_error(
        self,
        topic: WatchedTopic,
        lang: str,
        url: str,
        error: str,
        checked_at: str,
    ) -> int:
        prev = self.get_page_state(topic.id, lang)
        consec = (prev["consecutive_errors"] if prev else 0) + 1
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO page_state (
                    topic_id, lang, url, organism, category, kb_references_json,
                    consecutive_errors, last_error, last_status, last_checked_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ERROR', ?)
                ON CONFLICT(topic_id, lang) DO UPDATE SET
                    url = excluded.url,
                    consecutive_errors = excluded.consecutive_errors,
                    last_error = excluded.last_error,
                    last_status = 'ERROR',
                    last_checked_at = excluded.last_checked_at
                """,
                (
                    topic.id,
                    lang,
                    url,
                    topic.organism,
                    topic.category,
                    json.dumps(topic.kb_references),
                    consec,
                    error,
                    checked_at,
                ),
            )
        return consec

    def save_cleaned_page(
        self,
        run_id: int,
        topic: WatchedTopic,
        page: CleanedPage,
        fetched_at: str,
        etag: Optional[str],
        last_modified: Optional[str],
        is_baseline: bool,
    ) -> Path:
        """Persist updated page into brain/pages/, brain/snapshots/, SQLite, and FTS5."""
        ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        kb_yaml = ", ".join(topic.kb_references)
        frontmatter = (
            "---\n"
            f"topic_id: {topic.id}\n"
            f"lang: {page.lang}\n"
            f"title: \"{page.title.replace('\"', '')}\"\n"
            f"organism: \"{topic.organism}\"\n"
            f"category: {topic.category}\n"
            f"source_url: \"{page.url}\"\n"
            f"kb_references: [{kb_yaml}]\n"
            f"official_date_modified: \"{page.official_date_modified or 'unknown'}\"\n"
            f"last_verified: \"{fetched_at}\"\n"
            f"content_hash: \"{page.content_hash}\"\n"
            f"word_count: {page.word_count}\n"
            "---\n\n"
        )
        full_md = frontmatter + page.markdown + "\n"

        # 1. Current canonical page in personal brain
        topic_dir = self.pages_dir / topic.id
        topic_dir.mkdir(parents=True, exist_ok=True)
        current_path = topic_dir / f"{page.lang}.md"
        current_path.write_text(full_md, encoding="utf-8")

        # 2. Versioned historical snapshot
        snap_dir = self.snapshots_dir / topic.id
        snap_dir.mkdir(parents=True, exist_ok=True)
        snap_path = snap_dir / f"{ts_slug}_{page.lang}.md"
        snap_path.write_text(full_md, encoding="utf-8")

        status_label = "BASELINE" if is_baseline else "UPDATED"

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO snapshots (
                    run_id, topic_id, lang, fetched_at, official_date_modified,
                    content_hash, word_count, markdown_text, facts_json, snapshot_path
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    topic.id,
                    page.lang,
                    fetched_at,
                    page.official_date_modified,
                    page.content_hash,
                    page.word_count,
                    page.markdown,
                    json.dumps(page.extracted_facts, ensure_ascii=False),
                    str(snap_path),
                ),
            )
            conn.execute(
                """
                INSERT INTO page_state (
                    topic_id, lang, url, title, organism, category, kb_references_json,
                    etag, last_modified_header, official_date_modified, content_hash,
                    word_count, consecutive_errors, last_error, last_status,
                    last_checked_at, last_changed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?, ?)
                ON CONFLICT(topic_id, lang) DO UPDATE SET
                    url = excluded.url,
                    title = excluded.title,
                    organism = excluded.organism,
                    category = excluded.category,
                    kb_references_json = excluded.kb_references_json,
                    etag = excluded.etag,
                    last_modified_header = excluded.last_modified_header,
                    official_date_modified = excluded.official_date_modified,
                    content_hash = excluded.content_hash,
                    word_count = excluded.word_count,
                    consecutive_errors = 0,
                    last_error = NULL,
                    last_status = excluded.last_status,
                    last_checked_at = excluded.last_checked_at,
                    last_changed_at = excluded.last_changed_at
                """,
                (
                    topic.id,
                    page.lang,
                    page.url,
                    page.title,
                    topic.organism,
                    topic.category,
                    json.dumps(topic.kb_references),
                    etag,
                    last_modified,
                    page.official_date_modified,
                    page.content_hash,
                    page.word_count,
                    status_label,
                    fetched_at,
                    fetched_at,
                ),
            )
            # Refresh FTS5 index for this (topic_id, lang)
            conn.execute(
                "DELETE FROM pages_fts WHERE topic_id = ? AND lang = ?",
                (topic.id, page.lang),
            )
            conn.execute(
                """
                INSERT INTO pages_fts (topic_id, lang, title, organism, category, kb_references, content)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    topic.id,
                    page.lang,
                    page.title,
                    topic.organism,
                    topic.category,
                    ", ".join(topic.kb_references),
                    page.markdown,
                ),
            )

        return current_path

    # --- Change Log & Notifications ---

    def record_change(self, run_id: int, event: ChangeEvent) -> int:
        fr_changed = int(bool(event.fr_diff and event.fr_diff.changed))
        en_changed = int(bool(event.en_diff and event.en_diff.changed))
        diff_fr = event.fr_diff.unified_diff if event.fr_diff else ""
        diff_en = event.en_diff.unified_diff if event.en_diff else ""

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO changes (
                    run_id, detected_at, topic_id, topic_name_en, topic_name_fr,
                    organism, category, severity, parity_status, fr_changed, en_changed,
                    numeric_deltas_json, summary_en, summary_fr, diff_fr, diff_en,
                    kb_references_json, analyzer_mode
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    event.detected_at,
                    event.topic.id,
                    event.topic.name_en,
                    event.topic.name_fr,
                    event.topic.organism,
                    event.topic.category,
                    event.severity,
                    event.parity_status,
                    fr_changed,
                    en_changed,
                    json.dumps(event.numeric_deltas, ensure_ascii=False),
                    event.summary_en,
                    event.summary_fr,
                    diff_fr,
                    diff_en,
                    json.dumps(event.topic.kb_references),
                    event.analyzer_mode,
                ),
            )
            change_id = int(cur.lastrowid)
            event.change_id = change_id

        self._append_changelog(event)
        self._append_jsonl(run_id, event)
        return change_id

    def _append_changelog(self, event: ChangeEvent) -> None:
        kb_list = ", ".join(event.topic.kb_references) or "None"
        langs = []
        if event.fr_diff and event.fr_diff.changed:
            langs.append("FR")
        if event.en_diff and event.en_diff.changed:
            langs.append("EN")

        entry = [
            f"## [{event.severity}] {event.detected_at[:19]}Z — {event.topic.name_en} (`{event.topic.id}`)",
            f"- **Organism:** {event.topic.organism} | **Languages updated:** {', '.join(langs)} | **Parity:** `{event.parity_status}`",
            f"- **Linked KB References:** `{kb_list}`",
            f"- **Summary (EN):** {event.summary_en}",
            f"- **Résumé (FR):** {event.summary_fr}",
        ]
        for lang, delta in event.numeric_deltas.items():
            if delta.get("added") or delta.get("removed"):
                entry.append(
                    f"- **Numeric/Rate delta ({lang.upper()}):** "
                    f"Removed: `{delta.get('removed', [])}` → Added: `{delta.get('added', [])}`"
                )
        entry.append(
            f"- **URLs:** [FR]({event.topic.urls.get('fr', '')}) · [EN]({event.topic.urls.get('en', '')})\n\n---\n\n"
        )

        existing = self.changelog_path.read_text(encoding="utf-8")
        marker = "> Chronological record"
        if marker in existing:
            parts = existing.split("\n\n", 2)
            header = "\n\n".join(parts[:2]) + "\n\n"
            body = parts[2] if len(parts) > 2 else ""
            self.changelog_path.write_text(header + "\n".join(entry) + body, encoding="utf-8")
        else:
            with self.changelog_path.open("a", encoding="utf-8") as fh:
                fh.write("\n".join(entry))

    def _append_jsonl(self, run_id: int, event: ChangeEvent) -> None:
        record = {
            "change_id": event.change_id,
            "run_id": run_id,
            "detected_at": event.detected_at,
            "topic_id": event.topic.id,
            "organism": event.topic.organism,
            "category": event.topic.category,
            "severity": event.severity,
            "parity_status": event.parity_status,
            "kb_references": event.topic.kb_references,
            "numeric_deltas": event.numeric_deltas,
            "summary_en": event.summary_en,
            "summary_fr": event.summary_fr,
            "analyzer_mode": event.analyzer_mode,
        }
        with self.jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def record_notification(
        self,
        run_id: int,
        change_id: Optional[int],
        subscriber_id: str,
        subscriber_name: str,
        channel: str,
        status: str,
        detail: str = "",
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO notifications (
                    run_id, change_id, sent_at, subscriber_id, subscriber_name,
                    channel, status, detail
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, change_id, now, subscriber_id, subscriber_name, channel, status, detail),
            )

    # --- Queries for CLI & Dashboard ---

    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        safe_q = query.replace('"', '""').strip()
        if not safe_q:
            return []
        with self._connect() as conn:
            try:
                rows = conn.execute(
                    """
                    SELECT topic_id, lang, title, organism, category, kb_references,
                           snippet(pages_fts, 6, '[', ']', '...', 24) AS excerpt
                    FROM pages_fts
                    WHERE pages_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                    """,
                    (safe_q, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = conn.execute(
                    """
                    SELECT topic_id, lang, title, organism, category, kb_references,
                           substr(content, 1, 240) AS excerpt
                    FROM pages_fts
                    WHERE content LIKE ? OR title LIKE ?
                    LIMIT ?
                    """,
                    (f"%{query}%", f"%{query}%", limit),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_all_page_states(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM page_state ORDER BY topic_id, lang"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_recent_changes(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM changes ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_recent_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY run_id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_recent_notifications(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
