"""Evaluate documented research checkpoints with chronological evidence."""
from decimal import Decimal

from .replay import timestamp


def evaluate_checks(specifications, replays):
    checks = []
    for spec in specifications:
        source = replays[spec["reference_case"]]
        reference = source["observations"][spec["reference_observation"]]
        if reference.get("value_relation"):
            raise ValueError("Research checkpoints require an exact reference threshold")
        value = Decimal(reference["value"])
        available = timestamp(reference["available"])
        inputs = [reference]
        rule = spec.get("rule", "above_threshold")
        if rule not in ("above_threshold", "below_threshold"):
            raise ValueError(f"Unknown research rule {rule}")
        if key := spec.get("band_pct_observation"):
            band = source["observations"][key]
            if band["unit"] != "%":
                raise ValueError("A guidance band requires percentage units")
            width = Decimal(band["value"])
            if not width.is_finite() or width < 0:
                raise ValueError("A guidance band requires a finite nonnegative width")
            factor = -1 if rule == "below_threshold" else 1
            value *= 1 + factor * width / 100
            available = max(available, timestamp(band["available"]))
            inputs.append(band)
        if key := spec.get("lower_band_bp_observation"):
            band = source["observations"][key]
            if spec.get("band_pct_observation") or reference["unit"] != "%" or band["unit"] != "basis points":
                raise ValueError("A lower margin band requires a percentage midpoint and a basis-point band")
            width = Decimal(band["value"])
            if not width.is_finite() or width < 0:
                raise ValueError("A basis-point band requires a finite nonnegative width")
            value -= width / 100
            available = max(available, timestamp(band["available"]))
            inputs.append(band)
        result = {"label": spec["label"], "rule": rule, "threshold": format(value.normalize(), "f"),
                  "unit": reference["unit"], "reference_case": spec["reference_case"],
                  "reference_hash": source["input_sha256"], "reference_available": available.isoformat(),
                  "reference_evidence": inputs, "outcome_case": spec["outcome_case"], "status": "pending"}
        if "if_triggered" in spec:
            result["if_triggered"] = spec["if_triggered"]
        outcome = replays.get(spec["outcome_case"])
        if outcome is not None:
            cutoff = timestamp(outcome["cutoff"])
            if source["ticker"] != outcome["ticker"] or available > cutoff:
                raise ValueError("The checkpoint must be available to the same issuer before the outcome cutoff")
            observed = outcome["observations"].get(spec["outcome_observation"])
            if observed is not None:
                if observed["unit"] != reference["unit"]:
                    raise ValueError("Checkpoint outcome has different units")
                if timestamp(observed["available"]) <= cutoff:
                    raise ValueError("Checkpoint outcome must be observed after the outcome cutoff")
                basis = spec.get("outcome_basis")
                if basis is not None and observed.get("basis") != basis:
                    raise ValueError("Checkpoint outcome has a different accounting basis")
                if observed.get("value_relation"):
                    raise ValueError("Research checkpoints require an exact outcome")
                actual = Decimal(observed["value"])
                if rule == "above_threshold":
                    meets = actual > value
                    status = "above" if meets else "at_or_below"
                else:
                    meets = actual < value
                    status = "below" if meets else "at_or_above"
                result.update(status=status, triggered=meets, outcome_evidence=observed,
                              outcome_hash=outcome["input_sha256"])
        checks.append(result)
    return checks
