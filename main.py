"""CanGovWatch CLI — Canadian Government Brokerage Regulatory Watch Agent.

Usage:
    python main.py run [--topic <id>] [--force] [--dry-run]
    python main.py status
    python main.py query "<search terms>"
    python main.py history [--limit 20]
    python main.py report
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.brain import PersonalBrain
from src.dashboard import build_dashboard
from src.runner import run_watch_cycle

BASE_DIR = Path(__file__).resolve().parent


def cmd_run(args: argparse.Namespace) -> int:
    run_watch_cycle(
        base_dir=BASE_DIR,
        topic_filter=args.topic,
        force=args.force,
        dry_run=args.dry_run,
    )
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    brain = PersonalBrain(BASE_DIR)
    states = brain.get_all_page_states()
    runs = brain.get_recent_runs(limit=1)

    if runs:
        r = runs[0]
        print(
            f"Last Run #{r['run_id']} ({r['mode']}) @ {r['started_at'][:19]}Z | "
            f"topics={r['topics_checked']} changes={r['changes_detected']} errors={r['errors_count']}"
        )
    else:
        print("No runs recorded yet. Execute: python main.py run")
        return 0

    print("\nBilingual Brain State:")
    print(f"{'TOPIC':<24} {'LANG':<5} {'STATUS':<11} {'WORDS':<7} {'GOV MODIFIED':<14} {'KB REFS'}")
    print("-" * 86)
    for s in states:
        kb = ",".join(json.loads(s.get("kb_references_json") or "[]"))
        print(
            f"{s['topic_id']:<24} {s['lang'].upper():<5} {(s['last_status'] or ''):<11} "
            f"{(s['word_count'] or 0):<7} {(s['official_date_modified'] or 'n/a'):<14} {kb}"
        )
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    brain = PersonalBrain(BASE_DIR)
    results = brain.search(args.terms, limit=args.limit)
    if not results:
        print(f"No matches in Personal Brain for: {args.terms!r}")
        return 0

    print(f"\nFound {len(results)} match(es) in Personal Brain for {args.terms!r}:\n")
    for idx, r in enumerate(results, 1):
        print(f"{idx}. [{r['lang'].upper()}] {r['topic_id']} — {r['title']} ({r['organism']})")
        print(f"   KB Refs: {r['kb_references'] or 'None'}")
        print(f"   Excerpt: {r['excerpt']}\n")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    brain = PersonalBrain(BASE_DIR)
    changes = brain.get_recent_changes(limit=args.limit)
    if not changes:
        print("No changes logged yet.")
        return 0

    print(f"\nRecent Change Log ({len(changes)} entries):\n")
    for c in changes:
        print(
            f"#{c['id']} [{c['severity']} | {c['parity_status']}] {c['detected_at'][:19]}Z — "
            f"{c['topic_id']} ({c['organism']})"
        )
        print(f"   EN: {c['summary_en']}")
        print(f"   FR: {c['summary_fr']}\n")
    return 0


def cmd_report(_args: argparse.Namespace) -> int:
    brain = PersonalBrain(BASE_DIR)
    path = build_dashboard(BASE_DIR, brain)
    print(f"Dashboard rebuilt: {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cangovwatch",
        description="CanGovWatch — Canadian Government Brokerage Regulatory Watch Agent (FR + EN)",
    )
    sub = p.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Fetch, clean, compare, update brain, and distribute alerts")
    p_run.add_argument("--topic", help="Only check one topic ID (e.g. tfsa-limits)")
    p_run.add_argument("--force", action="store_true", help="Ignore ETag/If-Modified-Since cache")
    p_run.add_argument("--dry-run", action="store_true", help="Do not send external Teams/Email webhooks")
    p_run.set_defaults(func=cmd_run)

    p_status = sub.add_parser("status", help="Show watchlist health and last run summary")
    p_status.set_defaults(func=cmd_status)

    p_query = sub.add_parser("query", help="Full-text search across the agent's Personal Brain (FR + EN)")
    p_query.add_argument("terms", help="Search keywords (e.g. 'plafond celi' or 'withholding')")
    p_query.add_argument("--limit", type=int, default=8)
    p_query.set_defaults(func=cmd_query)

    p_hist = sub.add_parser("history", help="Show chronological change log")
    p_hist.add_argument("--limit", type=int, default=20)
    p_hist.set_defaults(func=cmd_history)

    p_rep = sub.add_parser("report", help="Rebuild interactive HTML dashboard")
    p_rep.set_defaults(func=cmd_report)

    return p


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
