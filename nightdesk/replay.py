"""Deterministic historical event replay from a pinned observation file."""
import hashlib
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path


def timestamp(value):
    instant = datetime.fromisoformat(value)
    if instant.utcoffset() is None:
        raise ValueError("Replay timestamps require a UTC offset")
    return instant


def replay(path, as_of=None):
    raw = Path(path).read_bytes()
    return evaluate(raw, as_of)


def evaluate(raw, as_of=None):
    case = json.loads(raw.decode("utf-8-sig"))
    if case["schema"] != 1:
        raise ValueError("Unsupported replay schema")
    cutoff = timestamp(case["cutoff"])
    release = timestamp(case["sources"]["release"]["available"])
    default_end = case["sources"].get("current_call", case["observations"]["after_close"])["available"]
    as_of = timestamp(as_of or default_end)
    if cutoff >= release:
        raise ValueError("The cutoff must precede the release")

    visible = {}
    for key, row in case["observations"].items():
        source = case["sources"][row["source"]]
        availability = [timestamp(item["available"]) for item in (source, row) if "available" in item]
        if not availability:
            raise ValueError(f"No availability timestamp for {key}")
        available = max(availability)
        if key in ("revenue_guidance", "guidance_band_pct", "prior_gaap_eps", "adjusted_eps_reference", "prior_fy28_growth", "before_close", "benchmark_before_close") and available > cutoff:
            raise ValueError(f"{key} was unavailable at the cutoff")
        if available <= as_of:
            visible[key] = {**row, "url": source["url"], "available": available.isoformat()}

    metrics = {}
    if {"revenue_guidance", "guidance_band_pct"} <= visible.keys():
        midpoint = Decimal(visible["revenue_guidance"]["value"])
        width = Decimal(visible["guidance_band_pct"]["value"]) / 100
        metrics["management_revenue_range_usd_bn"] = [str(midpoint * (1 - width)), str(midpoint * (1 + width))]
    changes = {}
    for name, observed, reference in (
        ("revenue_vs_guidance_midpoint_pct", "revenue", "revenue_guidance"),
        ("adjusted_eps_vs_estimate_pct", "adjusted_eps", "adjusted_eps_reference"),
        ("gaap_eps_qoq_pct", "gaap_eps", "prior_gaap_eps"),
        ("close_to_close_return_pct", "after_close", "before_close"),
        ("benchmark_return_pct", "benchmark_after_close", "benchmark_before_close"),
    ):
        if {observed, reference} <= visible.keys():
            before, after = visible[reference], visible[observed]
            if before["unit"] != after["unit"]:
                raise ValueError(f"Incompatible units for {name}")
            base = Decimal(before["value"])
            if base > 0:
                changes[name] = (Decimal(after["value"]) / base - 1) * 100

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

    return {
        "ticker": case["ticker"], "cik": case["cik"], "quarter": case["quarter"],
        "quarter_end": case["quarter_end"], "cutoff": cutoff.isoformat(),
        "as_of": as_of.isoformat(), "input_sha256": hashlib.sha256(raw).hexdigest(),
        "benchmark": case.get("benchmark"), "observations": visible, "metrics": metrics,
    }


def phases(raw):
    case = json.loads(raw.decode("utf-8-sig"))
    times = [case["cutoff"], case["sources"]["release"]["available"],
             case["observations"]["after_close"]["available"]]
    if "current_call" in case["sources"]:
        times.append(case["sources"]["current_call"]["available"])
        if timestamp(times[-1]) < timestamp(times[-2]):
            raise ValueError("Transcript review must follow the market checkpoint")
    return tuple(evaluate(raw, at) for at in times)


if __name__ == "__main__":
    import sys

    raw = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sys.argv[2]:
        raise SystemExit("Replay input hash mismatch")
    print(json.dumps(phases(raw)))
