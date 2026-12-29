"""Main daily orchestration runner tying together all 5 BPMN swimlanes."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv

from .analyzer import analyze_change
from .brain import PersonalBrain
from .cleaner import clean_html
from .config_loader import load_distribution, load_watchlist
from .dashboard import build_dashboard
from .differ import compute_lang_diff, evaluate_bilingual_change
from .fetcher import GovFetcher
from .models import ChangeEvent, CleanedPage, LangDiff, RunSummary, WatchedTopic
from .notifier import NotificationEngine


def run_watch_cycle(
    base_dir: Path,
    topic_filter: Optional[str] = None,
    force: bool = False,
    dry_run: bool = False,
    mock_html_map: Optional[Dict[str, Dict[str, str]]] = None,
) -> RunSummary:
    load_dotenv(base_dir / ".env")

    settings, topics = load_watchlist(base_dir / "config" / "watchlist.yaml")
    channels_cfg, subscribers = load_distribution(base_dir / "config" / "distribution.yaml")

    if topic_filter:
        topics = [t for t in topics if t.id == topic_filter]
        if not topics:
            raise ValueError(f"Topic '{topic_filter}' not found in config/watchlist.yaml")

    brain = PersonalBrain(base_dir)
    fetcher = GovFetcher(settings)
    notifier = NotificationEngine(base_dir, channels_cfg, subscribers, brain)

    mode = "mock" if mock_html_map is not None else ("dry-run" if dry_run else "live")
    run_id = brain.start_run(mode)
    started_at = datetime.now(timezone.utc).isoformat()

    pages_fetched = 0
    errors_count = 0
    desync_count = 0
    change_events: List[ChangeEvent] = []
    broken_links: List[Dict[str, object]] = []

    print(f"\n=== CanGovWatch Run #{run_id} ({mode}) — {len(topics)} topic(s) ===")

    for topic in topics:
        print(f"\n[{topic.id}] {topic.name_en} ({topic.organism})")
        lang_diffs: Dict[str, Optional[LangDiff]] = {"fr": None, "en": None}

        for lang in ("fr", "en"):
            url = topic.urls.get(lang)
            if not url:
                continue

            prev_state = brain.get_page_state(topic.id, lang)
            prev_snap = brain.get_latest_snapshot(topic.id, lang)
            now_iso = datetime.now(timezone.utc).isoformat()

            # Step 2: Acquire HTML (live or mock test fixture)
            if mock_html_map is not None and topic.id in mock_html_map and lang in mock_html_map[topic.id]:
                raw_html = mock_html_map[topic.id][lang]
                pages_fetched += 1
                etag, last_mod = None, None
            else:
                res = fetcher.fetch(
                    topic_id=topic.id,
                    lang=lang,
                    url=url,
                    etag=prev_state["etag"] if prev_state else None,
                    last_modified=prev_state["last_modified_header"] if prev_state else None,
                    force=force,
                )
                pages_fetched += 1

                if not res.ok:
                    errors_count += 1
                    consec = brain.record_fetch_error(topic, lang, url, res.error or "Fetch failed", now_iso)
                    print(f"  {lang.upper()}: ERROR ({res.error}) [consecutive={consec}]")
                    if consec >= settings.broken_link_threshold:
                        broken_links.append(
                            {
                                "topic_id": topic.id,
                                "lang": lang,
                                "url": url,
                                "error": res.error,
                                "consecutive_errors": consec,
                            }
                        )
                    continue

                if res.not_modified and prev_snap is not None:
                    brain.record_no_change(topic, lang, url, now_iso, "NO_CHANGE", res.etag, res.last_modified)
                    lang_diffs[lang] = LangDiff(
                        lang=lang,
                        changed=False,
                        is_baseline=False,
                        old_hash=prev_snap["content_hash"],
                        new_hash=prev_snap["content_hash"],
                    )
                    print(f"  {lang.upper()}: 304 Not Modified")
                    continue

                raw_html = res.html
                etag, last_mod = res.etag, res.last_modified

            # Step 2b: Clean HTML -> Structured Markdown + Facts
            cleaned: CleanedPage = clean_html(topic.id, lang, url, raw_html)

            # Step 3: Compare against Personal Brain
            old_md = prev_snap["markdown_text"] if prev_snap else None
            old_hash = prev_snap["content_hash"] if prev_snap else None
            ldiff = compute_lang_diff(lang, old_md, old_hash, cleaned)
            lang_diffs[lang] = ldiff

            if ldiff and ldiff.changed:
                saved_path = brain.save_cleaned_page(
                    run_id=run_id,
                    topic=topic,
                    page=cleaned,
                    fetched_at=now_iso,
                    etag=etag,
                    last_modified=last_mod,
                    is_baseline=ldiff.is_baseline,
                )
                tag = "BASELINE" if ldiff.is_baseline else "CHANGED"
                print(
                    f"  {lang.upper()}: {tag} ({cleaned.word_count} words, mod={cleaned.official_date_modified or 'n/a'}) -> {saved_path.relative_to(base_dir)}"
                )
            else:
                brain.record_no_change(topic, lang, url, now_iso, "NO_CHANGE", etag, last_mod)
                print(f"  {lang.upper()}: NO_CHANGE ({cleaned.word_count} words)")

        # Step 4: Bilingual Parity & Intelligence
        any_changed, severity, parity, numeric_deltas = evaluate_bilingual_change(
            lang_diffs["fr"], lang_diffs["en"]
        )
        if any_changed:
            if parity == "FR_EN_DESYNC":
                desync_count += 1
            event = ChangeEvent(
                topic=topic,
                detected_at=datetime.now(timezone.utc).isoformat(),
                severity=severity,
                parity_status=parity,
                fr_diff=lang_diffs["fr"],
                en_diff=lang_diffs["en"],
                numeric_deltas=numeric_deltas,
            )
            event = analyze_change(event)
            brain.record_change(run_id, event)
            change_events.append(event)
            print(f"  => LOGGED CHANGE [{severity} | {parity}] ({event.analyzer_mode})")

    # Step 5: Stakeholder Distribution & Dashboard
    alerts_sent, digest_path = notifier.dispatch(run_id, change_events, broken_links, dry_run=dry_run)
    finished_at = brain.finish_run(
        run_id=run_id,
        topics_checked=len(topics),
        pages_fetched=pages_fetched,
        changes_detected=len(change_events),
        desync_count=desync_count,
        errors_count=errors_count,
        alerts_sent=alerts_sent,
    )
    dash_path = build_dashboard(base_dir, brain)

    print(
        f"\n=== Run #{run_id} Complete: {len(topics)} topics | {pages_fetched} pages | "
        f"{len(change_events)} changes | {desync_count} FR/EN desync | {errors_count} errors | {alerts_sent} alerts ==="
    )
    print(f"Dashboard: {dash_path}")
    if digest_path:
        print(f"Digest:    {digest_path}")

    return RunSummary(
        run_id=run_id,
        started_at=started_at,
        finished_at=finished_at,
        mode=mode,
        topics_checked=len(topics),
        pages_fetched=pages_fetched,
        changes_detected=len(change_events),
        desync_count=desync_count,
        errors_count=errors_count,
        alerts_sent=alerts_sent,
        digest_html_path=str(digest_path) if digest_path else None,
        dashboard_path=str(dash_path),
    )
