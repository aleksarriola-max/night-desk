import json

from scripts.review_micron import micron_outcome
from nightdesk.micron_forks import SEAL_FILE


def test_micron_outcome_moves_from_pending_release_to_verified_market(tmp_path):
    stem = SEAL_FILE.removesuffix("-seal.json")
    empty = micron_outcome(tmp_path, SEAL_FILE)
    assert "No verified release" in empty and 'data-micron-state="awaiting-release"' in empty
    assert "Verified market scoring receipt" not in empty

    # Synthetic presentation data. Reconciliation and receipt verification run in build CI.
    result = {
        "reported_adjusted_eps": {"value": "39.15"}, "eps_surprise_usd_per_share": "1.00",
        "eps_surprise_pct": "2.62", "realized_scenario": "beat",
        "actual_release": {"available": "2026-12-17T16:17:00-05:00"},
    }
    (tmp_path / f"{stem}-release-receipt.json").write_text(json.dumps(result), encoding="utf-8")
    release = micron_outcome(tmp_path, SEAL_FILE)
    assert "Above guidance" in release and "$39.15" in release
    assert "Return scoring is pending" in release and 'data-micron-state="awaiting-close"' in release
    assert f'href="{stem}-release-receipt.json">Verified release receipt</a>' in release
    assert "Verified market scoring receipt" not in release
    result.update(observed_equity_return_unrounded_pct="-1.49", observed_relative_return_pp="-1.77",
                  market_window={"before_close": "2026-12-17", "after_close": "2026-12-18"},
                  benchmark="Nasdaq", sealed_stock_range_pct=["-5.45", "12.17"], stock_interval_covered=True,
                  sealed_range_pp=["0.00", "2.00"], interval_covered=False)
    (tmp_path / f"{stem}-market-receipt.json").write_text(json.dumps(result), encoding="utf-8")
    (tmp_path / "sealed-release-evidence.html").write_text("<p>Archived fixture</p>", encoding="utf-8")
    completed = micron_outcome(tmp_path, SEAL_FILE)
    assert 'data-micron-state="scored"' in completed
    assert f'href="{stem}-release-receipt.json">Verified release receipt</a>' in completed
    assert f'href="{stem}-market-receipt.json">Verified market scoring receipt</a>' in completed
    assert 'href="sealed-release-evidence.html">Archived SEC exhibit</a>' in completed
    assert "-1.49%" in completed and "-1.77 pp" in completed
    assert "Stock return was inside the sealed interval (-5.45 to +12.17 %)." in completed
    assert "Nasdaq-relative return was outside the sealed interval (+0.00 to +2.00 percentage points)." in completed
    assert "Return scoring is pending" not in completed
