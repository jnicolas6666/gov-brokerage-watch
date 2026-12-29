"""HTML cleaner tailored for Canadian government & regulator web pages.

Strips Canada.ca (WET-BOEW), Revenu Québec, and CIRO/OCRI chrome while preserving
headings, lists, tables, numbers, and official 'Date modified' metadata.
"""

from __future__ import annotations

import hashlib
import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup, Tag

from .models import CleanedPage

# Boilerplate elements common on Canada.ca, Revenu Québec, CIRO, and general sites
NOISE_SELECTORS = [
    "script",
    "style",
    "noscript",
    "iframe",
    "svg",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    ".pagedetails",
    ".gc-pg-hlpfl",
    ".gc-rprt-prblm",
    ".wb-share",
    "#wb-bc",
    "#wb-info",
    "#wb-srch",
    ".breadcrumb",
    ".breadcrumbs",
    ".skip-links",
    ".wb-inv",
    ".sr-only",
    ".visually-hidden",
    ".alert-cookie",
    ".cookie-banner",
    ".social-links",
    ".share-widget",
    ".print-only",
]

# Boilerplate trailing lines that occasionally slip past DOM stripping
NOISE_LINE_PATTERNS = [
    re.compile(r"^(Report a problem|Signaler un problème)", re.I),
    re.compile(r"^(Share this page|Partagez cette page)", re.I),
    re.compile(r"^(Date modified|Date de modification)\s*:", re.I),
    re.compile(r"^(Page details|Détails de la page)$", re.I),
    re.compile(r"^(Skip to main content|Passer au contenu principal)", re.I),
    re.compile(r"^(Top of page|Haut de la page)$", re.I),
]

# Regexes for deterministic brokerage fact extraction
DOLLAR_RE = re.compile(
    r"(?:\$\s?\d{1,3}(?:[,\s\u00a0]\d{3})*(?:\.\d{1,2})?|\d{1,3}(?:[,\s\u00a0]\d{3})+(?:\.\d{1,2})?\s?\$)"
)
PERCENT_RE = re.compile(r"\b\d{1,3}(?:[.,]\d{1,2})?\s?%")
YEAR_RE = re.compile(r"\b(20[2-3]\d)\b")


def _normalize_ws(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\u202f", " ")
    return re.sub(r"[ \t]+", " ", text).strip()


def _extract_official_date(soup: BeautifulSoup) -> Optional[str]:
    # 1. Canada.ca WET standard: <time property="dateModified">2026-01-01</time>
    time_tag = soup.find("time", attrs={"property": "dateModified"})
    if time_tag and time_tag.get_text(strip=True):
        return _normalize_ws(time_tag.get_text())

    # 2. Meta tag: <meta name="dcterms.modified" content="2026-01-01">
    for meta_name in ("dcterms.modified", "dcterms:modified", "article:modified_time"):
        meta = soup.find("meta", attrs={"name": meta_name}) or soup.find(
            "meta", attrs={"property": meta_name}
        )
        if meta and meta.get("content"):
            return _normalize_ws(str(meta["content"]))

    # 3. Text pattern inside #wb-dtmd
    dtmd = soup.find(id="wb-dtmd")
    if dtmd:
        m = re.search(r"\d{4}-\d{2}-\d{2}", dtmd.get_text())
        if m:
            return m.group(0)

    return None


def _table_to_markdown(table: Tag) -> str:
    rows: List[List[str]] = []
    for tr in table.find_all("tr"):
        cells = [_normalize_ws(c.get_text(" ", strip=True)) for c in tr.find_all(["th", "td"])]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""

    col_count = max(len(r) for r in rows)
    norm_rows = [r + [""] * (col_count - len(r)) for r in rows]
    # Escape pipes inside cells
    norm_rows = [[c.replace("|", "\\|") for c in r] for r in norm_rows]

    header = "| " + " | ".join(norm_rows[0]) + " |"
    sep = "| " + " | ".join(["---"] * col_count) + " |"
    body = ["| " + " | ".join(r) + " |" for r in norm_rows[1:]]
    return "\n".join([header, sep] + body)


def _node_to_markdown(container: Tag) -> str:
    blocks: List[str] = []
    seen_tables: set[int] = set()

    for elem in container.descendants:
        if not isinstance(elem, Tag):
            continue

        # Skip elements nested inside an already-rendered table
        if any(id(parent) in seen_tables for parent in elem.parents):
            continue

        name = elem.name.lower()
        if name in ("h1", "h2", "h3", "h4"):
            text = _normalize_ws(elem.get_text(" ", strip=True))
            if text and not _is_noise_line(text):
                level = int(name[1])
                blocks.append(f"{'#' * level} {text}")

        elif name == "table":
            seen_tables.add(id(elem))
            md_table = _table_to_markdown(elem)
            if md_table:
                blocks.append(md_table)

        elif name == "p":
            # Avoid duplicating paragraphs inside list items or tables
            if elem.find_parent(["li", "table"]):
                continue
            text = _normalize_ws(elem.get_text(" ", strip=True))
            if text and not _is_noise_line(text):
                blocks.append(text)

        elif name == "li":
            if elem.find_parent("table"):
                continue
            # Get direct text excluding nested sublists to keep clean bullets
            parts = []
            for child in elem.children:
                if isinstance(child, Tag) and child.name in ("ul", "ol"):
                    continue
                parts.append(child.get_text(" ", strip=True) if isinstance(child, Tag) else str(child))
            text = _normalize_ws(" ".join(parts))
            if text and not _is_noise_line(text):
                blocks.append(f"- {text}")

        elif name == "dl":
            if elem.find_parent("table"):
                continue
            dl_lines: List[str] = []
            for child in elem.find_all(["dt", "dd"], recursive=False):
                t = _normalize_ws(child.get_text(" ", strip=True))
                if not t or _is_noise_line(t):
                    continue
                if child.name == "dt":
                    dl_lines.append(f"**{t}**")
                else:
                    dl_lines.append(f": {t}")
            if dl_lines:
                blocks.append("\n".join(dl_lines))

    # Deduplicate consecutive identical blocks and join cleanly
    deduped: List[str] = []
    for b in blocks:
        if not deduped or deduped[-1] != b:
            deduped.append(b)
    return "\n\n".join(deduped).strip()


def _is_noise_line(text: str) -> bool:
    return any(p.search(text) for p in NOISE_LINE_PATTERNS)


def extract_facts(markdown: str) -> Dict[str, List[str]]:
    """Extract normalized dollar amounts, percentages, and tax years from clean text."""
    dollars = sorted({_normalize_ws(m.group(0)) for m in DOLLAR_RE.finditer(markdown)})
    percents = sorted({_normalize_ws(m.group(0)) for m in PERCENT_RE.finditer(markdown)})
    years = sorted({m.group(1) for m in YEAR_RE.finditer(markdown)})
    return {
        "dollars": dollars,
        "percents": percents,
        "years": years,
    }


def clean_html(topic_id: str, lang: str, url: str, html: str) -> CleanedPage:
    soup = BeautifulSoup(html, "lxml")

    official_date = _extract_official_date(soup)

    title = ""
    h1 = soup.find("h1")
    if h1:
        title = _normalize_ws(h1.get_text(" ", strip=True))
    elif soup.title and soup.title.string:
        title = _normalize_ws(soup.title.string)

    # Select main content container before removing noise
    main = (
        soup.find("main")
        or soup.find(attrs={"role": "main"})
        or soup.find("article")
        or soup.find(id="main-content")
        or soup.find(id="content")
        or soup.body
        or soup
    )

    # Strip boilerplate selectors inside main
    for selector in NOISE_SELECTORS:
        for tag in main.select(selector):
            tag.decompose()

    markdown = _node_to_markdown(main)
    if not markdown:
        # Fallback to plain text extraction if page uses unconventional markup
        fallback_lines = [
            _normalize_ws(line)
            for line in main.get_text("\n").splitlines()
            if _normalize_ws(line) and not _is_noise_line(_normalize_ws(line))
        ]
        markdown = "\n\n".join(fallback_lines)

    # Canonical hash ignores trailing whitespace differences
    canonical = "\n".join(line.rstrip() for line in markdown.splitlines()).strip()
    content_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    word_count = len(canonical.split())
    facts = extract_facts(canonical)

    return CleanedPage(
        topic_id=topic_id,
        lang=lang,
        url=url,
        title=title or topic_id,
        official_date_modified=official_date,
        markdown=canonical,
        content_hash=content_hash,
        word_count=word_count,
        extracted_facts=facts,
    )
