"""Check a scenario against the clock inside a fresh Archil exec."""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def instant(value):
    return datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)


if __name__ == "__main__":
    raw = Path(sys.argv[1]).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != sys.argv[2]:
        raise SystemExit("Scenario content hash mismatch")
    packet = json.loads(raw)
    now = datetime.now(timezone.utc)
    if not instant(packet["scenario"]["cutoff"]) <= now < instant(packet["scheduled_release"]["at"]):
        raise SystemExit("Archil clock is outside the pre-release capture window")
    print(json.dumps({"payload_sha256": digest, "observed_by_archil": now.isoformat()}))
