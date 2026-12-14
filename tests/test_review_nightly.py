from pathlib import Path
import re

from scripts.review_nightly import NIGHTLY_CHECKPOINT_UTC, coverage_gaps, nightly_status


def test_freshness_checkpoint_matches_nightly_workflow():
    workflow = Path(__file__).resolve().parents[1] / ".github/workflows/nightly.yml"
    cron = re.findall(r'^\s*- cron: "([^"]+)"', workflow.read_text(encoding="utf-8"), re.MULTILINE)
    hour, minute = NIGHTLY_CHECKPOINT_UTC
    assert cron == [f"{minute} {hour} * * *"]


def test_status_reports_partial_run_and_previous_complete_brief():
    state = {
        "schema_version": 1,
        "latest_run": {
            "as_of": "2026-12-14T10:30:00+00:00",
            "coverage": {"status": "partial", "confirmed_tickers": 1, "expected_tickers": 2},
            "changes": {"status": "unknown", "verified_count": 0},
        },
        "latest_brief_run": {"as_of": "2026-12-13T10:30:00+00:00"},
    }
    html = nightly_status(state)
    assert "2026-12-14 10:30 UTC" in html
    assert "2026-12-13 10:30 UTC" in html
    assert "Partial" in html and "1 of 2" in html
    assert "inconclusive" in html
    assert "0 verified changes" not in html
    assert 'href="nightly-state.json"' in html

    assert "Run freshness" in html and 'data-nightly-cutoff="2026-12-14T10:30:00+00:00"' in html
    assert "The latest run had incomplete coverage. The earlier complete brief remains available." in html
    assert html.count("data-nightly-cutoff=") == 1
    assert 'data-checkpoint-utc="10:30"' in html
    assert "Expected checkpoint daily at 10:30 UTC" in html
    state["latest_run"]["coverage"]["status"] = "complete"
    state["latest_run"]["changes"]["status"] = "none"
    quiet = nightly_status(state)
    assert "The latest run found no verified changes. The earlier complete brief remains available." in quiet
    state["latest_brief_run"] = None
    without_brief = nightly_status(state)
    assert "None confirmed in this publication" in without_brief
    assert "Brief status" not in without_brief


def test_cover_uses_promoted_run_and_keeps_snapshot_fallback():
    from scripts.review_cover import cover_markup

    report = {"cutoff": "2026-12-12", "filings_added": 1, "changes": 1, "verified_claims": 2,
              "verified_exhibits": 1, "published": True}
    run = {"as_of": "2026-12-14T10:30:00+00:00", "brief_written": False,
           "coverage": {"status": "partial", "confirmed_tickers": 1, "expected_tickers": 2},
           "changes": {"status": "unknown", "verified_count": 0}}
    html = cover_markup(report, nightly_run=run)
    assert "Dec 14 UTC" in html and "1/2 confirmed" in html and "Inconclusive" in html
    assert "nightly-state.json" in html and "sec-night-shift-receipt.json" not in html
    assert "No new brief recorded" in html
    assert "Replay" in cover_markup(report) and "Dec 12" in cover_markup(report)



def test_coverage_gaps_preserve_skipped_and_incomplete_sources():
    from nightdesk.run_report import SOURCE_LABELS

    filing, consensus, *_ = SOURCE_LABELS
    state = {"latest_run": {"coverage": {
        "status": "partial", "expected_tickers": 3, "sources": {
            filing: {"status": "attempted", "incomplete_ticker_count": 1},
            consensus: {"status": "skipped", "incomplete_ticker_count": 0},
        },
    }}}
    html = coverage_gaps(state)
    assert f"{SOURCE_LABELS[filing]} incomplete for 1 of 3 companies" in html
    assert f"{SOURCE_LABELS[consensus]} was skipped" in html
    assert "No promoted night shift" in coverage_gaps({})
