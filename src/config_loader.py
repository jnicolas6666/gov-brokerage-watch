"""YAML configuration loader for watchlist and stakeholder distribution."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml

from .models import Subscriber, WatchedTopic, WatchSettings


def load_watchlist(config_path: Path) -> Tuple[WatchSettings, List[WatchedTopic]]:
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    s = raw.get("settings", {})
    settings = WatchSettings(
        user_agent=s.get("user_agent", "CanGovWatch-BrokerageWatch/1.0"),
        request_timeout_sec=int(s.get("request_timeout_sec", 20)),
        delay_between_requests_sec=float(s.get("delay_between_requests_sec", 1.0)),
        max_retries=int(s.get("max_retries", 3)),
        broken_link_threshold=int(s.get("broken_link_threshold", 3)),
    )

    topics: List[WatchedTopic] = []
    for item in raw.get("topics", []):
        topics.append(
            WatchedTopic(
                id=item["id"],
                name_en=item.get("name_en", item["id"]),
                name_fr=item.get("name_fr", item["id"]),
                organism=item.get("organism", "Government of Canada"),
                category=item.get("category", "general"),
                frequency=item.get("frequency", "daily"),
                kb_references=list(item.get("kb_references", [])),
                key_terms=list(item.get("key_terms", [])),
                urls=dict(item.get("urls", {})),
            )
        )
    return settings, topics


def load_distribution(config_path: Path) -> Tuple[Dict[str, Any], List[Subscriber]]:
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    channels = raw.get("channels", {})
    subscribers: List[Subscriber] = []
    for sub in raw.get("subscribers", []):
        subscribers.append(
            Subscriber(
                id=sub["id"],
                name=sub["name"],
                role=sub.get("role", ""),
                email=sub.get("email", ""),
                categories=list(sub.get("categories", ["*"])),
                min_severity=sub.get("min_severity", "MODERATE").upper(),
                notify_on_desync=bool(sub.get("notify_on_desync", True)),
                notify_on_broken_link=bool(sub.get("notify_on_broken_link", False)),
                channels=list(sub.get("channels", ["digest_html", "console"])),
            )
        )
    return channels, subscribers
