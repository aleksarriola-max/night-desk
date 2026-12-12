"""Walk-forward evaluation of conditional post-earnings return ranges."""
from decimal import Decimal
from statistics import median, quantiles

from .replay import timestamp


MIN_HISTORY = 8


def event(result):
    metrics = result["metrics"]
    if not {"adjusted_eps_vs_estimate_pct", "return_vs_benchmark_pp"} <= metrics.keys():
        return None
    rows = result["observations"]
    return {
        "ticker": result["ticker"],
        "quarter": result["quarter"],
        "cutoff": timestamp(result["cutoff"]),
        "known": max(timestamp(rows[key]["available"]) for key in
                     ("adjusted_eps", "after_close", "benchmark_after_close")),
        "benchmark": result.get("benchmark"),
        "beat": Decimal(metrics["adjusted_eps_vs_estimate_pct"]) > 0,
        "return": Decimal(metrics["return_vs_benchmark_pp"]),
        "sha256": result["input_sha256"],
    }


def summarize(values):
    if len(values) < MIN_HISTORY:
        return {"n": len(values), "range_pp": None, "median_pp": None}
    quartiles = quantiles(values, n=4, method="inclusive")
    return {"n": len(values), "range_pp": [str(quartiles[0]), str(quartiles[2])],
            "median_pp": str(median(values))}


def validate(results):
    events = [e for result in results if (e := event(result)) is not None]
    ids = {(e["ticker"], e["quarter"]) for e in events}
    if len(ids) != len(events):
        raise ValueError("Provide one version per issuer and quarter")
    folds = []
    for current in sorted(events, key=lambda row: (row["cutoff"], row["ticker"])):
        history = [e for e in events if e["ticker"] == current["ticker"]
                   and e["benchmark"] == current["benchmark"]
                   and e["known"] < current["cutoff"]]
        baseline = summarize([e["return"] for e in history])
        scenarios = {
            "beat": summarize([e["return"] for e in history if e["beat"]]),
            "meet_or_miss": summarize([e["return"] for e in history if not e["beat"]]),
        }
        actual = current["return"]
        realized = "beat" if current["beat"] else "meet_or_miss"
        fold = {
            "ticker": current["ticker"], "quarter": current["quarter"],
            "cutoff": current["cutoff"].isoformat(), "input_sha256": current["sha256"],
            "training_inputs": [e["sha256"] for e in sorted(history, key=lambda e: e["cutoff"])],
            "baseline": baseline, "scenarios": scenarios,
            "realized_scenario": realized, "observed_return_pp": str(actual),
        }
        folds.append(fold)

    paired = [f for f in folds if f["baseline"]["range_pp"] is not None
              and f["scenarios"][f["realized_scenario"]]["range_pp"] is not None]
    scores = {}
    for model in ("baseline", "conditional"):
        hits, widths, errors = 0, [], []
        for fold in paired:
            sample = fold["baseline"] if model == "baseline" else fold["scenarios"][fold["realized_scenario"]]
            lo, hi = map(Decimal, sample["range_pp"])
            actual = Decimal(fold["observed_return_pp"])
            hits += lo <= actual <= hi
            widths.append(hi - lo)
            errors.append(abs(actual - Decimal(sample["median_pp"])))
        scores[model] = {
            "interval_hits": hits,
            "mean_width_pp": str(sum(widths) / len(paired)) if paired else None,
            "mean_absolute_error_pp": str(sum(errors) / len(paired)) if paired else None,
        }
    return {"input_cases": len(results), "eligible_cases": len(events),
            "minimum_comparables": MIN_HISTORY, "paired_folds": len(paired),
            "nominal_interval_pct": 50, "scores": scores, "folds": folds}
