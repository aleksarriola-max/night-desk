"""Deterministic historical event replay from a pinned observation file."""
import hashlib
import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path


EPS_BASES = {
    "gaap_eps": "gaap-diluted", "prior_gaap_eps": "gaap-diluted",
    "adjusted_eps": "issuer-adjusted-diluted",
    "next_quarter_adjusted_eps_guidance": "issuer-adjusted-diluted",
    "next_quarter_adjusted_eps_guidance_low": "issuer-adjusted-diluted",
    "adjusted_eps_reference": "issuer-adjusted-diluted",
    "study_eps_reference": "issuer-adjusted-diluted",
}
PRE_RELEASE_OBSERVATIONS = {
    "revenue_guidance", "guidance_band_pct", "prior_gaap_eps", "adjusted_eps_reference",
    "study_eps_reference", "prior_fy28_growth", "before_close", "benchmark_before_close",
}
RELEASE_OBSERVATIONS = {
    "revenue", "gaap_eps", "adjusted_eps", "gross_margin", "gross_margin_q3",
    "gross_margin_q4_low", "gross_margin_q4_high", "q4_extra_weeks",
    "avgo_ai_revenue", "avgo_ai_revenue_growth", "avgo_ai_semi_growth", "avgo_next_revenue_guidance",
    "hyperscale_prior_recast", "hyperscale_revenue_reported",
    "nvda_blackwell_revenue", "nvda_adjusted_gross_margin", "nvda_prior_adjusted_gross_margin_recap",
    "nvda_next_adjusted_gross_margin_guide", "nvda_next_gross_margin_guide_band",
    "nvda_gross_margin_excluding_h20", "nvda_h20_charge",
    "net_capital_expenditures", "next_quarter_adjusted_eps_guidance_low", "amd_helios_initial_workload_customers",
}
POST_RELEASE_OBSERVATIONS = {
    "after_close", "benchmark_after_close", "current_fy28_growth", "preliminary_fy28_growth",
    "growth_vs_hyperscale_capex", "hyperscale_revenue", "next_quarter_adjusted_eps_guidance",
    "amd_data_center_gpu_outlook_floor", "amd_data_center_gpu_prior_outlook", "amd_data_center_growth",
    "amd_gpu_inference_emphasis", "amd_mi308_revenue_in_guidance",
}


def timestamp(value):
    instant = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if instant.utcoffset() is None:
        raise ValueError("Replay timestamps require a UTC offset")
    return instant


def closed_weekdays_between(before, after, index):
    """Require affirmative evidence of closure for intervening weekdays."""
    first, last = date.fromisoformat(before), date.fromisoformat(after)
    if first >= last or first.weekday() >= 5 or last.weekday() >= 5:
        raise ValueError("Market window must use two ordered weekday closes")
    closed = {}
    for offset in range(1, (last - first).days):
        day = first + timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        key = day.isoformat()
        if key not in index:
            raise ValueError(f"Missing Nasdaq schedule evidence for {key}")
        if index[key] not in ("", "."):
            raise ValueError(f"Market window skips a Nasdaq session on {key}")
        closed[key] = index[key]
    return closed


def validate_market_window(window, observations, release):
    """Return the multiplier needed to compare both prices on the same share basis."""
    first, last = (timestamp(window[key]) for key in ("before_close", "after_close"))
    opens, closes = (timestamp(window[key]) for key in ("release_session_open", "release_session_close"))
    if not opens < closes or not first < release < last:
        raise ValueError("Invalid regular-session release window")
    if window["timing"] == "after_close":
        valid = first == closes and release > closes
    elif window["timing"] == "before_open":
        valid = last == closes and release < opens
    else:
        valid = False
    if not valid:
        raise ValueError("Release timing does not match the selected market closes")

    for keys, boundary in (
        (("before_close", "benchmark_before_close"), first),
        (("after_close", "benchmark_after_close"), last),
    ):
        for key in keys:
            if key in observations and timestamp(observations[key]["available"]) != boundary:
                raise ValueError(f"{key} does not match its market window")

    split = Decimal(window["split_factor"])
    if not split.is_finite() or split <= 0:
        raise ValueError("Split factor must be positive and finite")
    if window["quote_basis"] == "raw-close":
        if split != 1 and not window.get("split_source"):
            raise ValueError("A nontrivial raw-price split requires a source")
        return split
    if window["quote_basis"] == "split-adjusted-close" and split == 1:
        return Decimal(1)
    raise ValueError("Invalid price basis or duplicate split adjustment")


def replay(path, as_of=None):
    raw = Path(path).read_bytes()
    return evaluate(raw, as_of)


def evaluate(raw, as_of=None):
    case = json.loads(raw.decode("utf-8-sig"))
    if case["schema"] not in (1, 2):
        raise ValueError("Unsupported replay schema")
    cutoff = timestamp(case["cutoff"])
    release = timestamp(case["sources"]["release"]["available"])
    if as_of is None:
        market_end = case["observations"]["after_close"]["available"]
        call_end = case["sources"].get("current_call", {}).get("available", market_end)
        as_of = max(timestamp(market_end), timestamp(call_end))
    else:
        as_of = timestamp(as_of)
    if cutoff >= release:
        raise ValueError("The cutoff must precede the release")

    visible = {}
    for key, row in case["observations"].items():
        if "value_relation" in row:
            if key in PRE_RELEASE_OBSERVATIONS or key in RELEASE_OBSERVATIONS or key in {
                "after_close", "benchmark_after_close", "current_fy28_growth", "preliminary_fy28_growth",
                "next_quarter_adjusted_eps_guidance",
            }:
                raise ValueError(f"Expected an exact observation for {key}")
            try:
                valid_bound = row["value_relation"] == "greater_than" and Decimal(row["value"]).is_finite()
            except (InvalidOperation, TypeError):
                valid_bound = False
            if not valid_bound:
                raise ValueError(f"Invalid observation bound for {key}")
        if key in EPS_BASES:
            basis_required = case["schema"] == 2 or "basis" in row
            if row["unit"] != "USD/share" or (basis_required and row.get("basis") != EPS_BASES[key]):
                raise ValueError(f"Incompatible EPS basis or unit for {key}")
            try:
                finite = Decimal(row["value"]).is_finite()
            except (InvalidOperation, TypeError):
                finite = False
            if not finite:
                raise ValueError(f"EPS must be finite for {key}")
        source = case["sources"][row["source"]]
        availability = [timestamp(item["available"]) for item in (source, row) if "available" in item]
        if not availability:
            raise ValueError(f"No availability timestamp for {key}")
        available = max(availability)
        if key in PRE_RELEASE_OBSERVATIONS and available > cutoff:
            raise ValueError(f"{key} was unavailable at the cutoff")
        if key in RELEASE_OBSERVATIONS and available < release:
            raise ValueError(f"{key} predates the report")
        if key in POST_RELEASE_OBSERVATIONS and available <= release:
            raise ValueError(f"{key} must follow the report")
        if available <= as_of:
            visible[key] = {**row, "url": source["url"], "available": available.isoformat()}
            if receipt := source.get("receipt"):
                if (not isinstance(receipt["page"], int) or receipt["page"] < 1
                        or receipt["page_url"] != f'{receipt["source"]}#page={receipt["page"]}'
                        or receipt["page_url"] != source["url"]
                        or timestamp(receipt["available_at"]) != available
                        or not all(re.fullmatch(r"[a-f0-9]{64}", receipt[field]) for field in (
                            "pdf_sha256", "page_text_sha256", "matched_text_sha256"))):
                    raise ValueError(f"Transcript receipt does not match source {row['source']}")
                visible[key]["source_receipt"] = receipt
                if timing := source.get("timing"):
                    if (timing["basis"] != "first_verified"
                            or timestamp(timing["call_at"]) > available):
                        raise ValueError(f"Invalid transcript timing for {row['source']}")
                    visible[key]["source_timing"] = timing

    window = case.get("market_window")
    split_factor = validate_market_window(window, visible, release) if window else Decimal(1)
    metrics = {}
    if {"revenue_guidance", "guidance_band_pct"} <= visible.keys():
        if visible["revenue_guidance"]["unit"] != "USD billions" or visible["guidance_band_pct"]["unit"] != "%":
            raise ValueError("Revenue guidance requires USD billions and a percentage band")
        midpoint = Decimal(visible["revenue_guidance"]["value"])
        width = Decimal(visible["guidance_band_pct"]["value"]) / 100
        metrics["management_revenue_range_usd_bn"] = [str(midpoint * (1 - width)), str(midpoint * (1 + width))]
    changes = {}
    for name, observed, reference in (
        ("revenue_vs_guidance_midpoint_pct", "revenue", "revenue_guidance"),
        ("adjusted_eps_vs_estimate_pct", "adjusted_eps", "adjusted_eps_reference"),
        ("adjusted_eps_vs_study_reference_pct", "adjusted_eps", "study_eps_reference"),
        ("gaap_eps_qoq_pct", "gaap_eps", "prior_gaap_eps"),
        ("close_to_close_return_pct", "after_close", "before_close"),
        ("benchmark_return_pct", "benchmark_after_close", "benchmark_before_close"),
    ):
        if {observed, reference} <= visible.keys():
            if observed in EPS_BASES and visible[observed].get("share_basis") != visible[reference].get("share_basis"):
                raise ValueError(f"EPS observations use different share bases for {name}")
            before, after = visible[reference], visible[observed]
            if before["unit"] != after["unit"]:
                raise ValueError(f"Incompatible units for {name}")
            base = Decimal(before["value"])
            if base > 0:
                closing = Decimal(after["value"])
                if name == "close_to_close_return_pct":
                    closing *= split_factor
                changes[name] = (closing / base - 1) * 100

    if {"close_to_close_return_pct", "benchmark_return_pct"} <= changes.keys():
        if any(visible[equity]["available"] != visible[index]["available"] for equity, index in (
            ("before_close", "benchmark_before_close"), ("after_close", "benchmark_after_close")
        )):
            raise ValueError("Benchmark and equity closes must use the same window")
        changes["return_vs_benchmark_pp"] = changes["close_to_close_return_pct"] - changes["benchmark_return_pct"]
    if {"prior_fy28_growth", "current_fy28_growth"} <= visible.keys():
        prior, current = (visible[key] for key in ("prior_fy28_growth", "current_fy28_growth"))
        if prior["unit"] != "%" or current["unit"] != "%":
            raise ValueError("Growth outlook must be expressed in percent")
        changes["fy28_guidance_delta_pp"] = Decimal(current["value"]) - Decimal(prior["value"])
    metrics.update({name: str(value.quantize(Decimal("0.01"))) for name, value in changes.items()})

    if "close_to_close_return_pct" in changes:
        metrics["stock_return_unrounded_pct"] = str(changes["close_to_close_return_pct"])
    if "return_vs_benchmark_pp" in changes:
        metrics["return_vs_benchmark_unrounded_pp"] = str(changes["return_vs_benchmark_pp"])

    notes = []
    for note in case.get("research_notes", []):
        dependencies = note["evidence"]
        if not dependencies or not set(dependencies) <= case["observations"].keys():
            raise ValueError("Research notes must cite known observations")
        if set(dependencies) <= visible.keys():
            notes.append(note)

    return {
        "ticker": case["ticker"], "cik": case["cik"], "quarter": case["quarter"],
        "quarter_end": case["quarter_end"], "cutoff": cutoff.isoformat(),
        "as_of": as_of.isoformat(), "input_sha256": hashlib.sha256(raw).hexdigest(),
        "benchmark": case.get("benchmark"), "market_window": window, "study_cohort": case.get("study_cohort"), "observations": visible, "metrics": metrics, "research_notes": notes,
    }


def phases(raw):
    case = json.loads(raw.decode("utf-8-sig"))
    times = [case["cutoff"], case["sources"]["release"]["available"],
             case["observations"]["after_close"]["available"]]
    if "current_call" in case["sources"]:
        times.append(case["sources"]["current_call"]["available"])
        if timestamp(times[-1]) <= timestamp(times[1]):
            raise ValueError("Transcript review must follow the release checkpoint")
        times[2:] = sorted(times[2:], key=timestamp)
    stages = [timestamp(at) for at in times]
    if any(left >= right for left, right in zip(stages, stages[1:])):
        raise ValueError("Replay checkpoints must form a strict timeline")
    return tuple(evaluate(raw, at) for at in times)


def verify_phases(raw, published):
    expected = phases(raw)
    if not isinstance(published, list) or len(expected) != len(published):
        raise ValueError("Replay has a missing or unexpected stage")
    for i, (trusted, recorded) in enumerate(zip(expected, published), start=1):
        # Earlier published replays recorded the rounded relative return only.
        if isinstance(recorded, dict) and isinstance(recorded.get("metrics"), dict):
            for key in ("return_vs_benchmark_unrounded_pp", "stock_return_unrounded_pct"):
                if key not in recorded["metrics"]:
                    trusted["metrics"].pop(key, None)
        if trusted != recorded:
            raise ValueError(f"Replay differs from the pinned input at stage {i}")
    return expected[0]["input_sha256"]


if __name__ == "__main__":
    import sys

    raw = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sys.argv[2]:
        raise SystemExit("Replay input hash mismatch")
    print(json.dumps(phases(raw)))
