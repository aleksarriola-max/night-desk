"""Reconcile the prior-to-current revenue bridge in Micron's FY2026 Q4 exhibit."""
import hashlib
import re

UNITS = (
    "Cloud Memory Business Unit",
    "Core Data Center Business Unit",
    "Mobile and Client Business Unit",
    "Automotive and Embedded Business Unit",
)


def micron_revenue_bridge(raw):
    """Derive reported current and prior revenue in millions from normalized filing text."""
    lines = raw.decode("utf-8").splitlines()
    nonempty = [(number, line) for number, line in enumerate(lines, 1) if line]
    text = [line for _, line in nonempty]
    section = text.index("Quarterly Business Unit Financial Results")
    totals = [
        index for index, row in enumerate(text[:section])
        if re.fullmatch(r"Revenue(?: \$ [0-9,]+){6}", row)
    ]
    [total_index] = totals
    if text[section + 1] != "FQ4-26 FQ3-26 FQ4-25":
        raise ValueError("Unexpected Micron business-unit quarter columns")

    def evidence(index):
        line, row = nonempty[index]
        return {"line": line, "line_sha256": hashlib.sha256(row.encode()).hexdigest()}

    def values(row):
        return [int(value.replace(",", "")) for value in re.findall(r"\$ ([0-9,]+)", row)]

    current, prior, _, non_gaap_current, non_gaap_prior, _ = values(text[total_index])
    if (current, prior) != (non_gaap_current, non_gaap_prior):
        raise ValueError("Micron GAAP and non-GAAP revenue columns disagree")
    end = text.index("Business Outlook", section)
    units = []
    for name in UNITS:
        index = text.index(name, section, end) + 1
        if text[index] != "Revenue" or not re.fullmatch(r"\$ [0-9,]+(?: \$ [0-9,]+){2}", text[index + 1]):
            raise ValueError(f"Micron revenue row missing for {name}")
        current_unit, prior_unit, _ = values(text[index + 1])
        units.append({"name": name, "current": current_unit, "prior": prior_unit,
                      "change": current_unit - prior_unit, **evidence(index + 1)})
    remainder_current = current - sum(unit["current"] for unit in units)
    remainder_prior = prior - sum(unit["prior"] for unit in units)
    return {"unit": "USD millions", "current_quarter": "Q4 FY2026", "prior_quarter": "Q3 FY2026",
            "total": {"current": current, "prior": prior, "change": current - prior, **evidence(total_index)},
            "units": units, "remainder": {"current": remainder_current, "prior": remainder_prior,
                                          "change": remainder_current - remainder_prior}}

def verify_micron_revenue_bridge(bridge):
    """Verify arithmetic and source locators in a captured revenue bridge."""
    if (bridge["unit"], bridge["prior_quarter"], bridge["current_quarter"]) != (
        "USD millions", "Q3 FY2026", "Q4 FY2026",
    ) or tuple(row["name"] for row in bridge["units"]) != UNITS:
        raise ValueError("Unexpected Micron bridge period, unit, or business-unit inventory")
    total, units, remainder = bridge["total"], bridge["units"], bridge["remainder"]
    for row in [total, *units, remainder]:
        if row["current"] - row["prior"] != row["change"]:
            raise ValueError("Micron bridge change differs from the reported period amounts")
    for key in ("current", "prior"):
        if sum(row[key] for row in units) + remainder[key] != total[key]:
            raise ValueError("Micron bridge does not reconcile to consolidated revenue")
    source_rows = [total, *units]
    if (any(row["line"] < 1 or not re.fullmatch(r"[0-9a-f]{64}", row["line_sha256"]) for row in source_rows)
            or len({row["line"] for row in source_rows}) != len(source_rows)):
        raise ValueError("Micron bridge source lines are invalid")
