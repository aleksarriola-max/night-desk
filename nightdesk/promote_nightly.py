"""Verify and promote a public nightly artifact into a staged publication state."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .public_nightly import checked_id, json_bytes


def read_candidate(directory, *, manifest_sha256, commit, run_id, run_attempt):
    manifest_bytes = (directory / "manifest.json").read_bytes()
    if sha256(manifest_bytes).hexdigest() != manifest_sha256:
        raise ValueError("Nightly manifest digest mismatch")
    manifest = json.loads(manifest_bytes)
    identity = {
        "commit": checked_id(commit, r"[a-f0-9]{40}", "commit"),
        "run_id": checked_id(run_id, r"[1-9][0-9]*", "run ID"),
        "run_attempt": checked_id(run_attempt, r"[1-9][0-9]*", "run attempt"),
    }
    if manifest.get("schema_version") != 1 or any(manifest.get(k) != v for k, v in identity.items()):
        raise ValueError("Nightly manifest provenance mismatch")
    files = manifest["files"]
    name = "nightly-public.json"
    if set(files) != {name}:
        raise ValueError("Unexpected nightly manifest inventory")
    raw = (directory / name).read_bytes()
    if files[name] != {"sha256": sha256(raw).hexdigest(), "bytes": len(raw)}:
        raise ValueError("Nightly snapshot digest or size mismatch")
    snapshot = json.loads(raw)
    if snapshot.get("schema_version") != 1 or any(snapshot.get(k) != v for k, v in identity.items()):
        raise ValueError("Nightly snapshot provenance mismatch")
    if type(snapshot["brief_written"]) is not bool:
        raise ValueError("Invalid nightly brief state")
    return snapshot


def snapshot_order(snapshot):
    as_of = datetime.fromisoformat(snapshot["as_of"])
    if as_of.utcoffset() is None:
        raise ValueError("Nightly snapshot timestamp lacks timezone")
    return as_of, int(snapshot["run_id"]), int(snapshot["run_attempt"])


def promote(directory, state_path, **provenance):
    """Update the staged file atomically. The deployment workflow serializes callers."""
    candidate = read_candidate(directory, **provenance)
    new_order = snapshot_order(candidate)
    state = {"schema_version": 1, "latest_run": None, "latest_brief_run": None}
    if state_path.exists():
        state = json.loads(state_path.read_bytes())
        if state["schema_version"] != 1:
            raise ValueError("Unsupported staged state")
    current = state["latest_run"]
    if current is not None:
        old_order = snapshot_order(current)
        old_run = int(current["run_id"]), int(current["run_attempt"])
        new_run = int(candidate["run_id"]), int(candidate["run_attempt"])
        if new_run == old_run:
            if candidate == current:
                return "unchanged"
            raise ValueError("Conflicting snapshots for the same workflow attempt")
        if new_order <= old_order or new_run < old_run:
            return "stale"
    prior_brief = state["latest_brief_run"]
    state["latest_run"] = candidate
    if candidate["brief_written"] and candidate["coverage"]["status"] == "complete":
        state["latest_brief_run"] = candidate
    if candidate.get("trigger") == "schedule":
        state["scheduled_publication"] = {
            "run": candidate,
            "brief_before": prior_brief,
            "brief_after": state["latest_brief_run"],
        }
    state_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with NamedTemporaryFile(dir=state_path.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(json_bytes(state))
        temporary_path.replace(state_path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return "promoted"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("state", type=Path)
    for flag in ("manifest-sha256", "commit", "run-id", "run-attempt"):
        parser.add_argument("--" + flag, required=True)
    args = parser.parse_args()
    print(promote(args.artifact, args.state, manifest_sha256=args.manifest_sha256,
                  commit=args.commit, run_id=args.run_id, run_attempt=args.run_attempt))


if __name__ == "__main__":
    main()
