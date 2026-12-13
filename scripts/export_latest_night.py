"""Export the latest nightly run and the most recent brief with changes from the Archil disk.

The review site reads the result to show what the night shift actually did, instead of a fixed
test run. Usage: python scripts/export_latest_night.py OUT.json [--disk nightdesk]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nightdesk.public_latest_night import BRIEF, public_latest_night
from nightdesk import archil_io as A  # noqa: E402
from nightdesk.cli import run_query  # noqa: E402

KINDS = ("restatement", "filing_high", "insider_buy", "risk_change", "new_print", "belief_change",
         "estimate_revision", "eps_basis", "date_change", "new_filing", "filing_batch")


def rows(disk, sql, limit=200):
    out = run_query(disk, sql, limit)
    if not out.get("ok"):
        raise SystemExit(f"query failed: {out}")
    cols = out["columns"]
    return [dict(zip(cols, row)) for row in out["rows"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--disk", default="nightdesk")
    args = parser.parse_args()
    disk = A.connect(args.disk, create=False)
    runs = rows(disk, "SELECT * FROM runs ORDER BY ts DESC LIMIT 6")
    kinds = ",".join(f"'{k}'" for k in KINDS)
    latest = rows(disk, f"SELECT brief FROM claims WHERE kind IN ({kinds}) GROUP BY brief ORDER BY brief DESC LIMIT 1")
    claims = []
    if latest:
        brief = latest[0]["brief"]
        if not BRIEF.fullmatch(brief):
            raise ValueError("Unexpected archived brief identifier")
        claims = rows(disk, f"SELECT * FROM claims WHERE brief = '{brief}' AND kind IN ({kinds}) "
                            "ORDER BY ticker, kind", limit=400)
    setups = rows(disk, "SELECT * FROM claims WHERE kind = 'setup_verdict' AND brief = "
                        "(SELECT MAX(brief) FROM claims WHERE kind = 'setup_verdict') ORDER BY ticker")
    result = public_latest_night({"runs": runs, "brief": latest[0]["brief"] if latest else None,
                                  "claims": claims, "setups": setups})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    print(f"runs={len(runs)} brief={result['brief']} revisions={len(result["claims"])} setups={len(result["setups"])}")


if __name__ == "__main__":
    main()
