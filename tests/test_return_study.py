from datetime import datetime, timedelta, timezone

from nightdesk.return_study import matched_intervals, validate


def case(i, *, delayed=False):
    cutoff = datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(days=9 * i)
    known = cutoff + timedelta(days=180 if delayed else 1)
    return {
        "ticker": "TEST", "quarter": f"event-{i}", "benchmark": "Index",
        "study_cohort": {"eps_basis": "adjusted", "eps_adjustment_policy": "includes-stock-based-compensation",
                         "estimate_method": "fixed",
                         "market_window": "next-close", "price_basis": "split-adjusted"},
        "cutoff": cutoff.isoformat(), "input_sha256": f"case-{i}",
        "metrics": {"adjusted_eps_vs_estimate_pct": str(1 if i % 2 else -1),
                    "return_vs_benchmark_pp": str(3 if i % 2 else -3)},
        "observations": {
            "adjusted_eps": {"available": known.isoformat(), "value": "3" if i % 2 else "1"},
            "adjusted_eps_reference": {"available": cutoff.isoformat(), "value": "2",
                                       "unit": "USD/share", "url": "https://example.com/eps-reference"},
            "after_close": {"available": known.isoformat()},
            "benchmark_after_close": {"available": known.isoformat()},
        },
    }


def test_walk_forward_scores_only_paired_folds_and_excludes_late_results():
    rows = [case(i, delayed=i == 0) for i in range(20)]
    study = validate(list(reversed(rows)))
    first, last = study["folds"][0], study["folds"][-1]
    assert first["baseline"]["range_pp"] is None
    assert first["scenarios"]["beat"]["range_pp"] is None
    assert "case-0" not in last["training_inputs"]
    assert "case-19" not in last["training_inputs"]
    assert last["scenarios"]["beat"]["range_pp"] == ["3", "3"]
    _, baseline, conditional = matched_intervals(last)
    assert baseline != conditional
    assert study["paired_folds"] > 0
    assert study["scores"]["conditional"]["mean_absolute_error_pp"] == "0"


def test_walk_forward_does_not_train_on_unmatched_cohorts():
    rows = [case(i) for i in range(12)]
    rows[0]["study_cohort"]["estimate_method"] = "market-consensus"
    rows[1]["study_cohort"]["market_window"] = "open-to-close"
    del rows[2]["study_cohort"]["price_basis"]
    study = validate(rows)
    last = study["folds"][-1]
    assert study["eligible_cases"] == 11
    assert last["training_inputs"] == [f"case-{i}" for i in range(3, 11)]
    assert last["baseline"]["n"] == 8


def test_pre_release_scenarios_require_no_target_outcome():
    from nightdesk.return_study import scenario_preview

    rows = [case(i) for i in range(20)]
    target = rows[-1]
    setup = {**target, "as_of": target["cutoff"], "metrics": {},
             "observations": {"adjusted_eps_reference": target["observations"]["adjusted_eps_reference"]}}
    result = scenario_preview(setup, rows)
    assert "case-19" not in result["training_inputs"]
    assert "observed_return_pp" not in result
    assert result["scenarios"]["beat"]["range_pp"] == ["3", "3"]
    assert result["scenarios"]["meet_or_miss"]["range_pp"] == ["-3", "-3"]


def test_pooled_baseline_uses_identical_folds_and_excludes_late_peer_data():
    own = [case(i) for i in range(20)]
    peers = [
        {**case(i), "ticker": ticker, "input_sha256": f"{ticker}-{i}"}
        for ticker in ("PEER1", "PEER2") for i in range(5)
    ]
    late = {**case(1, delayed=True), "ticker": "LATE", "input_sha256": "late"}
    output = validate([*own, *peers, late])
    last = output["folds"][-1]
    assert last["pooled_baseline"]["n"] == 10
    assert last["pooled_baseline"]["issuers"] == ["PEER1", "PEER2"]
    assert "late" not in last["pooled_training_inputs"]
    assert not any(key.startswith("case-") for key in last["pooled_training_inputs"])
    comparison = output["pooled_comparison"]
    assert comparison["paired_folds"] > 0
    assert set(comparison["scores"]) == {"baseline", "conditional", "pooled_baseline"}


def test_return_study_explains_both_input_and_cutoff_exclusions():
    missing = case(0)
    del missing["observations"]["adjusted_eps_reference"]
    del missing["metrics"]["adjusted_eps_vs_estimate_pct"]
    late, target = case(1, delayed=True), case(2)
    result = validate([missing, late, target])
    assert result["excluded_input_cases"][0]["reasons"] == ["missing_pre_release_eps_reference"]
    assert result["folds"][-1]["excluded_candidate_counts"]["outcome_unknown_at_cutoff"] == 1
    assert result["folds"][-1]["excluded_candidate_counts"]["target_event"] == 1


def test_real_nvidia_scenarios_use_shared_newsquawk_method():
    from pathlib import Path

    from nightdesk.replay import phases, replay
    from nightdesk.return_study import scenario_preview

    examples = Path(__file__).resolve().parents[1] / "examples"
    q2 = replay(examples / "nvda-fy27q2.json")
    q3 = phases((examples / "nvda-fy27q3.json").read_bytes())[0]
    q4 = replay(examples / "nvda-fy26q4.json")
    previous_q2 = replay(examples / "nvda-fy26q2.json")
    previous_q3 = replay(examples / "nvda-fy26q3.json")
    q4_setup = phases((examples / "nvda-fy26q4.json").read_bytes())[0]
    peer = replay(examples / "amd-fy25q3.json")
    second_peer = replay(examples / "avgo-fy25q3.json")
    previous_scenario = scenario_preview(q4_setup, [previous_q2, peer, second_peer, previous_q3])
    assert previous_scenario["pooled_baseline"]["issuers"] == ["AMD", "AVGO"]
    assert previous_scenario["pooled_baseline"]["n"] == 2
    assert previous_scenario["pooled_baseline"]["range_pp"] is None
    assert previous_scenario["scenarios"]["beat"]["n"] == 2
    result = scenario_preview(q3, [previous_q2, previous_q3, q4, replay(examples / "nvda-fy27q1.json"), q2])
    assert result["excluded_candidate_counts"]["different_eps_adjustment_policy"] == 3
    assert result["eps_reference"]["value"] == "2.47"
    assert result["baseline"]["n"] == 2 and result["scenarios"]["beat"]["n"] == 2
    assert result["scenarios"]["beat"]["range_pp"] is None
    assert result["scenarios"]["beat"]["stock_directions"] == {"up": 1, "flat": 0, "down": 1}
    assert result["scenarios"]["beat"]["relative_directions"] == {"up": 1, "flat": 0, "down": 1}


def test_walk_forward_excludes_old_and_undocumented_eps_adjustment_policies():
    old, undocumented, comparable, target = [case(i) for i in range(4)]
    old["study_cohort"]["eps_adjustment_policy"] = "excludes-stock-based-compensation"
    del undocumented["study_cohort"]["eps_adjustment_policy"]

    result = validate([old, undocumented, comparable, target])
    last = result["folds"][-1]
    assert last["training_inputs"] == ["case-2"]
    assert last["excluded_candidate_counts"]["different_eps_adjustment_policy"] == 1
    assert result["excluded_input_cases"][0]["reasons"] == ["missing_comparability_metadata"]


def test_scenario_page_explains_policy_and_timing_exclusions():
    from nightdesk.replay_site import render_scenarios
    from nightdesk.return_study import scenario_preview

    old, late, target = case(0), case(1, delayed=True), case(2)
    old["study_cohort"]["eps_adjustment_policy"] = "excludes-stock-based-compensation"
    snapshot = {**target, "as_of": target["cutoff"]}
    html = render_scenarios(scenario_preview(snapshot, [old, late]))
    assert "Different EPS adjustment policy: 1" in html
    assert "Outcome unavailable at the cutoff: 1" in html
    assert "Different benchmark:" not in html


def test_walk_forward_scores_at_precision_of_source_closes():
    rows = [case(i) for i in range(17)]
    for row in rows[:-1]:
        row["metrics"]["return_vs_benchmark_unrounded_pp"] = "3.0001"
        row["metrics"]["return_vs_benchmark_pp"] = "3.00"
    rows[-1]["metrics"]["return_vs_benchmark_unrounded_pp"] = "3.0002"
    rows[-1]["metrics"]["return_vs_benchmark_pp"] = "3.00"

    result = validate(rows)
    assert result["paired_folds"] == 1
    assert result["scores"]["conditional"]["interval_hits"] == 0
    assert result["scores"]["conditional"]["mean_absolute_error_pp"] == "0.0001"


def test_interval_score_penalizes_misses_and_reports_availability():
    from nightdesk.return_study import score_folds

    folds = [
        {"baseline": {"range_pp": ["-1", "1"], "median_pp": "0"}, "observed_return_pp": str(actual)}
        for actual in (1, -2, 3)
    ]
    score = score_folds(folds, ("baseline",))["baseline"]
    assert score["interval_hits"] == 1
    assert score["mean_width_pp"] == "2"
    assert score["mean_interval_score_pp"] == "6"
    assert score_folds([], ("baseline",))["baseline"]["mean_interval_score_pp"] is None

    result = validate([case(i) for i in range(17)])
    assert result["available_folds"] == {"baseline": 9, "conditional": 1, "pooled_baseline": 0}
    assert result["paired_folds"] == 1


def test_threshold_uses_exact_surprise_before_rounding():
    from nightdesk.return_study import scenario_preview

    exact, below, target = case(0), case(1), case(2)
    exact["observations"]["adjusted_eps"]["value"] = "2.20"
    below["observations"]["adjusted_eps"]["value"] = "2.19999"
    setup = {**target, "as_of": target["cutoff"]}
    preview = scenario_preview(setup, [exact, below], threshold_pct="10")
    assert preview["surprise_threshold_pct"] == "10"
    assert {k: v["n"] for k, v in preview["scenarios"].items()} == {
        "at_least_threshold": 1, "below_threshold": 1,
    }
    validation = validate([exact, below, target], threshold_pct="10")
    assert [f["realized_scenario"] for f in validation["folds"][:2]] == [
        "at_least_threshold", "below_threshold",
    ]


def test_stock_and_benchmark_relative_ranges_are_scored_separately():
    rows = [case(i) for i in range(17)]
    for row in rows:
        row["metrics"]["stock_return_unrounded_pct"] = "4.9999"
        row["metrics"]["close_to_close_return_pct"] = "5.00"
    rows[-1]["metrics"]["stock_return_unrounded_pct"] = "5.0001"
    result = validate(rows)
    last = result["folds"][-1]
    assert last["scenarios"]["meet_or_miss"]["range_pp"] == ["-3", "-3"]
    assert last["scenarios"]["meet_or_miss"]["stock_range_pct"] == ["4.9999", "4.9999"]
    assert result["scores"]["conditional"]["interval_hits"] == 1
    assert result["stock_return_comparison"]["scores"]["conditional"]["interval_hits"] == 0
    del rows[0]["metrics"]["stock_return_unrounded_pct"]
    del rows[0]["metrics"]["close_to_close_return_pct"]
    result = validate(rows)
    assert result["paired_folds"] == 1
    assert result["stock_return_comparison"]["paired_folds"] == 0


def test_direction_counts_use_exact_zero_and_keep_small_signed_moves():
    from decimal import Decimal

    from nightdesk.return_study import direction_counts

    values = [Decimal(value) for value in ("0", "-0.00001", "0.00001")]
    assert direction_counts(values) == {"up": 1, "flat": 1, "down": 1}

def test_loss_and_breakeven_references_support_directional_but_not_percentage_buckets():
    import pytest

    from nightdesk.return_study import scenario_preview

    rows = [case(i) for i in range(12)]
    for row, reference in zip(rows[:2], ("-2", "0"), strict=True):
        row["observations"]["adjusted_eps_reference"]["value"] = reference
        del row["metrics"]["adjusted_eps_vs_estimate_pct"]
    direction = validate(rows)
    assert direction["eligible_cases"] == 12
    assert [fold["realized_scenario"] for fold in direction["folds"][:2]] == ["beat", "beat"]
    percent = validate(rows, threshold_pct=10)
    assert percent["eligible_cases"] == 10
    assert [row["reasons"] for row in percent["excluded_input_cases"]] == [
        ["nonpositive_eps_reference_for_percentage_threshold"],
        ["nonpositive_eps_reference_for_percentage_threshold"],
    ]
    assert "case-0" in direction["folds"][-1]["training_inputs"]
    assert "case-0" not in percent["folds"][-1]["training_inputs"]
    setup = {**rows[0], "as_of": rows[0]["cutoff"]}
    assert scenario_preview(setup, [])["eps_reference"]["value"] == "-2"
    with pytest.raises(ValueError, match="positive EPS reference"):
        scenario_preview(setup, [], threshold_pct=10)

def test_micron_loss_guidance_is_comparable_only_in_the_directional_study():
    from pathlib import Path
    from nightdesk.replay import replay

    examples = Path(__file__).resolve().parents[1] / "examples"
    result = replay(examples / "mu-fy24q2.json")
    assert result["observations"]["adjusted_eps_reference"]["value"] == "-0.28"
    assert result["observations"]["adjusted_eps"]["value"] == "0.42"
    assert result["metrics"]["close_to_close_return_pct"] == "14.13"
    assert validate([result])["folds"][0]["realized_scenario"] == "beat"
    assert validate([result], threshold_pct=10)["eligible_cases"] == 0
    loss = replay(examples / "mu-fy24q1.json")
    assert loss["observations"]["adjusted_eps"]["value"] == "-0.95"
    assert loss["observations"]["adjusted_eps_reference"]["value"] == "-1.07"
    assert validate([loss])["folds"][0]["realized_scenario"] == "beat"
    assert validate([loss], threshold_pct=10)["eligible_cases"] == 0


def test_score_sensitivity_removes_every_event_of_an_issuer_together():
    from decimal import Decimal

    from nightdesk.return_study import paired_score_sensitivity

    def fold(ticker, width):
        return {"ticker": ticker, "observed_return_pp": "0", "realized_scenario": "beat",
                "baseline": {"range_pp": ["0", "3"], "median_pp": "0"},
                "scenarios": {"beat": {"range_pp": ["0", width], "median_pp": "0"}}}

    micron = [fold("MU", "4"), fold("MU", "5")]
    assert paired_score_sensitivity(micron, omit_issuer=True) is None
    result = paired_score_sensitivity([*micron, fold("AMD", "2")], omit_issuer=True)
    assert result == {"conditional_lower": 1, "baseline_lower": 1, "tied": 0,
                      "minimum_delta": Decimal("-1"), "maximum_delta": Decimal("1.5"),
                      "remaining": {"MU": {"events": 1, "delta": Decimal("-1")},
                                    "AMD": {"events": 2, "delta": Decimal("1.5")}}}

def test_peer_re_fit_requires_two_issuers_for_each_return_measure():
    from nightdesk.return_study import peer_issuer_sensitivity

    rows = {}
    for issuer, count in (("AMD", 5), ("AVGO", 4), ("NVDA", 2)):
        for number in range(count):
            rows[f"{issuer}-{number}"] = {
                "ticker": issuer, "observed_return_pp": str(number),
                "observed_stock_return_pct": str(number) if issuer != "AVGO" else None,
            }
    fits = peer_issuer_sensitivity({"pooled_training_inputs": list(rows)}, rows)
    nvda_omitted = next(row for row in fits if row["excluded_issuer"] == "NVDA")
    assert nvda_omitted["n"] == 9 and nvda_omitted["range_pp"] == ["1", "3"]
    assert nvda_omitted["stock_issuers"] == ["AMD"]
    assert nvda_omitted["stock_range_pct"] is None
    assert all(row["range_pp"] is None for row in fits if row["excluded_issuer"] != "NVDA")
