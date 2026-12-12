from datetime import datetime, timedelta, timezone

from nightdesk.return_study import validate


def case(i, *, delayed=False):
    cutoff = datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(days=9 * i)
    known = cutoff + timedelta(days=180 if delayed else 1)
    return {
        "ticker": "TEST", "quarter": f"event-{i}", "benchmark": "Index",
        "cutoff": cutoff.isoformat(), "input_sha256": f"case-{i}",
        "metrics": {"adjusted_eps_vs_estimate_pct": str(1 if i % 2 else -1),
                    "return_vs_benchmark_pp": str(3 if i % 2 else -3)},
        "observations": {key: {"available": known.isoformat()} for key in
                         ("adjusted_eps", "after_close", "benchmark_after_close")},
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
    assert study["paired_folds"] > 0
    assert study["scores"]["conditional"]["mean_absolute_error_pp"] == "0"
