from datetime import datetime
from pathlib import Path

import pytest

from nightdesk.scenario_capture import encode, prepare


def test_capture_uses_only_sources_available_at_the_actual_cutoff():
    now = datetime.fromisoformat("2026-02-25T15:59:30-05:00")
    examples = Path(__file__).resolve().parents[1] / "examples"
    target = {
        "ticker": "NVDA", "quarter": "Q4 FY2026", "benchmark": "Nasdaq Composite",
        "scheduled_release": {"at": "2026-02-25T16:20:00-05:00", "url": "https://example.org/calendar"},
        "study_cohort": {
            "eps_basis": "issuer-adjusted-diluted",
            "eps_adjustment_policy": "excludes-stock-based-compensation",
            "estimate_method": "newsquawk-reported-consensus",
            "market_window": "regular-close-to-next-regular-close",
            "price_basis": "regular-close-split-adjusted",
        },
        "eps_reference": {"available": "2026-02-25T20:57:00Z", "value": "1.54",
                          "unit": "USD/share", "basis": "issuer-adjusted-diluted",
                          "url": "https://example.org/estimate", "locator": "Adjusted EPS consensus"},
        "adjusted_eps_result": "1.62",
    }
    history = [examples / "nvda-fy26q3.json", examples / "nvda-fy27q3.json"]
    packet = prepare(encode(target), history, now)
    scenario = packet["scenario"]
    assert scenario["cutoff"] == now.isoformat()
    assert scenario["scenarios"]["beat"]["n"] == 1
    assert b"adjusted_eps_result" not in encode(packet)
    with pytest.raises(ValueError, match="already started"):
        prepare(encode(target), [], datetime.fromisoformat("2026-02-25T16:20:00-05:00"))
    target["eps_reference"]["available"] = "2026-02-25T21:00:00Z"
    with pytest.raises(ValueError, match="not yet available"):
        prepare(encode(target), [], now)


def test_reconcile_keeps_the_sealed_reference_and_validates_the_timing(tmp_path):
    import hashlib
    import json
    from types import SimpleNamespace

    from nightdesk.scenario_capture import reconcile

    examples = Path(__file__).resolve().parents[1] / "examples"
    case = json.loads((examples / "nvda-fy26q4.json").read_bytes())
    actual_raw = encode(case)
    target = {
        "ticker": case["ticker"], "quarter": case["quarter"], "benchmark": case["benchmark"],
        "study_cohort": case["study_cohort"], "surprise_threshold_pct": "10",
        "scheduled_release": {"at": "2026-02-25T16:20:00-05:00", "url": "https://example.org/calendar"},
        "eps_reference": {
            "available": "2026-02-25T20:57:00Z", "value": "1.61", "unit": "USD/share",
            "basis": "issuer-adjusted-diluted", "url": "https://example.org/estimate",
            "locator": "Synthetic reference for timing test",
        },
    }
    now = datetime.fromisoformat("2026-02-25T15:59:30-05:00")
    packet = prepare(encode(target), [examples / "nvda-fy26q3.json"], now)
    digest = hashlib.sha256(encode(packet)).hexdigest()
    body = {
        "schema": 1, "packet": packet, "input_path": f"replays/scenario-inputs/{digest}.json",
        "proof": {"payload_sha256": digest, "observed_by_archil": "2026-02-25T20:59:32Z"},
    }
    seal_digest = hashlib.sha256(encode(body)).hexdigest()
    receipt = {**body, "archive_path": f"replays/scenario-seals/{seal_digest}.json"}
    files = {receipt["archive_path"]: encode(body), body["input_path"]: encode(packet)}
    disk = SimpleNamespace(get_object=files.__getitem__)
    from nightdesk.scenario_capture import read_seal

    assert read_seal(disk, seal_digest) == receipt
    result = reconcile(receipt, actual_raw, disk=disk)
    assert result["checked_on_archil"] is True
    assert result["sealed_eps_reference"]["value"] == "1.61"
    assert result["reported_adjusted_eps"]["value"] == "1.62"
    assert result["eps_surprise_usd_per_share"] == "0.01"
    assert float(result["eps_surprise_pct"]) == pytest.approx(0.621118)
    assert result["realized_scenario"] == "below_threshold"
    assert result["observed_equity_return_pct"] == "-5.46"
    assert result["interval_covered"] is None

    case_at_release = {**case, "observations": {key: value for key, value in case["observations"].items()
                                               if key not in {"after_close", "benchmark_after_close"}}}
    preview = reconcile(receipt, encode(case_at_release), disk=disk, release_only=True)
    assert preview["status"] == "market_not_evaluated"
    assert preview["reported_adjusted_eps"] == result["reported_adjusted_eps"]
    assert preview["realized_scenario"] == result["realized_scenario"]
    assert "interval_covered" not in preview and "observed_equity_return_pct" not in preview

    from scripts.restore_review_seals import reconcile_available

    name = "sample-pre-release-seal.json"
    outcomes = tmp_path / "cases"
    outcomes.mkdir()
    reconcile_available(tmp_path, {name: receipt}, outcomes, disk)
    outcome_path = tmp_path / "sample-pre-release-outcome.json"
    assert not outcome_path.exists()
    (outcomes / "nvda-fy26q4.json").write_bytes(actual_raw)
    reconcile_available(tmp_path, {name: receipt}, outcomes, disk)
    assert json.loads(outcome_path.read_bytes()) == result

    from scripts.replay_bundle import sealed_scenarios_section, verify_bundle_outcomes

    (tmp_path / name).write_bytes(encode(receipt))
    inputs = {("NVDA", case["quarter"]): actual_raw}
    verify_bundle_outcomes(tmp_path, inputs)
    with pytest.raises(ValueError, match="no matching seal and replay"):
        verify_bundle_outcomes(tmp_path, {})
    html = sealed_scenarios_section(tmp_path)
    assert "1.61 USD/share" in html
    assert "Reported EPS 1.62 USD/share. Surprise +0.01 USD/share versus the sealed reference (+0.62%)" in html
    assert "From 2026-02-25 close to 2026-02-26 close, stock -5.46%" in html
    assert "Relative to Nasdaq Composite" in html
    assert "Outcome: Below +10%" in html
    assert "Open the official release" in html
    assert "Stock return interval unavailable for the realized scenario." in html
    result["sealed_stock_range_pct"] = ["-6.00", "-4.00"]
    result["stock_interval_covered"] = True
    result["sealed_range_pp"] = ["-2.00", "+2.00"]
    result["interval_covered"] = False
    outcome_path.write_bytes(encode(result))
    with pytest.raises(ValueError, match="outcome differs"):
        verify_bundle_outcomes(tmp_path, inputs)
    html = sealed_scenarios_section(tmp_path)
    assert "Stock return was inside the sealed interval (-6.00 to -4.00 %)." in html
    assert "Relative return was outside the sealed interval (-2.00 to +2.00 percentage points)." in html

    from scripts.replay_bundle import create_manifest, verify_manifest

    registry = tmp_path / "registry.json"
    registry.write_bytes(encode({name: seal_digest}))
    create_manifest(tmp_path)
    verify_manifest(tmp_path, seal_registry=registry)
    registry.write_bytes(encode({name: "a" * 64}))
    create_manifest(tmp_path)
    with pytest.raises(ValueError, match="pinned registry"):
        verify_manifest(tmp_path, seal_registry=registry)
    packet["scenario"]["eps_reference"]["value"] = "1.99"
    (tmp_path / name).write_bytes(encode(receipt))
    create_manifest(tmp_path)
    with pytest.raises(ValueError, match="invalid scenario seal"):
        verify_manifest(tmp_path)
    packet["scenario"]["eps_reference"]["value"] = "1.61"

    case["sources"]["release"]["available"] = "2026-02-25T15:59:31-05:00"
    with pytest.raises(ValueError, match="before the actual release"):
        reconcile(receipt, encode(case))
    packet["scenario"]["eps_reference"]["value"] = "1.62"
    with pytest.raises(ValueError, match="hashes do not match"):
        reconcile(receipt, actual_raw)


def test_micron_has_opposite_moves_after_large_guidance_beats():
    examples = Path(__file__).resolve().parents[1] / "examples"
    target = (examples / "upcoming/mu-fy27q1.json").read_bytes()
    history = sorted(examples.glob("mu-fy??q?.json"))
    now = datetime.fromisoformat("2026-12-12T08:30:00-05:00")
    scenarios = prepare(target, history, now)["scenario"]["scenarios"]
    high = scenarios["at_least_threshold"]
    assert high["stock_directions"] == {"up": 2, "flat": 0, "down": 4}
    assert high["stock_range_pct"] is None
    assert scenarios["below_threshold"]["stock_n"] == 5

    from nightdesk.replay import replay
    from nightdesk.return_study import validate

    study = validate([replay(case_path) for case_path in history])
    latest = study["folds"][-1]
    assert study["paired_folds"] == study["stock_return_comparison"]["paired_folds"] == 4
    assert latest["quarter"] == "Q4 FY2026"
    assert latest["scenarios"]["beat"]["stock_n"] == 11
    assert latest["scenarios"]["beat"]["stock_range_pct"] is not None