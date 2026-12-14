"""Verify the published Pages files against the exact verified review bundle."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError

from scripts.carry_pages_nightly_state import LEGACY_FILE, STATE_FILE, fetch_public
from scripts.review_workspaces import WORKSPACE_SCRIPT_NAME


def wait_for_release(root, *, attempts=12, interval=5, fetch=fetch_public, pause=time.sleep):
    manifest = "bundle-manifest.json"
    filenames = [manifest, "review.html", "morning-brief.html", "proof.html"]
    requested = (
        "hero.html", "earnings-week.html", "sealed.html", "compare.html", "ask.html",
        "earnings-calendar.json", "replay-observations.json", WORKSPACE_SCRIPT_NAME, STATE_FILE, LEGACY_FILE,
        "scheduled-night-archil.json", "brief-reader-visibility.json", "brief-reader-visibility-repeat.json",
        "archil-incremental-sweep.json", "archil-incremental-sweep-repeat.json", "micron-scenario-forks.json",
        "micron-any-beat-pre-release-release-receipt.json", "micron-any-beat-pre-release-market-receipt.json",
    )
    filenames += [name for name in requested if (root / name).is_file()]
    expected = {name: (root / name).read_bytes() for name in filenames}
    pending = manifest
    for attempt in range(attempts):
        try:
            for pending in (*filenames, manifest):
                if fetch(pending) != expected[pending]:
                    break
            else:
                return attempt + 1
        except (HTTPError, URLError, TimeoutError):
            pass
        if attempt + 1 < attempts:
            pause(interval)
    raise RuntimeError(f"Public Pages did not return the exact staged review files; last unverified file: {pending}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    started = time.monotonic()
    attempts = wait_for_release(args.root)
    elapsed = time.monotonic() - started
    digest = sha256((args.root / "bundle-manifest.json").read_bytes()).hexdigest()
    summary = (f"Verified exact Pages release after {attempts} probes in {elapsed:.2f} s from verification start. "
               f"Bundle manifest SHA-256: `{digest}`.")
    requested_at = os.environ.get("NIGHTDESK_PAGES_REQUEST_EPOCH")
    if requested_at:
        summary += f" The first verified result was observed {time.time() - float(requested_at):.2f} s after deployment was requested."
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf-8") as handle:
            handle.write(summary + "\n")
    print(summary)


if __name__ == "__main__":
    main()
