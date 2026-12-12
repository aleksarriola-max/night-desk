"""Evaluate documented research checkpoints with chronological evidence."""
from decimal import Decimal

from .replay import timestamp


def evaluate_checks(specifications, replays):
    checks = []
    for spec in specifications:
        source = replays[spec["reference_case"]]
        reference = source["observations"][spec["reference_observation"]]
        value = Decimal(reference["value"])
        available = timestamp(reference["available"])
        inputs = [reference]
        if key := spec.get("band_pct_observation"):
            band = source["observations"][key]
            if band["unit"] != "%":
                raise ValueError("A guidance band requires percentage units")
            value *= 1 + Decimal(band["value"]) / 100
            available = max(available, timestamp(band["available"]))
            inputs.append(band)
        result = {"label": spec["label"], "rule": "above_threshold", "threshold": format(value.normalize(), "f"),
                  "unit": reference["unit"], "reference_case": spec["reference_case"],
                  "reference_hash": source["input_sha256"], "reference_available": available.isoformat(),
                  "reference_evidence": inputs, "outcome_case": spec["outcome_case"], "status": "pending"}
        outcome = replays.get(spec["outcome_case"])
        if outcome is not None:
            if source["ticker"] != outcome["ticker"] or available > timestamp(outcome["cutoff"]):
                raise ValueError("The checkpoint must be available to the same issuer before the outcome cutoff")
            observed = outcome["observations"].get(spec["outcome_observation"])
            if observed is not None:
                if observed["unit"] != reference["unit"] or timestamp(observed["available"]) <= available:
                    raise ValueError("Checkpoint outcome has different units or precedes the reference")
                basis = spec.get("outcome_basis")
                if basis is not None and observed.get("basis") != basis:
                    raise ValueError("Checkpoint outcome has a different accounting basis")
                meets = Decimal(observed["value"]) > value
                result.update(status="above" if meets else "at_or_below", outcome_evidence=observed,
                              outcome_hash=outcome["input_sha256"])
        checks.append(result)
    return checks
