"""Restore the pinned public research seals for the offline review package."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.scenario_capture import read_seal, verify_seal


def restore(destination):
    inventory = json.loads((ROOT / "examples/upcoming/verified-seals.json").read_bytes())
    disk = archil_io.connect(create=False)
    for name, digest in inventory.items():
        if not re.fullmatch(r"[a-z0-9-]+-pre-release-seal\.json", name):
            raise ValueError(f"Unexpected seal filename {name}")
        path = destination / name
        if path.is_file():
            verify_seal(json.loads(path.read_bytes()), disk=disk)
            continue
        receipt = read_seal(disk, digest)
        path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(f"Restored {name}")


if __name__ == "__main__":
    restore(Path(sys.argv[1]))
