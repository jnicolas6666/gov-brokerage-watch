"""End-to-end verification test for CanGovWatch (runs in an isolated temp workspace)."""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.brain import PersonalBrain
from src.runner import run_watch_cycle

HTML_FR_V1 = """<!DOCTYPE html>
<html lang="fr">
<head><meta name="dcterms.modified" content="2026-01-01"><title>Cotisations CELI</title></head>
<body>
<header><nav>Menu Canada.ca</nav></header>
<main>
  <h1>Cotisations au compte d'épargne libre d'impôt (CELI)</h1>
  <p>Le plafond annuel de cotisation au CELI pour 2026 est de 7 000 $.</p>
  <table>
    <tr><th>Année</th><th>Plafond annuel CELI</th></tr>
    <tr><td>2025</td><td>7 000 $</td></tr>
    <tr><td>2026</td><td>7 000 $</td></tr>
  </table>
  <div class="pagedetails">Signaler un problème sur cette page</div>
</main>
<footer>Pied de page Canada.ca</footer>
</body>
</html>"""

HTML_EN_V1 = """<!DOCTYPE html>
<html lang="en">
<head><title>TFSA Contributions</title></head>
<body>
<header><nav>Canada.ca Nav</nav></header>
<main>
  <h1>Tax-Free Savings Account (TFSA) — Contributions</h1>
  <p>The annual TFSA dollar limit for 2026 is $7,000.</p>
  <table>
    <tr><th>Year</th><th>Annual TFSA dollar limit</th></tr>
    <tr><td>2025</td><td>$7,000</td></tr>
    <tr><td>2026</td><td>$7,000</td></tr>
  </table>
  <dl id="wb-dtmd"><dt>Date modified:</dt><dd><time property="dateModified">2026-01-01</time></dd></dl>
  <div class="gc-rprt-prblm">Report a problem on this page</div>
</main>
<footer>Canada.ca Footer</footer>
</body>
</html>"""

HTML_EN_V2 = HTML_EN_V1.replace(
    "The annual TFSA dollar limit for 2026 is $7,000.",
    "The annual TFSA dollar limit for 2027 is $7,500.",
).replace(
    "<tr><td>2026</td><td>$7,000</td></tr>",
    "<tr><td>2026</td><td>$7,000</td></tr><tr><td>2027</td><td>$7,500</td></tr>",
).replace("2026-01-01", "2026-11-15")

HTML_FR_V2 = HTML_FR_V1.replace(
    "Le plafond annuel de cotisation au CELI pour 2026 est de 7 000 $.",
    "Le plafond annuel de cotisation au CELI pour 2027 est de 7 500 $.",
).replace(
    "<tr><td>2026</td><td>7 000 $</td></tr>",
    "<tr><td>2026</td><td>7 000 $</td></tr><tr><td>2027</td><td>7 500 $</td></tr>",
).replace("2026-01-01", "2026-11-16")


def run_tests() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="cangovwatch_test_"))
    try:
        shutil.copytree(ROOT / "config", tmp / "config")

        # 1. Baseline capture
        r1 = run_watch_cycle(
            tmp,
            topic_filter="tfsa-limits",
            dry_run=True,
            mock_html_map={"tfsa-limits": {"fr": HTML_FR_V1, "en": HTML_EN_V1}},
        )
        assert r1.changes_detected == 1, f"Expected 1 baseline event, got {r1.changes_detected}"

        brain = PersonalBrain(tmp)
        fr_md = (tmp / "brain" / "pages" / "tfsa-limits" / "fr.md").read_text(encoding="utf-8")
        assert "Signaler un problème" not in fr_md, "Canada.ca noise leaked into cleaned Markdown!"
        assert "Pied de page" not in fr_md, "Footer leaked into cleaned Markdown!"
        assert "| 2026 | 7 000 $ |" in fr_md, "Table not preserved cleanly in Markdown!"

        # 2. Unchanged re-run -> 0 changes, 0 alerts
        r2 = run_watch_cycle(
            tmp,
            topic_filter="tfsa-limits",
            dry_run=True,
            mock_html_map={"tfsa-limits": {"fr": HTML_FR_V1, "en": HTML_EN_V1}},
        )
        assert r2.changes_detected == 0, f"Expected 0 changes on unchanged run, got {r2.changes_detected}"
        assert r2.alerts_sent == 0, f"Expected 0 alerts on unchanged run, got {r2.alerts_sent}"

        # 3. EN updates to $7,500 while FR lags -> CRITICAL + FR_EN_DESYNC
        r3 = run_watch_cycle(
            tmp,
            topic_filter="tfsa-limits",
            dry_run=True,
            mock_html_map={"tfsa-limits": {"fr": HTML_FR_V1, "en": HTML_EN_V2}},
        )
        assert r3.changes_detected == 1
        assert r3.desync_count == 1, "Expected FR_EN_DESYNC when only EN updated"
        latest = brain.get_recent_changes(limit=1)[0]
        assert latest["severity"] == "CRITICAL", f"Expected CRITICAL, got {latest['severity']}"
        assert latest["parity_status"] == "FR_EN_DESYNC"
        assert "$7,500" in latest["numeric_deltas_json"]
        assert r3.alerts_sent > 0, "Expected notifications dispatched for CRITICAL change"

        # 4. FR catches up to 7 500 $ + search Personal Brain via FTS5
        r4 = run_watch_cycle(
            tmp,
            topic_filter="tfsa-limits",
            dry_run=True,
            mock_html_map={"tfsa-limits": {"fr": HTML_FR_V2, "en": HTML_EN_V2}},
        )
        assert r4.changes_detected == 1
        hits_fr = brain.search("plafond")
        hits_en = brain.search("7,500")
        assert len(hits_fr) >= 1, "FTS5 FR search failed"
        assert len(hits_en) >= 1, "FTS5 EN search failed"

        assert (tmp / "output" / "dashboard.html").exists(), "Dashboard not generated"
        assert (tmp / "brain" / "CHANGELOG.md").exists(), "CHANGELOG.md not generated"

        print("\nALL END-TO-END TESTS PASSED SUCCESSFULLY.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run_tests()
