from scripts.review_nightly import nightly_status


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
