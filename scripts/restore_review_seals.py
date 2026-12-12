"""Restore the pinned public research seals for the offline review package."""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.scenario_capture import read_seal, reconcile, verify_seal


def reconcile_available(destination, receipts, outcomes, disk):
    cases = {}
    for path in sorted(outcomes.glob("*-fy??q?.json")):
        raw = path.read_bytes()
        case = json.loads(raw.decode("utf-8-sig"))
        key = case["ticker"], case["quarter"]
        if key in cases:
            raise ValueError(f"Duplicate replay for {' '.join(key)}")
        cases[key] = raw
    for name, receipt in receipts.items():
        scenario = receipt["packet"]["scenario"]
        key = scenario["ticker"], scenario["quarter"]
        if key not in cases:
            continue
        result = reconcile(receipt, cases[key], disk=disk)
        path = destination / name.replace("-seal.json", "-outcome.json")
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"Reconciled {name}")


def restore(destination, outcomes):
    inventory = json.loads((ROOT / "examples/upcoming/verified-seals.json").read_bytes())
    disk = archil_io.connect(create=False)
    receipts = {}
    for name, digest in inventory.items():
        if not re.fullmatch(r"[a-z0-9-]+-pre-release-seal\.json", name):
            raise ValueError(f"Unexpected seal filename {name}")
        path = destination / name
        if path.is_file():
            receipt = json.loads(path.read_bytes())
            archive_path = verify_seal(receipt, disk=disk)
            if Path(archive_path).stem != digest:
                raise ValueError(f"Existing receipt does not match the pinned seal for {name}")
        else:
            receipt = read_seal(disk, digest)
            path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            print(f"Restored {name}")
        receipts[name] = receipt
    reconcile_available(destination, receipts, outcomes, disk)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--outcomes", type=Path, default=ROOT / "examples")
    args = parser.parse_args()
    restore(args.destination, args.outcomes)
