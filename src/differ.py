"""Diff engine, numeric/rate delta detector, bilingual FR/EN parity checker, and severity classifier."""

from __future__ import annotations

import difflib
from typing import Dict, List, Optional, Tuple

from .cleaner import extract_facts
from .models import CleanedPage, LangDiff


def compute_lang_diff(
    lang: str,
    old_markdown: Optional[str],
    old_hash: Optional[str],
    new_page: Optional[CleanedPage],
) -> Optional[LangDiff]:
    if new_page is None:
        return None

    # First time seeing this page -> baseline
    if old_markdown is None or old_hash is None:
        return LangDiff(
            lang=lang,
            changed=True,
            is_baseline=True,
            old_hash=None,
            new_hash=new_page.content_hash,
            added_lines=new_page.markdown.splitlines()[:20],
            removed_lines=[],
            unified_diff="(Initial baseline capture into Personal Brain)",
            numeric_added=[],
            numeric_removed=[],
        )

    if old_hash == new_page.content_hash:
        return LangDiff(
            lang=lang,
            changed=False,
            is_baseline=False,
            old_hash=old_hash,
            new_hash=new_page.content_hash,
        )

    old_lines = old_markdown.splitlines()
    new_lines = new_page.markdown.splitlines()
    diff_lines = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"{new_page.topic_id}/{lang} (previous)",
            tofile=f"{new_page.topic_id}/{lang} (current)",
            lineterm="",
            n=2,
        )
    )

    added = [ln[1:].strip() for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++") and ln[1:].strip()]
    removed = [ln[1:].strip() for ln in diff_lines if ln.startswith("-") and not ln.startswith("---") and ln[1:].strip()]

    old_facts = extract_facts(old_markdown)
    new_facts = new_page.extracted_facts

    old_tokens = set(old_facts["dollars"] + old_facts["percents"] + old_facts["years"])
    new_tokens = set(new_facts["dollars"] + new_facts["percents"] + new_facts["years"])

    numeric_added = sorted(new_tokens - old_tokens)
    numeric_removed = sorted(old_tokens - new_tokens)

    return LangDiff(
        lang=lang,
        changed=True,
        is_baseline=False,
        old_hash=old_hash,
        new_hash=new_page.content_hash,
        added_lines=added,
        removed_lines=removed,
        unified_diff="\n".join(diff_lines[:200]),
        numeric_added=numeric_added,
        numeric_removed=numeric_removed,
    )


def evaluate_bilingual_change(
    fr_diff: Optional[LangDiff],
    en_diff: Optional[LangDiff],
) -> Tuple[bool, str, str, Dict[str, Dict[str, List[str]]]]:
    """Return (any_changed, severity, parity_status, numeric_deltas)."""
    fr_changed = bool(fr_diff and fr_diff.changed)
    en_changed = bool(en_diff and en_diff.changed)

    if not fr_changed and not en_changed:
        return False, "MINOR", "SYNCED", {}

    fr_base = bool(fr_diff and fr_diff.is_baseline)
    en_base = bool(en_diff and en_diff.is_baseline)

    # Parity assessment
    if fr_base and en_base:
        parity = "BASELINE"
    elif fr_changed and en_changed:
        parity = "SYNCED"
    elif (fr_changed and en_diff is not None) or (en_changed and fr_diff is not None):
        parity = "FR_EN_DESYNC"
    else:
        parity = "BASELINE" if (fr_base or en_base) else "SYNCED"

    numeric_deltas: Dict[str, Dict[str, List[str]]] = {}
    has_numeric_change = False
    total_changed_lines = 0

    for d in (fr_diff, en_diff):
        if d and d.changed:
            numeric_deltas[d.lang] = {
                "added": d.numeric_added,
                "removed": d.numeric_removed,
            }
            if d.numeric_added or d.numeric_removed:
                has_numeric_change = True
            total_changed_lines += len(d.added_lines) + len(d.removed_lines)

    # Severity scoring
    if parity == "BASELINE":
        severity = "MINOR"
    elif has_numeric_change:
        severity = "CRITICAL"
    elif parity == "FR_EN_DESYNC" or total_changed_lines >= 6:
        severity = "MODERATE"
    else:
        severity = "MINOR"

    return True, severity, parity, numeric_deltas
