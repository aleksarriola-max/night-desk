"""Validate GitHub's workflow attempt metadata before downloading a nightly artifact."""
import argparse
import json
from pathlib import Path

from nightdesk.public_nightly import checked_id


def verified_commit(attempt, *, repository, run_id, run_attempt):
    expected = {
        "id": int(run_id),
        "run_attempt": int(run_attempt),
        "path": ".github/workflows/nightly.yml",
        "head_branch": "main",
        "status": "completed",
        "conclusion": "success",
    }
    if (any(attempt.get(key) != value for key, value in expected.items())
            or attempt.get("event") not in {"schedule", "workflow_dispatch"}
            or (attempt.get("head_repository") or {}).get("full_name") != repository
            or (attempt.get("repository") or {}).get("full_name") != repository):
        raise ValueError("Expected a successful Night Shift attempt on this repository's main branch")
    return checked_id(attempt.get("head_sha"), r"[a-f0-9]{40}", "producer commit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt", required=True)
    args = parser.parse_args()
    print(verified_commit(json.loads(args.metadata.read_bytes()), repository=args.repo,
                          run_id=args.run_id, run_attempt=args.attempt))


if __name__ == "__main__":
    main()
