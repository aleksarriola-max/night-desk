"""Walk-forward evaluation of conditional post-earnings return ranges."""
from decimal import Decimal
from statistics import median, quantiles

from .replay import timestamp


MIN_HISTORY = 8
MIN_POOLED_ISSUERS = 2
COHORT_KEYS = ("eps_basis", "estimate_method", "market_window", "price_basis")


def comparison_cohort(result):
    cohort = result.get("study_cohort") or {}
    if not result.get("benchmark") or any(not cohort.get(key) for key in COHORT_KEYS):
        return None
    return {key: cohort[key] for key in COHORT_KEYS}


def event(result):
    metrics = result["metrics"]
    if not {"adjusted_eps_vs_estimate_pct", "return_vs_benchmark_pp"} <= metrics.keys():
        return None
    cohort = comparison_cohort(result)
    if cohort is None:
        return None
    rows = result["observations"]
    actual = Decimal(rows["adjusted_eps"]["value"])
    reference = Decimal(rows["adjusted_eps_reference"]["value"])
    return {
        "ticker": result["ticker"],
        "quarter": result["quarter"],
        "cutoff": timestamp(result["cutoff"]),
        "known": max(timestamp(rows[key]["available"]) for key in
                     ("adjusted_eps", "after_close", "benchmark_after_close")),
        "benchmark": result.get("benchmark"),
        "cohort": cohort,
        "beat": actual > reference,
        "return": Decimal(metrics["return_vs_benchmark_pp"]),
        "sha256": result["input_sha256"],
    }


def summarize(values):
    if len(values) < MIN_HISTORY:
        return {"n": len(values), "range_pp": None, "median_pp": None}
    quartiles = quantiles(values, n=4, method="inclusive")
    return {"n": len(values), "range_pp": [str(quartiles[0]), str(quartiles[2])],
            "median_pp": str(median(values))}


def eligible_events(results):
    events = [e for result in results if (e := event(result)) is not None]
    ids = {(e["ticker"], e["quarter"]) for e in events}
    if len(ids) != len(events):
        raise ValueError("Provide one version per issuer and quarter")
    return events


def ranges_before(events, ticker, quarter, benchmark, cohort, cutoff):
    comparable = [e for e in events if e["benchmark"] == benchmark
                  and e["cohort"] == cohort and e["known"] < cutoff]
    history = [e for e in comparable if e["ticker"] == ticker and e["quarter"] != quarter]
    peers = [e for e in comparable if e["ticker"] != ticker]
    peer_issuers = sorted({e["ticker"] for e in peers})
    pooled = summarize([e["return"] for e in peers]) if len(peer_issuers) >= MIN_POOLED_ISSUERS else {
        "n": len(peers), "range_pp": None, "median_pp": None,
    }
    return {
        "training_inputs": [e["sha256"] for e in sorted(history, key=lambda e: e["cutoff"])],
        "pooled_training_inputs": [e["sha256"] for e in sorted(peers, key=lambda e: (e["cutoff"], e["ticker"]))],
        "pooled_baseline": {**pooled, "issuers": peer_issuers},
        "baseline": summarize([e["return"] for e in history]),
        "scenarios": {
            "beat": summarize([e["return"] for e in history if e["beat"]]),
            "meet_or_miss": summarize([e["return"] for e in history if not e["beat"]]),
        },
    }


def scenario_preview(setup, results):
    cutoff = timestamp(setup["cutoff"])
    if timestamp(setup["as_of"]) != cutoff:
        raise ValueError("Scenario input must be the cutoff-stage snapshot")
    cohort = comparison_cohort(setup)
    reference = setup["observations"].get("adjusted_eps_reference")
    if cohort is None or reference is None:
        raise ValueError("A comparable estimate available by the cutoff is required")
    return {
        "ticker": setup["ticker"], "quarter": setup["quarter"],
        "cutoff": cutoff.isoformat(), "target_input_sha256": setup["input_sha256"],
        "benchmark": setup["benchmark"], "study_cohort": cohort,
        "eps_reference": reference, "minimum_comparables": MIN_HISTORY,
        "nominal_interval_pct": 50,
        **ranges_before(eligible_events(results), setup["ticker"], setup["quarter"],
                        setup["benchmark"], cohort, cutoff),
    }


def validate(results):
    events = eligible_events(results)
    folds = []
    for current in sorted(events, key=lambda row: (row["cutoff"], row["ticker"])):
        ranges = ranges_before(events, current["ticker"], current["quarter"],
                               current["benchmark"], current["cohort"], current["cutoff"])
        actual = current["return"]
        realized = "beat" if current["beat"] else "meet_or_miss"
        fold = {
            "ticker": current["ticker"], "quarter": current["quarter"],
            "cutoff": current["cutoff"].isoformat(), "input_sha256": current["sha256"],
            "benchmark": current["benchmark"], "study_cohort": current["cohort"],
            **ranges,
            "realized_scenario": realized, "observed_return_pp": str(actual),
        }
        folds.append(fold)

    paired = [f for f in folds if f["baseline"]["range_pp"] is not None
              and f["scenarios"][f["realized_scenario"]]["range_pp"] is not None]
    pooled_folds = [f for f in paired if f["pooled_baseline"]["range_pp"] is not None]
    return {"input_cases": len(results), "eligible_cases": len(events),
            "minimum_comparables": MIN_HISTORY, "paired_folds": len(paired),
            "nominal_interval_pct": 50, "scores": score_folds(paired, ("baseline", "conditional")),
            "pooled_comparison": {
                "paired_folds": len(pooled_folds),
                "minimum_peer_issuers": MIN_POOLED_ISSUERS,
                "scores": score_folds(pooled_folds, ("baseline", "conditional", "pooled_baseline")),
            },
            "folds": folds}


def score_folds(paired, models):
    scores = {}
    for model in models:
        hits, widths, errors = 0, [], []
        for fold in paired:
            sample = fold["scenarios"][fold["realized_scenario"]] if model == "conditional" else fold[model]
            lo, hi = map(Decimal, sample["range_pp"])
            actual = Decimal(fold["observed_return_pp"])
            hits += lo <= actual <= hi
            widths.append(hi - lo)
            errors.append(abs(actual - Decimal(sample["median_pp"])))
        scores[model] = {
            "interval_hits": hits,
            "interval_coverage_pct": round(100 * hits / len(paired), 2) if paired else None,
            "mean_width_pp": str(sum(widths) / len(paired)) if paired else None,
            "mean_absolute_error_pp": str(sum(errors) / len(paired)) if paired else None,
        }
    return scores
