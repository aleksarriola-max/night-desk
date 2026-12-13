"""Reconcile the prior-to-current revenue bridge in Micron's FY2026 Q4 exhibit."""
import hashlib
import re

UNITS = (
    "Cloud Memory Business Unit",
    "Core Data Center Business Unit",
    "Mobile and Client Business Unit",
    "Automotive and Embedded Business Unit",
)


CONSOLIDATED_ROW = re.compile(r"Revenue(?: \$ [0-9,]+){6}")
UNIT_ROW = re.compile(r"\$ [0-9,]+(?: \$ [0-9,]+){2}")


def amounts(row, pattern):
    if not pattern.fullmatch(row):
        raise ValueError("Unexpected Micron revenue row layout")
    return [int(value.replace(",", "")) for value in re.findall(r"\$ ([0-9,]+)", row)]


def micron_revenue_bridge(raw):
    """Derive reported current and prior revenue in millions from normalized filing text."""
    lines = raw.decode("utf-8").splitlines()
    nonempty = [(number, line) for number, line in enumerate(lines, 1) if line]
    text = [line for _, line in nonempty]
    section = text.index("Quarterly Business Unit Financial Results")
    totals = [
        index for index, row in enumerate(text[:section])
        if CONSOLIDATED_ROW.fullmatch(row)
    ]
    [total_index] = totals
    if text[section + 1] != "FQ4-26 FQ3-26 FQ4-25":
        raise ValueError("Unexpected Micron business-unit quarter columns")

    def evidence(index):
        line, row = nonempty[index]
        return {"line": line, "line_sha256": hashlib.sha256(row.encode()).hexdigest(), "line_text": row}

    current, prior, _, non_gaap_current, non_gaap_prior, _ = amounts(text[total_index], CONSOLIDATED_ROW)
    if (current, prior) != (non_gaap_current, non_gaap_prior):
        raise ValueError("Micron GAAP and non-GAAP revenue columns disagree")
    end = text.index("Business Outlook", section)
    units = []
    for name in UNITS:
        index = text.index(name, section, end) + 1
        if text[index] != "Revenue":
            raise ValueError(f"Micron revenue row missing for {name}")
        current_unit, prior_unit, _ = amounts(text[index + 1], UNIT_ROW)
        units.append({"name": name, "current": current_unit, "prior": prior_unit,
                      "change": current_unit - prior_unit, **evidence(index + 1)})
    remainder_current = current - sum(unit["current"] for unit in units)
    remainder_prior = prior - sum(unit["prior"] for unit in units)
    return {"evidence_version": 2, "unit": "USD millions", "current_quarter": "Q4 FY2026", "prior_quarter": "Q3 FY2026",
            "total": {"current": current, "prior": prior, "change": current - prior, **evidence(total_index)},
            "units": units, "remainder": {"current": remainder_current, "prior": remainder_prior,
                                          "change": remainder_current - remainder_prior}}


def verify_micron_revenue_bridge(bridge):
    """Verify arithmetic and derive reported amounts from retained SEC lines when present."""
    version = bridge.get("evidence_version", 1)
    if version not in (1, 2):
        raise ValueError("Unknown Micron bridge evidence version")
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
    if version == 2 or any("line_text" in row for row in source_rows):
        for row, pattern in [(total, CONSOLIDATED_ROW), *((unit, UNIT_ROW) for unit in units)]:
            text = row.get("line_text")
            if not isinstance(text, str) or hashlib.sha256(text.encode()).hexdigest() != row["line_sha256"]:
                raise ValueError("Micron bridge retained line differs from its hash")
            parsed = amounts(text, pattern)
            if parsed[:2] != [row["current"], row["prior"]] or (
                pattern is CONSOLIDATED_ROW and parsed[:2] != parsed[3:5]
            ):
                raise ValueError("Micron bridge amounts differ from the retained SEC line")
