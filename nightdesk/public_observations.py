"""Build public EPS observations from verified replay phases."""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import PurePosixPath
from urllib.parse import urlsplit


def replay_observations(root):
    cases = json.loads((root / "replay-cases.json").read_bytes())
    rows = {}
    for case in cases:
        replay_path = PurePosixPath(case["replay"])
        if replay_path.is_absolute() or ".." in replay_path.parts:
            raise ValueError("Replay observation references an unsafe path")
        stages = json.loads((root / replay_path).read_bytes())
        before, release = stages[:2]
        earlier = before["observations"]
        baseline = earlier.get("study_eps_reference") or earlier.get("adjusted_eps_reference")
        reported = release["observations"].get("adjusted_eps")
        if not baseline or not reported or baseline["unit"] != reported["unit"] or reported["unit"] != "USD/share":
            continue
        for item, cutoff in ((baseline, before), (reported, release)):
            url = urlsplit(item["url"])
            if (url.scheme != "https" or not url.hostname or not item["locator"]
                    or datetime.fromisoformat(item["available"]) > datetime.fromisoformat(cutoff["as_of"])):
                raise ValueError("EPS observation lacks timely public evidence")
            if not Decimal(item["value"]).is_finite():
                raise ValueError("EPS observation must have a finite value")
        key = (release["ticker"], release["quarter"])
        row = {
            "claim_id": f"{key[0]}:{key[1]}:eps",
            "ticker": key[0], "quarter": key[1],
            "metric": "Adjusted diluted EPS", "unit": "USD/share",
            "known_at": reported["available"], "verification": "verified-replay",
            "reference": baseline, "reported": reported,
            "replay_path": str(replay_path.with_name("release.html")),
        }
        fingerprint = json.dumps(row, sort_keys=True, separators=(",", ":")).encode()
        row["version"] = sha256(fingerprint).hexdigest()
        if key in rows and rows[key] != row:
            raise ValueError(f"Conflicting replay observations for {key}")
        rows[key] = row
    return {
        "schema_version": 1,
        "observations": sorted(rows.values(), key=lambda row: datetime.fromisoformat(row["known_at"]), reverse=True),
    }
