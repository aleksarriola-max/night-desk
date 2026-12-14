"""Build and verify the curated replay collection in cutoff order."""
import argparse
import json
import re
import sys
from os.path import relpath
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nightdesk import archil_io
from nightdesk.replay import phases, timestamp, verify_phases
from nightdesk.replay_site import write_replay_comparison, write_replay_site
from nightdesk.return_study import threshold_sensitivity, validate
from nightdesk.research_checks import evaluate_checks


CASE_NAME = re.compile(r"[a-z0-9]+-fy[0-9]{2}q[1-4]\.json")
SHOWCASE = "nvda-fy27q3"


def build_collection(source, destination, disk=None):
    cases = []
    for path in source.iterdir():
        if path.is_file() and CASE_NAME.fullmatch(path.name):
            raw = path.read_bytes()
            cutoff = timestamp(json.loads(raw.decode("utf-8-sig"))["cutoff"])
            cases.append((cutoff, path, raw))
    cases.sort()
    if not cases:
        raise ValueError("No replay cases were found")
    primary = next((path for _, path, _ in cases if path.stem == SHOWCASE), cases[-1][1])

    bundles, completed, history, cases_index = [], [], [], []
    for cutoff, path, raw in cases:
        is_showcase = path.stem == SHOWCASE
        case_dir = destination if path == primary else destination / path.stem
        if disk is None:
            result = phases(raw)
        else:
            digest = archil_io.store_replay(disk, raw)
            result = archil_io.run_replay(disk, digest)
            if is_showcase and archil_io.run_replay(disk, digest) != result:
                raise ValueError("Independent Archil execs disagree on the showcase replay")
        published = case_dir / "replay.json"
        earlier = [previous for known_cutoff, previous in history if known_cutoff < cutoff]
        history_links = {
            entry["input_sha256"]: Path(relpath(destination / Path(entry["replay"]).with_name("market.html"), case_dir)).as_posix()
            for entry in cases_index
        }
        write_replay_site(result, case_dir, earlier, case_input=raw, history_links=history_links)
        case_input = case_dir / "input.json"
        report = json.loads(published.read_text(encoding="utf-8"))
        verify_phases(raw, report)
        bundles.append(published)
        completed.append(report[-1])
        cases_index.append({
            "case": path.stem, "input_sha256": report[0]["input_sha256"],
            "replay": published.relative_to(destination).as_posix(),
            "input": case_input.relative_to(destination).as_posix(),
        })
        history.append((cutoff, path))

    write_replay_comparison(bundles, destination / "compare.html")
    (destination / "return-study.json").write_text(
        json.dumps(validate(completed), indent=2) + "\n", encoding="utf-8", newline="\n",
    )
    (destination / "return-threshold-study.json").write_text(
        json.dumps(threshold_sensitivity(completed), indent=2) + "\n", encoding="utf-8", newline="\n",
    )
    (destination / "replay-cases.json").write_text(
        json.dumps(cases_index, indent=2) + "\n", encoding="utf-8", newline="\n",
    )
    checks_source = source / "research-checks.json"
    if checks_source.is_file():
        checks_input = checks_source.read_bytes()
        (destination / "research-checks-input.json").write_bytes(checks_input)
        specifications = json.loads(checks_input)
        by_case = {entry["case"]: report for entry, report in zip(cases_index, completed, strict=True)}
        (destination / "research-checks.json").write_text(
            json.dumps(evaluate_checks(specifications, by_case), indent=2) + "\n", encoding="utf-8", newline="\n",
        )
    for version in (source / "upcoming" / "training-versions").glob("*.json"):
        archived = destination / "training-versions" / version.name
        archived.parent.mkdir(exist_ok=True)
        archived.write_bytes(version.read_bytes())
    return len(bundles)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--local", action="store_true", help="compute the same replays locally")
    parser.add_argument("--with-pinned-seals", action="store_true",
                        help="include the public Micron receipts and verify the local review bundle")
    parser.add_argument("--nightly-state", type=Path,
                        help="include an already promoted public nightly state in the local review")
    parser.add_argument("--earnings-calendar", type=Path, help="include a reviewed calendar candidate")
    args = parser.parse_args()
    if args.earnings_calendar and not args.with_pinned_seals:
        parser.error("--earnings-calendar requires --with-pinned-seals")
    if args.nightly_state and not args.with_pinned_seals:
        parser.error("--nightly-state requires --with-pinned-seals")
    if args.with_pinned_seals and not args.local:
        parser.error("--with-pinned-seals requires --local")
    examples = ROOT / "examples"
    disk = None if args.local else archil_io.connect()
    count = build_collection(examples, args.destination, disk=disk)
    if args.with_pinned_seals:
        from scripts.replay_bundle import create_manifest, verify_bundle_seals, verify_manifest, write_review_page

        receipt_directory = examples / "upcoming"
        registry = receipt_directory / "verified-seals.json"
        verify_bundle_seals(receipt_directory, registry)
        for name in json.loads(registry.read_bytes()):
            (args.destination / name).write_bytes((receipt_directory / name).read_bytes())
        market_receipt = examples / "nvda-market-close-receipt.json"
        (args.destination / "market-close-receipt.json").write_bytes(market_receipt.read_bytes())
        if args.nightly_state:
            (args.destination / "nightly-state.json").write_bytes(args.nightly_state.read_bytes())
        if args.earnings_calendar:
            from scripts.review_workspaces import load_calendar

            load_calendar(args.earnings_calendar)
            (args.destination / "earnings-calendar.json").write_bytes(args.earnings_calendar.read_bytes())
        write_review_page(args.destination)
        create_manifest(args.destination)
        manifest = verify_manifest(args.destination, seal_registry=registry, require_training=True)
        print(f"Verified {len(manifest['files'])} review files and the pinned Micron receipts.")
    source = "locally" if args.local else "in fresh Archil execs"
    print(f"Verified {count} replays {source}.")
