"""Core data structures for CanGovWatch."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


SEVERITY_ORDER = {"MINOR": 1, "MODERATE": 2, "CRITICAL": 3}


@dataclass
class WatchSettings:
    user_agent: str
    request_timeout_sec: int = 20
    delay_between_requests_sec: float = 1.0
    max_retries: int = 3
    broken_link_threshold: int = 3


@dataclass
class WatchedTopic:
    id: str
    name_en: str
    name_fr: str
    organism: str
    category: str
    frequency: str
    kb_references: List[str] = field(default_factory=list)
    key_terms: List[str] = field(default_factory=list)
    urls: Dict[str, str] = field(default_factory=dict)  # {"fr": ..., "en": ...}


@dataclass
class Subscriber:
    id: str
    name: str
    role: str
    email: str
    categories: List[str]
    min_severity: str
    notify_on_desync: bool = True
    notify_on_broken_link: bool = False
    channels: List[str] = field(default_factory=list)

    def matches(self, category: str, severity: str, parity_status: str) -> bool:
        cat_ok = "*" in self.categories or category in self.categories
        if not cat_ok:
            return False
        if parity_status == "FR_EN_DESYNC" and self.notify_on_desync:
            return True
        return SEVERITY_ORDER.get(severity, 0) >= SEVERITY_ORDER.get(self.min_severity, 1)


@dataclass
class FetchResult:
    topic_id: str
    lang: str
    url: str
    status_code: Optional[int]
    ok: bool
    not_modified: bool = False
    html: str = ""
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    error: Optional[str] = None
    fetched_at: str = ""


@dataclass
class CleanedPage:
    topic_id: str
    lang: str
    url: str
    title: str
    official_date_modified: Optional[str]
    markdown: str
    content_hash: str
    word_count: int
    extracted_facts: Dict[str, List[str]] = field(default_factory=dict)


@dataclass
class LangDiff:
    lang: str
    changed: bool
    is_baseline: bool
    old_hash: Optional[str]
    new_hash: Optional[str]
    added_lines: List[str] = field(default_factory=list)
    removed_lines: List[str] = field(default_factory=list)
    unified_diff: str = ""
    numeric_added: List[str] = field(default_factory=list)
    numeric_removed: List[str] = field(default_factory=list)


@dataclass
class ChangeEvent:
    topic: WatchedTopic
    detected_at: str
    severity: str                    # CRITICAL | MODERATE | MINOR
    parity_status: str               # SYNCED | FR_EN_DESYNC | BASELINE
    fr_diff: Optional[LangDiff]
    en_diff: Optional[LangDiff]
    numeric_deltas: Dict[str, Dict[str, List[str]]]
    summary_en: str = ""
    summary_fr: str = ""
    analyzer_mode: str = "deterministic"
    change_id: Optional[int] = None


@dataclass
class RunSummary:
    run_id: int
    started_at: str
    finished_at: str
    mode: str
    topics_checked: int
    pages_fetched: int
    changes_detected: int
    desync_count: int
    errors_count: int
    alerts_sent: int
    digest_html_path: Optional[str] = None
    dashboard_path: Optional[str] = None
