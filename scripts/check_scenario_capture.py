"""Exercise the pre-release clock on Archil with a clearly synthetic event."""
import datetime as dt
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.scenario_capture import encode, seal
from nightdesk.replay import timestamp


def exercise():
    now = dt.datetime.now(dt.timezone.utc)
    release = (now + dt.timedelta(minutes=5)).isoformat()
    target = {
        "ticker": "SIM", "quarter": "Synthetic smoke-test event",
        "benchmark": "Nasdaq Composite",
        "scheduled_release": {"at": release, "url": "https://example.org/synthetic-calendar"},
        "study_cohort": {
            "eps_basis": "issuer-adjusted-diluted",
            "eps_adjustment_policy": "excludes-stock-based-compensation",
            "estimate_method": "newsquawk-reported-consensus",
            "market_window": "regular-close-to-next-regular-close",
            "price_basis": "regular-close-split-adjusted",
        },
        "eps_reference": {
            "available": (now - dt.timedelta(minutes=1)).isoformat(), "value": "1",
            "unit": "USD/share", "basis": "issuer-adjusted-diluted",
            "url": "https://example.org/synthetic-reference", "locator": "Synthetic test input",
        },
    }

    disk = archil_io.connect(create=False)
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "scenario.json"
        path.write_bytes(encode(target))
        receipt = seal(disk, path, [ROOT / "examples" / "nvda-fy26q4.json"])
    key = receipt.pop("archive_path")
    assert disk.get_object(key) == encode(receipt)
    assert disk.get_object(receipt["input_path"]) == encode(receipt["packet"])
    assert hashlib.sha256(encode(receipt["packet"])).hexdigest() == receipt["proof"]["payload_sha256"]
    assert timestamp(receipt["proof"]["observed_by_archil"]) < timestamp(release)
    assert receipt["packet"]["scenario"]["scenarios"]["beat"]["range_pp"] is None
    return {"synthetic": True, "archive_path": key, **receipt["proof"], "scheduled_release": release}


if __name__ == "__main__":
    print(json.dumps(exercise(), indent=2))
