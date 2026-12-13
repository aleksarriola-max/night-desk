"""Stage a nightly update over a verified review bundle without changing its source."""
import argparse
import json
import os
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from nightdesk.promote_nightly import promote
from scripts.replay_bundle import create_manifest, verify_manifest, write_review_page


def stage_review(baseline, artifact, destination, *, seal_registry, **provenance):
    if destination.exists():
        raise FileExistsError(destination)
    if baseline.resolve() in destination.resolve().parents:
        raise ValueError("Stage the updated bundle outside the baseline directory")
    baseline_manifest = verify_manifest(baseline, seal_registry=seal_registry, require_training=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix="night-desk-stage-") as directory:
        candidate = Path(directory) / "review"
        copytree(baseline, candidate)
        outcome = promote(artifact, candidate / "nightly-state.json", **provenance)
        if outcome == "stale":
            raise ValueError("Nightly artifact is older than the verified baseline")
        if outcome == "promoted":
            write_review_page(candidate)
            create_manifest(candidate)
        manifest = verify_manifest(candidate, seal_registry=seal_registry, require_training=True)
        old_seals = {name: digest for name, digest in baseline_manifest["files"].items()
                     if name.endswith("-pre-release-seal.json")}
        if any(manifest["files"].get(name) != digest for name, digest in old_seals.items()):
            raise ValueError("Staging changed a pinned pre-release seal")
        os.replace(candidate, destination)
        return outcome, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--seal-registry", type=Path, required=True)
    for flag in ("manifest-sha256", "commit", "run-id", "run-attempt"):
        parser.add_argument("--" + flag, required=True)
    args = parser.parse_args()
    outcome, manifest = stage_review(
        args.baseline, args.artifact, args.destination, seal_registry=args.seal_registry,
        manifest_sha256=args.manifest_sha256, commit=args.commit, run_id=args.run_id, run_attempt=args.run_attempt,
    )
    state = json.loads((args.destination / "nightly-state.json").read_bytes())
    print(f'{outcome}: {len(manifest["files"])} verified files, nightly run {state["latest_run"]["run_id"]}')


if __name__ == "__main__":
    main()
