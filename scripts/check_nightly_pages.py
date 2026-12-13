"""Poll the public Pages release until its two nightly views match the staged bundle."""
import argparse
from pathlib import Path
import time
from urllib.error import HTTPError, URLError

from scripts.carry_pages_nightly_state import STATE_FILE, fetch_public


def wait_for_release(root, *, attempts=12, interval=5, fetch=fetch_public, pause=time.sleep):
    filenames = ("bundle-manifest.json", STATE_FILE, "morning-brief.html", "review.html")
    expected = {name: (root / name).read_bytes() for name in filenames}
    for attempt in range(attempts):
        try:
            if all(fetch(name) == raw for name, raw in expected.items()):
                return attempt + 1
        except (HTTPError, URLError, TimeoutError):
            pass
        if attempt + 1 < attempts:
            pause(interval)
    raise RuntimeError("Public Pages did not return the exact staged nightly state and views")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    attempts = wait_for_release(args.root)
    print(f"Verified exact public release after {attempts} probes.")


if __name__ == "__main__":
    main()
