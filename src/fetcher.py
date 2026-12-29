"""Polite HTTP fetcher with retries, conditional GET (ETag/Last-Modified), and rate limiting."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Optional

import requests

from .models import FetchResult, WatchSettings


class GovFetcher:
    def __init__(self, settings: WatchSettings) -> None:
        self.settings = settings
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": settings.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "fr-CA,fr;q=0.9,en-CA;q=0.8,en;q=0.7",
            }
        )
        self._last_request_ts: float = 0.0

    def _polite_wait(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        gap = self.settings.delay_between_requests_sec - elapsed
        if gap > 0 and self._last_request_ts > 0:
            time.sleep(gap)

    def fetch(
        self,
        topic_id: str,
        lang: str,
        url: str,
        etag: Optional[str] = None,
        last_modified: Optional[str] = None,
        force: bool = False,
    ) -> FetchResult:
        now = datetime.now(timezone.utc).isoformat()
        headers = {}
        if not force:
            if etag:
                headers["If-None-Match"] = etag
            if last_modified:
                headers["If-Modified-Since"] = last_modified

        last_err: Optional[str] = None
        for attempt in range(1, self.settings.max_retries + 1):
            self._polite_wait()
            self._last_request_ts = time.monotonic()
            try:
                resp = self.session.get(
                    url,
                    headers=headers,
                    timeout=self.settings.request_timeout_sec,
                    allow_redirects=True,
                )
                if resp.status_code == 304:
                    return FetchResult(
                        topic_id=topic_id,
                        lang=lang,
                        url=url,
                        status_code=304,
                        ok=True,
                        not_modified=True,
                        etag=resp.headers.get("ETag") or etag,
                        last_modified=resp.headers.get("Last-Modified") or last_modified,
                        fetched_at=now,
                    )
                if 200 <= resp.status_code < 300:
                    # Force UTF-8 when server omits charset or uses ISO-8859-1 on UTF-8 French pages
                    if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
                        resp.encoding = resp.apparent_encoding or "utf-8"
                    return FetchResult(
                        topic_id=topic_id,
                        lang=lang,
                        url=url,
                        status_code=resp.status_code,
                        ok=True,
                        html=resp.text,
                        etag=resp.headers.get("ETag"),
                        last_modified=resp.headers.get("Last-Modified"),
                        fetched_at=now,
                    )
                last_err = f"HTTP {resp.status_code}"
                if resp.status_code in (400, 403, 404, 410):
                    # Don't hammer permanent client errors
                    break
            except requests.RequestException as exc:
                last_err = f"{type(exc).__name__}: {exc}"

            if attempt < self.settings.max_retries:
                time.sleep(1.5 * attempt)

        return FetchResult(
            topic_id=topic_id,
            lang=lang,
            url=url,
            status_code=None,
            ok=False,
            error=last_err or "Unknown fetch error",
            fetched_at=now,
        )
