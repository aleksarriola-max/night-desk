"""Walk-forward evaluation of conditional post-earnings return ranges."""
from decimal import Decimal
from statistics import median, quantiles

from .replay import timestamp


NOMINAL_INTERVAL_PCT = 50
MIN_HISTORY = 8
MIN_POOLED_ISSUERS = 2
SURPRISE_THRESHOLDS = (5, 10, 20)
COHORT_KEYS = ("eps_basis", "eps_adjustment_policy", "estimate_method", "market_window", "price_basis")


def surprise_threshold(value):
    if value is None:
        return None
    threshold = Decimal(value)
    if not threshold.is_finite() or threshold <= 0:
        raise ValueError("EPS surprise threshold must be a positive finite percentage")
    return threshold


def scenario_bucket(actual, reference, threshold):
    if threshold is None:
        return "beat" if actual > reference else "meet_or_miss"
    if reference <= 0:
        raise ValueError("A percentage surprise requires a positive EPS reference")
    return "at_least_threshold" if (actual - reference) * 100 >= reference * threshold else "below_threshold"


def comparison_cohort(result):
    cohort = result.get("study_cohort") or {}
    if not result.get("benchmark") or any(not cohort.get(key) for key in COHORT_KEYS):
        return None
    return {key: cohort[key] for key in COHORT_KEYS}


def event(result):
    rows = result["observations"]
    cohort = comparison_cohort(result)
    metrics = result["metrics"]
    reasons = []
    reference_row = rows.get("study_eps_reference") or rows.get("adjusted_eps_reference")
    comparison = "adjusted_eps_vs_study_reference_pct" if "study_eps_reference" in rows else "adjusted_eps_vs_estimate_pct"
    if reference_row is None:
        reasons.append("missing_pre_release_eps_reference")
    elif "adjusted_eps" not in rows or (
        Decimal(reference_row["value"]) > 0 and comparison not in metrics
    ):
        reasons.append("unavailable_adjusted_eps_comparison")
    if "return_vs_benchmark_pp" not in metrics:
        reasons.append("unavailable_relative_return")
    if cohort is None:
        reasons.append("missing_comparability_metadata")
    if reasons:
        return None, reasons
    actual = Decimal(rows["adjusted_eps"]["value"])
    reference = Decimal(reference_row["value"])
    stock = metrics.get("stock_return_unrounded_pct", metrics.get("close_to_close_return_pct"))
    return {
        "ticker": result["ticker"],
        "quarter": result["quarter"],
        "cutoff": timestamp(result["cutoff"]),
        "known": max(timestamp(rows[key]["available"]) for key in
                     ("adjusted_eps", "after_close", "benchmark_after_close")),
        "benchmark": result.get("benchmark"),
        "cohort": cohort,
        "actual_eps": actual, "reference_eps": reference,
        "return": Decimal(metrics.get("return_vs_benchmark_unrounded_pp", metrics["return_vs_benchmark_pp"])),
        "stock_return": Decimal(stock) if stock is not None else None,
        "sha256": result["input_sha256"],
    }, []


def summarize(values, available=True):
    if not available or len(values) < MIN_HISTORY:
        return {"n": len(values), "range_pp": None, "median_pp": None}
    quartiles = quantiles(values, n=4, method="inclusive")
    return {"n": len(values), "range_pp": [str(quartiles[0]), str(quartiles[2])],
            "median_pp": str(median(values))}


def direction_counts(values):
    up = sum(value > 0 for value in values)
    down = sum(value < 0 for value in values)
    return {"up": up, "flat": len(values) - up - down, "down": down}


def summarize_returns(records, minimum_issuers=1):
    stocks = [record for record in records if record["stock_return"] is not None]
    relative_returns = [record["return"] for record in records]
    stock_returns = [record["stock_return"] for record in stocks]
    relative = summarize(relative_returns, len({record["ticker"] for record in records}) >= minimum_issuers)
    equity = summarize(stock_returns, len({record["ticker"] for record in stocks}) >= minimum_issuers)
    return {**relative, "relative_directions": direction_counts(relative_returns),
            "stock_n": equity["n"], "stock_range_pct": equity["range_pp"],
            "stock_median_pct": equity["median_pp"], "stock_directions": direction_counts(stock_returns)}


def peer_issuer_sensitivity(fold, historical_folds):
    """Re-fit a peer range after removing each issuer from the original training set."""
    records = []
    for digest in fold["pooled_training_inputs"]:
        source = historical_folds[digest]
        stock = source["observed_stock_return_pct"]
        records.append({
            "ticker": source["ticker"], "return": Decimal(source["observed_return_pp"]),
            "stock_return": Decimal(stock) if stock is not None else None,
        })
    scenarios = []
    for issuer in sorted({record["ticker"] for record in records}):
        remaining = [record for record in records if record["ticker"] != issuer]
        scenarios.append({
            "excluded_issuer": issuer, "issuers": sorted({record["ticker"] for record in remaining}),
            "stock_issuers": sorted({record["ticker"] for record in remaining if record["stock_return"] is not None}),
            **summarize_returns(remaining, minimum_issuers=MIN_POOLED_ISSUERS),
        })
    return scenarios


def eligible_events(results, *, threshold=None):
    events, excluded, ids = [], [], set()
    for result in results:
        identity = (result["ticker"], result["quarter"])
        if identity in ids:
            raise ValueError("Provide one version per issuer and quarter")
        ids.add(identity)
        captured, reasons = event(result)
        if captured is not None and threshold is not None and captured["reference_eps"] <= 0:
            captured = None
            reasons = ["nonpositive_eps_reference_for_percentage_threshold"]
        if captured is not None:
            events.append(captured)
        else:
            excluded.append({
                "ticker": result["ticker"], "quarter": result["quarter"],
                "input_sha256": result["input_sha256"], "reasons": reasons,
            })
    return events, excluded


def ranges_before(events, ticker, quarter, benchmark, cohort, cutoff, threshold=None):
    comparable = []
    excluded_counts = {"target_event": 0, "different_benchmark": 0,
                       "different_eps_adjustment_policy": 0, "different_comparability_metadata": 0,
                       "outcome_unknown_at_cutoff": 0}
    for record in events:
        if record["ticker"] == ticker and record["quarter"] == quarter:
            excluded_counts["target_event"] += 1
        elif record["benchmark"] != benchmark:
            excluded_counts["different_benchmark"] += 1
        elif record["cohort"]["eps_adjustment_policy"] != cohort["eps_adjustment_policy"]:
            excluded_counts["different_eps_adjustment_policy"] += 1
        elif record["cohort"] != cohort:
            excluded_counts["different_comparability_metadata"] += 1
        elif record["known"] >= cutoff:
            excluded_counts["outcome_unknown_at_cutoff"] += 1
        else:
            comparable.append(record)
    history = [e for e in comparable if e["ticker"] == ticker and e["quarter"] != quarter]
    peers = [e for e in comparable if e["ticker"] != ticker]
    peer_issuers = sorted({e["ticker"] for e in peers})
    pooled = summarize_returns(peers, minimum_issuers=MIN_POOLED_ISSUERS)
    keys = ("beat", "meet_or_miss") if threshold is None else ("at_least_threshold", "below_threshold")
    buckets = {key: [] for key in keys}
    for record in history:
        bucket = scenario_bucket(record["actual_eps"], record["reference_eps"], threshold)
        buckets[bucket].append(record)
    return {
        "excluded_candidate_counts": excluded_counts,
        "training_inputs": [e["sha256"] for e in sorted(history, key=lambda e: e["cutoff"])],
        "pooled_training_inputs": [e["sha256"] for e in sorted(peers, key=lambda e: (e["cutoff"], e["ticker"]))],
        "pooled_baseline": {**pooled, "issuers": peer_issuers},
        "baseline": summarize_returns(history),
        "scenarios": {key: summarize_returns(values) for key, values in buckets.items()},
    }


def scenario_preview(setup, results, *, threshold_pct=None):
    threshold = surprise_threshold(threshold_pct)
    cutoff = timestamp(setup["cutoff"])
    if timestamp(setup["as_of"]) != cutoff:
        raise ValueError("Scenario input must be the cutoff-stage snapshot")
    cohort = comparison_cohort(setup)
    reference = setup["observations"].get("study_eps_reference") or setup["observations"].get("adjusted_eps_reference")
    if cohort is None or reference is None:
        raise ValueError("A comparable estimate available by the cutoff is required")
    if threshold is not None and Decimal(reference["value"]) <= 0:
        raise ValueError("A percentage surprise requires a positive EPS reference")
    events, excluded = eligible_events(results, threshold=threshold)
    return {
        "excluded_input_cases": excluded,
        "ticker": setup["ticker"], "quarter": setup["quarter"],
        "cutoff": cutoff.isoformat(), "target_input_sha256": setup["input_sha256"],
        "benchmark": setup["benchmark"], "study_cohort": cohort,
        "eps_reference": reference, "minimum_comparables": MIN_HISTORY,
        "surprise_threshold_pct": str(threshold) if threshold is not None else None,
        "minimum_peer_issuers": MIN_POOLED_ISSUERS,
        "nominal_interval_pct": NOMINAL_INTERVAL_PCT,
        **ranges_before(events, setup["ticker"], setup["quarter"],
                        setup["benchmark"], cohort, cutoff, threshold),
    }


def scenario_preview_with_thresholds(setup, history):
    preview = scenario_preview(setup, history)
    alternatives = []
    if Decimal(preview["eps_reference"]["value"]) > 0:
        alternatives = [scenario_preview(setup, history, threshold_pct=pct) for pct in SURPRISE_THRESHOLDS]
    return {**preview, "threshold_alternatives": alternatives}


def matched_intervals(fold, *, stock=False):
    """Return the realized issuer-history and conditional intervals on the same event."""
    range_key = "stock_range_pct" if stock else "range_pp"
    observed_key = "observed_stock_return_pct" if stock else "observed_return_pp"
    observed = fold[observed_key]
    baseline = fold["baseline"].get(range_key)
    conditional = fold["scenarios"][fold["realized_scenario"]].get(range_key)
    if observed is None or baseline is None or conditional is None:
        return None
    return Decimal(observed), tuple(map(Decimal, baseline)), tuple(map(Decimal, conditional))


def validate(results, *, threshold_pct=None):
    threshold = surprise_threshold(threshold_pct)
    events, excluded = eligible_events(results, threshold=threshold)
    folds = []
    for current in sorted(events, key=lambda row: (row["cutoff"], row["ticker"])):
        ranges = ranges_before(events, current["ticker"], current["quarter"],
                               current["benchmark"], current["cohort"], current["cutoff"], threshold)
        actual = current["return"]
        realized = scenario_bucket(current["actual_eps"], current["reference_eps"], threshold)
        fold = {
            "ticker": current["ticker"], "quarter": current["quarter"],
            "cutoff": current["cutoff"].isoformat(), "input_sha256": current["sha256"],
            "benchmark": current["benchmark"], "study_cohort": current["cohort"],
            **ranges,
            "realized_scenario": realized, "observed_return_pp": str(actual),
            "observed_stock_return_pct": str(current["stock_return"]) if current["stock_return"] is not None else None,
        }
        folds.append(fold)

    paired = [f for f in folds if matched_intervals(f) is not None]
    pooled_folds = [f for f in paired if f["pooled_baseline"]["range_pp"] is not None]
    stock_paired = [f for f in folds if matched_intervals(f, stock=True) is not None]
    stock_pooled = [f for f in stock_paired if f["pooled_baseline"]["stock_range_pct"] is not None]
    availability = {
        "baseline": sum(f["baseline"]["range_pp"] is not None for f in folds),
        "conditional": sum(f["scenarios"][f["realized_scenario"]]["range_pp"] is not None for f in folds),
        "pooled_baseline": sum(f["pooled_baseline"]["range_pp"] is not None for f in folds),
    }
    return {"surprise_threshold_pct": str(threshold) if threshold is not None else None,
            "input_cases": len(results), "eligible_cases": len(events), "excluded_input_cases": excluded,
            "minimum_comparables": MIN_HISTORY, "available_folds": availability, "paired_folds": len(paired),
            "nominal_interval_pct": NOMINAL_INTERVAL_PCT, "scores": score_folds(paired, ("baseline", "conditional")),
            "pooled_comparison": {
                "paired_folds": len(pooled_folds),
                "minimum_peer_issuers": MIN_POOLED_ISSUERS,
                "scores": score_folds(pooled_folds, ("baseline", "conditional", "pooled_baseline")),
            },
            "stock_return_comparison": {
                "paired_folds": len(stock_paired),
                "scores": score_folds(stock_paired, ("baseline", "conditional"), stock=True),
                "pooled_paired_folds": len(stock_pooled),
                "pooled_scores": score_folds(stock_pooled, ("baseline", "conditional", "pooled_baseline"), stock=True),
            },
            "issuer_weighted_comparison": {
                "stock": issuer_weighted_scores(stock_paired, stock=True),
                "benchmark_relative": issuer_weighted_scores(paired),
            },
            "folds": folds}


def threshold_sensitivity(results, *, include_scores=True):
    """Summarize prespecified threshold coverage and scores on matched historical events."""
    comparisons = []
    paired_ids = {"stock": [], "benchmark_relative": []}
    for threshold in SURPRISE_THRESHOLDS:
        study = validate(results, threshold_pct=threshold)
        folds = study["folds"]
        regimes = {}
        for bucket in ("at_least_threshold", "below_threshold"):
            events = [fold for fold in folds if fold["realized_scenario"] == bucket]
            regimes[bucket] = {
                "events": len(events),
                "paired_relative": sum(matched_intervals(fold) is not None for fold in events),
                "paired_stock": sum(matched_intervals(fold, stock=True) is not None for fold in events),
            }
        comparison = {
            "threshold_pct": threshold,
            "eligible_cases": study["eligible_cases"],
            "excluded_nonpositive_references": sum(
                "nonpositive_eps_reference_for_percentage_threshold" in row["reasons"]
                for row in study["excluded_input_cases"]
            ),
            "regimes": regimes,
        }
        if include_scores:
            metrics = {"stock": (True, study["stock_return_comparison"]["scores"]),
                       "benchmark_relative": (False, study["scores"])}
            comparison["matched_scores"] = {}
            for metric, (stock, scores) in metrics.items():
                events = [{key: fold[key] for key in ("ticker", "quarter", "input_sha256")}
                          for fold in folds if matched_intervals(fold, stock=stock) is not None]
                paired_ids[metric].append({row["input_sha256"] for row in events})
                comparison["matched_scores"][metric] = {"events": events, "scores": scores}
        comparisons.append(comparison)
    report = {"input_cases": len(results), "comparisons": comparisons}
    if include_scores:
        report["common_scored_events"] = {metric: len(set.intersection(*groups))
                                          for metric, groups in paired_ids.items()}
    return report


def score_folds(paired, models, *, stock=False):
    range_key, median_key, observed_key = (
        ("stock_range_pct", "stock_median_pct", "observed_stock_return_pct") if stock
        else ("range_pp", "median_pp", "observed_return_pp")
    )
    scores = {}
    penalty = Decimal(200) / (100 - NOMINAL_INTERVAL_PCT)
    for model in models:
        hits, widths, errors, interval_scores = 0, [], [], []
        for fold in paired:
            sample = fold["scenarios"][fold["realized_scenario"]] if model == "conditional" else fold[model]
            lo, hi = map(Decimal, sample[range_key])
            actual = Decimal(fold[observed_key])
            hits += lo <= actual <= hi
            width = hi - lo
            widths.append(width)
            interval_scores.append(width + penalty * max(lo - actual, actual - hi, Decimal(0)))
            errors.append(abs(actual - Decimal(sample[median_key])))
        scores[model] = {
            "interval_hits": hits,
            "interval_coverage_pct": round(100 * hits / len(paired), 2) if paired else None,
            "mean_interval_score_pp": str(sum(interval_scores) / len(paired)) if paired else None,
            "mean_width_pp": str(sum(widths) / len(paired)) if paired else None,
            "mean_absolute_error_pp": str(sum(errors) / len(paired)) if paired else None,
        }
    return scores


def issuer_weighted_scores(paired, *, stock=False):
    """Give equal weight to issuer means on the matched walk-forward events."""
    groups = {}
    for fold in paired:
        groups.setdefault(fold["ticker"], []).append(fold)
    models = ("baseline", "conditional")
    field = "mean_interval_score_pp"
    issuers = {}
    for ticker, folds in sorted(groups.items()):
        scored = score_folds(folds, models, stock=stock)
        issuers[ticker] = {"events": len(folds), **{model: scored[model][field] for model in models}}
    means = {model: str(sum(Decimal(row[model]) for row in issuers.values()) / len(issuers))
             if issuers else None for model in models}
    return {"issuers": issuers, **means}


def paired_score_sensitivity(folds, *, stock=False, omit_issuer=False):
    """Remove scored events or issuers while preserving the original fitted intervals."""
    groups = {}
    for index, fold in enumerate(folds):
        if matched_intervals(fold, stock=stock) is None:
            continue
        scores = score_folds([fold], ("baseline", "conditional"), stock=stock)
        field = "mean_interval_score_pp"
        delta = Decimal(scores["conditional"][field]) - Decimal(scores["baseline"][field])
        group = fold["ticker"] if omit_issuer else index
        groups.setdefault(group, []).append(delta)
    if len(groups) < 2:
        return None
    total = sum(sum(group) for group in groups.values())
    count = sum(len(group) for group in groups.values())
    remaining = {
        group: {"events": count - len(deltas),
                "delta": (total - sum(deltas)) / (count - len(deltas))}
        for group, deltas in groups.items()
    }
    omitted = [item["delta"] for item in remaining.values()]
    return {
        "conditional_lower": sum(delta < 0 for delta in omitted),
        "baseline_lower": sum(delta > 0 for delta in omitted),
        "tied": sum(delta == 0 for delta in omitted),
        "minimum_delta": min(omitted), "maximum_delta": max(omitted),
        "remaining": remaining,
    }
