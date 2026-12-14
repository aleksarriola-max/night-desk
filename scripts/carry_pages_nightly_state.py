"""Carry the last published nightly state across a code-only Pages release."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen

from nightdesk.promote_nightly import snapshot_order
from nightdesk.public_latest_night import public_latest_night
from nightdesk.public_nightly import json_bytes
from scripts.replay_bundle import MANIFEST, create_manifest, verify_manifest, write_review_page


STATE_FILE = "nightly-state.json"
LEGACY_FILE = "latest-night.json"
PUBLIC_REVIEW = "https://aleksarriola-max.github.io/night-desk/review/"


def fetch_public(name):
    url = PUBLIC_REVIEW + name
    request = Request(url, headers={"Cache-Control": "no-cache"})
    with urlopen(request, timeout=15) as response:
        if response.url != url:
            raise ValueError(f"Unexpected Pages redirect for {name}")
        data = response.read(4_000_001)
    if len(data) > 4_000_000:
        raise ValueError(f"Pages file exceeds the size limit: {name}")
    return data


def read_public_state(fetch=fetch_public):
    first = fetch(MANIFEST)
    manifest = json.loads(first)
    if manifest["schema"] != 1:
        raise ValueError("Unsupported Pages manifest")
    filename = STATE_FILE if STATE_FILE in manifest["files"] else LEGACY_FILE
    expected = manifest["files"].get(filename)
    data = fetch(filename) if expected is not None else None
    if fetch(MANIFEST) != first:
        raise ValueError("Published release changed while reading its nightly state")
    if expected is not None and (
        data is None or expected != {"bytes": len(data), "sha256": sha256(data).hexdigest()}
    ):
        raise ValueError("Published nightly state differs from the Pages manifest")
    return filename, data


def state_order(data):
    state = json.loads(data)
    if state["schema_version"] != 1:
        raise ValueError("Unsupported Pages nightly state")
    latest = snapshot_order(state["latest_run"])
    brief = state["latest_brief_run"]
    if brief and (snapshot_order(brief) > latest or brief["brief_written"] is not True
                  or brief["coverage"]["status"] != "complete"):
        raise ValueError("Published complete brief is inconsistent with the latest run")
    return latest


def merge_nightly_state(staged, published):
    fields = ("latest_run", "latest_brief_run")
    by_attempt = {}
    for state in (staged, published):
        for field in fields:
            snapshot = state[field]
            if snapshot is None:
                continue
            attempt = snapshot_order(snapshot)[1:]
            if by_attempt.setdefault(attempt, snapshot) != snapshot:
                raise ValueError("Conflicting nightly state for the same run")

    return {
        "schema_version": 1,
        **{
            field: max((state[field] for state in (staged, published) if state[field] is not None),
                       key=snapshot_order, default=None)
            for field in fields
        },
    }


def carry_pages_state(root, *, seal_registry, fetch=fetch_public):
    verify_manifest(root, seal_registry=seal_registry, require_training=True)
    filename, public = read_public_state(fetch)
    if public is None:
        return "no published nightly state to carry"
    path = root / filename
    if filename == LEGACY_FILE:
        if (root / STATE_FILE).exists():
            return "staged structured nightly state already available"
        incoming = public_latest_night(json.loads(public))
        current = json.loads(path.read_bytes()) if path.exists() else {}
        incoming_runs = incoming["runs"]
        current_runs = current.get("runs", [])
        if not incoming_runs or (current_runs and
                datetime.fromisoformat(current_runs[0]["ts"]) >= datetime.fromisoformat(incoming_runs[0]["ts"])):
            return "staged legacy nightly state is current"
        public = (json.dumps(incoming, indent=1, sort_keys=True) + "\n").encode("utf-8")
        retained = "retained published legacy nightly state"
    else:
        incoming_order = state_order(public)
        retained = "retained published nightly state"
        if path.exists():
            current = path.read_bytes()
            current_order = state_order(current)
            staged = json.loads(current)
            published = json.loads(public)
            combined = merge_nightly_state(staged, published)
            if combined == staged:
                return "staged state is newer" if current_order > incoming_order else "staged state already current"
            if combined != published:
                public = json_bytes(combined)
                retained = "combined staged and published nightly state"
    path.write_bytes(public)
    write_review_page(root)
    create_manifest(root)
    verify_manifest(root, seal_registry=seal_registry, require_training=True)
    return retained


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--seal-registry", type=Path, required=True)
    args = parser.parse_args()
    print(carry_pages_state(args.bundle, seal_registry=args.seal_registry))


if __name__ == "__main__":
    main()
