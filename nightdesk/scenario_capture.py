"""Prepare and seal a scenario before an announced earnings release."""
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from .replay import replay, timestamp
from .return_study import scenario_preview


def encode(document):
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def require_public_source(row):
    url = urlsplit(row["url"])
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("Scenario sources require public HTTPS URLs")


def prepare(raw, history, now):
    target = json.loads(raw.decode("utf-8-sig"))
    release = {key: target["scheduled_release"][key] for key in ("at", "url")}
    if "timing_basis" in target["scheduled_release"]:
        release["timing_basis"] = target["scheduled_release"]["timing_basis"]
    reference = {key: target["eps_reference"][key]
                 for key in ("available", "value", "unit", "basis", "url", "locator")}
    require_public_source(release)
    require_public_source(reference)
    if timestamp(reference["available"]) > now:
        raise ValueError("The EPS estimate was not yet available at capture")
    if now >= timestamp(release["at"]):
        raise ValueError("The scheduled release has already started")
    value = Decimal(reference["value"])
    if (not value.is_finite() or reference["unit"] != "USD/share"
            or reference["basis"] != "issuer-adjusted-diluted"
            or target["study_cohort"].get("eps_basis") != reference["basis"]):
        raise ValueError("The EPS estimate must be finite, diluted and adjusted, in USD per share")
    cutoff = now.isoformat()
    setup = {
        "ticker": target["ticker"], "quarter": target["quarter"], "benchmark": target["benchmark"],
        "cutoff": cutoff, "as_of": cutoff, "study_cohort": target["study_cohort"],
        "observations": {"adjusted_eps_reference": reference},
        "input_sha256": hashlib.sha256(raw).hexdigest(),
    }
    return {"schema": 1, "scheduled_release": release,
            "scenario": scenario_preview(setup, [replay(path) for path in history])}


def seal(disk, target, history):
    packet = prepare(Path(target).read_bytes(), history, datetime.now(timezone.utc))
    raw = encode(packet)
    digest = hashlib.sha256(raw).hexdigest()
    payload_key = f"replays/scenario-inputs/{digest}.json"
    disk.put_object(payload_key, raw, "application/json")
    verifier = Path(__file__).with_name("scenario_clock.py").read_bytes()
    verifier_key = f"replays/engines/{hashlib.sha256(verifier).hexdigest()}.py"
    disk.put_object(verifier_key, verifier, "text/x-python")
    command = f"python3 /mnt/archil/{verifier_key} /mnt/archil/{payload_key} {digest}"
    result = disk.exec(command, timeout_seconds=45)
    if result.exit_code:
        raise ValueError("Archil did not seal the scenario before the scheduled release")
    proof = json.loads(result.stdout)
    captured = timestamp(proof["observed_by_archil"])
    if (proof["payload_sha256"] != digest or captured < timestamp(packet["scenario"]["cutoff"])
            or captured >= timestamp(packet["scheduled_release"]["at"])):
        raise ValueError("Archil returned an invalid scenario timestamp")
    receipt = {"schema": 1, "input_path": payload_key, "proof": proof, "packet": packet}
    receipt_raw = encode(receipt)
    receipt_key = f"replays/scenario-seals/{hashlib.sha256(receipt_raw).hexdigest()}.json"
    disk.put_object(receipt_key, receipt_raw, "application/json")
    return {**receipt, "archive_path": receipt_key}
