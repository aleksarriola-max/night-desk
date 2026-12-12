"""Record the provenance and byte inventory of a generated replay bundle."""
import argparse
import hashlib
import json
import os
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
    args = parser.parse_args()
    if args.mode == "create":
        manifest = create_manifest(args.directory)
    else:
        manifest = verify_manifest(args.directory)
    print(f"{args.mode}: {len(manifest['files'])} replay bundle files")


if __name__ == "__main__":
    main()
