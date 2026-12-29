"""Impact summarizer: deterministic offline brief + optional Claude Messages API upgrade."""

from __future__ import annotations

import json
import os
from typing import Tuple

import requests

from .models import ChangeEvent


def _deterministic_summary(event: ChangeEvent) -> Tuple[str, str]:
    kb = ", ".join(event.topic.kb_references) or "N/A"

    if event.parity_status == "BASELINE":
        en = (
            f"Initial baseline captured for {event.topic.name_en} ({event.topic.organism}). "
            f"Cleaned FR and EN snapshots stored in Personal Brain. Linked KB: {kb}."
        )
        fr = (
            f"Capture initiale enregistrée pour {event.topic.name_fr} ({event.topic.organism}). "
            f"Versions FR et EN nettoyées dans le cerveau personnel. Pages KB liées : {kb}."
        )
        return en, fr

    parts_en = []
    parts_fr = []

    for lang, delta in event.numeric_deltas.items():
        rem = delta.get("removed", [])
        add = delta.get("added", [])
        if rem or add:
            parts_en.append(f"{lang.upper()} values changed: removed {rem or 'none'}, added {add or 'none'}")
            parts_fr.append(f"Valeurs {lang.upper()} modifiées : retiré {rem or 'aucune'}, ajouté {add or 'aucune'}")

    if not parts_en:
        fr_n = len(event.fr_diff.added_lines) + len(event.fr_diff.removed_lines) if event.fr_diff else 0
        en_n = len(event.en_diff.added_lines) + len(event.en_diff.removed_lines) if event.en_diff else 0
        parts_en.append(f"Text updated (FR: {fr_n} diff lines, EN: {en_n} diff lines)")
        parts_fr.append(f"Texte mis à jour (FR : {fr_n} lignes modifiées, EN : {en_n} lignes modifiées)")

    if event.parity_status == "FR_EN_DESYNC":
        updated = "FR" if (event.fr_diff and event.fr_diff.changed) else "EN"
        lagging = "EN" if updated == "FR" else "FR"
        parts_en.append(f"BILINGUAL DESYNC: only {updated} updated; {lagging} has not changed yet")
        parts_fr.append(f"DÉSYNCHRO BILINGUE : seul {updated} a changé; {lagging} n'est pas encore à jour")

    en = "; ".join(parts_en) + f". Review internal KB pages: {kb}."
    fr = "; ".join(parts_fr) + f". Vérifier les pages KB internes : {kb}."
    return en, fr


SYSTEM_PROMPT = (
    "You are CanGovWatch, an automated bilingual (French and English) regulatory watch analyst "
    "for a Canadian self-directed brokerage.\n\n"
    "RULES:\n"
    "1. Zero fabrication: Never invent or assume dollar limits, rates, brackets, ages, or rules. "
    "Only state facts directly supported by the provided diff and metadata.\n"
    "2. Numeric precision first: Always call out exact old -> new values for any changed dollar limit, "
    "withholding rate, percentage, age threshold, or tax year.\n"
    "3. Bilingual FR/EN parity check: Explicitly warn if only one language updated (FR_EN_DESYNC) "
    "or if numbers/dates disagree between FR and EN.\n"
    "4. Use standard Canadian bilingual terms (TFSA/CELI, RRSP/REER, FHSA/CELIAPP, RRIF/FERR, "
    "RESP/REEE, HBP/RAP, withholding tax/retenue a la source).\n"
    "5. Always reference the affected internal KB Reference IDs and state concisely what to review.\n"
    "6. Report official facts objectively; never give personalized tax, legal, or investment advice.\n"
    "7. Return STRICT valid JSON with keys \"summary_en\" and \"summary_fr\" (2-3 concise sentences each, "
    "no markdown fences or extra text)."
)


def _claude_summary(event: ChangeEvent, api_key: str, model: str) -> Tuple[str, str]:
    prompt = (
        "Analyze this detected change on a Canadian government / regulator page and return STRICT JSON "
        'with keys "summary_en" and "summary_fr".\n\n'
        f"Topic: {event.topic.name_en} / {event.topic.name_fr}\n"
        f"Organism: {event.topic.organism}\n"
        f"Severity: {event.severity} | Parity: {event.parity_status}\n"
        f"Linked KB References: {event.topic.kb_references}\n"
        f"Numeric deltas: {json.dumps(event.numeric_deltas, ensure_ascii=False)}\n\n"
        f"FR DIFF:\n{(event.fr_diff.unified_diff if event.fr_diff else '')[:3000]}\n\n"
        f"EN DIFF:\n{(event.en_diff.unified_diff if event.en_diff else '')[:3000]}"
    )

    resp = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": model,
            "max_tokens": 500,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    text = "".join(
        block.get("text", "")
        for block in data.get("content", [])
        if block.get("type") == "text"
    ).strip()

    # Strip optional code fence
    if text.startswith("```"):
        text = text.strip("`").lstrip("json").strip()

    parsed = json.loads(text)
    return str(parsed["summary_en"]).strip(), str(parsed["summary_fr"]).strip()


def analyze_change(event: ChangeEvent) -> ChangeEvent:
    """Populate summary_en, summary_fr, and analyzer_mode on ChangeEvent."""
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6").strip()

    if api_key and event.parity_status != "BASELINE":
        try:
            en, fr = _claude_summary(event, api_key, model)
            event.summary_en = en
            event.summary_fr = fr
            event.analyzer_mode = f"claude:{model}"
            return event
        except Exception:
            pass

    en, fr = _deterministic_summary(event)
    event.summary_en = en
    event.summary_fr = fr
    event.analyzer_mode = "deterministic"
    return event
