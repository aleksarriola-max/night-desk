"""Record the provenance and byte inventory of a generated replay bundle."""
import argparse
import hashlib
import json
import os
from html import escape
from pathlib import Path

MANIFEST = "bundle-manifest.json"


def inventory(root):
    if not root.is_dir():
        raise ValueError("Replay bundle directory does not exist")
    result = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(f"Unexpected link in bundle: {relative}")
        if path.is_file() and relative != MANIFEST:
            raw = path.read_bytes()
            result[relative] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    if not result:
        raise ValueError("Replay bundle contains no files")
    return result


def write_review_page(root):
    comparison = root / "compare.html"
    if not comparison.is_file():
        raise ValueError("The replay comparison is required for the review page")
    study = json.loads((root / "return-study.json").read_text(encoding="utf-8"))
    count = int(study["input_cases"])
    evaluated = int(study["paired_folds"])
    result = f"{evaluated} events can be scored across both methods."
    if not evaluated:
        result = "The sample has no events with ranges from both methods to score."
    receipts = (
        ("sec-exhibit-receipt.json", "SEC figures and disclosure lines"),
        ("consensus-receipts.json", "Pre-release EPS estimates and timestamps"),
        ("market-close-receipt.json", "Equity and benchmark closing rows"),
        ("transcript-receipts.json", "Transcript page verification"),
        ("transcript-archive-receipt.json", "Transcript receipts recovered from Archil"),
        ("publication-recovery-receipt.json", "Interrupted publication recovery"),
        ("sec-night-shift-receipt.json", "EDGAR night shift and retry"),
    )
    links = "".join(
        f'<li><a href="{escape(name)}">{escape(label)}</a></li>'
        if (root / name).is_file() else f"<li>{escape(label)} (not included in this run)</li>"
        for name, label in receipts
    )
    (root / "review.html").write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Review Night Desk</title>
<style>
:root {{color-scheme:dark;background:#161310;color:#f8eee1;font:18px/1.55 system-ui,sans-serif}}
main {{width:min(42rem,calc(100% - 2rem));margin:clamp(1rem,6vw,4rem) auto}}
h1 {{font:normal clamp(2.5rem,7vw,4rem) Georgia,serif;line-height:1.05}}
a {{color:#ffd68c;text-underline-offset:.18em}} a:focus-visible {{outline:3px solid currentColor;outline-offset:4px}}
li {{margin:.45rem 0}}
</style></head><body><main>
<h1>Review Night Desk</h1>
<p>Follow NVIDIA, AMD and Broadcom earnings from the pre-release cutoff to the next market close and the available call evidence.</p>
<p><a href="compare.html">Compare {count} earnings events</a></p>
<h2>Scenario evaluation</h2>
<p>{result} <a href="return-study.json">See the walk-forward study</a>.</p>
<h2>Verification receipts</h2>
<ul>{links}</ul>
<p><a href="{MANIFEST}">Bundle manifest with the workflow run, commit and file hashes</a></p>
</main></body></html>
""", encoding="utf-8")


def create_manifest(root):
    files = inventory(root)
    run_id = os.environ.get("GITHUB_RUN_ID")
    repo = os.environ.get("GITHUB_REPOSITORY")
    manifest = {
        "schema": 1,
        "workflow": {
            "repository": repo,
            "tested_commit": os.environ.get("GITHUB_SHA"),
            "pull_request_head": os.environ.get("NIGHTDESK_PR_HEAD"),
            "run": f"https://github.com/{repo}/actions/runs/{run_id}" if repo and run_id else None,
        },
        "files": files,
    }
    (root / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def verify_manifest(root):
    manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    expected, actual = manifest["files"], inventory(root)
    if manifest["schema"] != 1:
        raise ValueError("Unsupported replay bundle manifest")
    mismatched = sorted(name for name in expected.keys() | actual.keys()
                        if expected.get(name) != actual.get(name))
    if mismatched:
        raise ValueError("Replay bundle files changed: " + ", ".join(mismatched))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("create", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--review-page", action="store_true", help="include the offline review page when creating")
    args = parser.parse_args()
    if args.mode == "create":
        if args.review_page:
            write_review_page(args.directory)
        manifest = create_manifest(args.directory)
    else:
        manifest = verify_manifest(args.directory)
    print(f"{args.mode}: {len(manifest['files'])} replay bundle files")


if __name__ == "__main__":
    main()
