"""Restore the pinned public research seals for the offline review package."""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.scenario_capture import read_seal, reconcile, verify_seal


def reconcile_available(destination, receipts, outcomes, disk):
    cases = {}
    for path in sorted(outcomes.glob("*-fy??q?.json")):
        raw = path.read_bytes()
        case = json.loads(raw.decode("utf-8-sig"))
        key = case["ticker"], case["quarter"]
        if key in cases:
            raise ValueError(f"Duplicate replay for {' '.join(key)}")
        cases[key] = raw
    for name, receipt in receipts.items():
        scenario = receipt["packet"]["scenario"]
        key = scenario["ticker"], scenario["quarter"]
        if key not in cases:
            continue
        result = reconcile(receipt, cases[key], disk=disk)
        path = destination / name.replace("-seal.json", "-outcome.json")
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"Reconciled {name}")


def reconcile_release(destination, receipts, raw, disk):
    case = json.loads(raw)
    matching = {name: seal for name, seal in receipts.items() if (case["ticker"], case["quarter"]) == (
        seal["packet"]["scenario"]["ticker"], seal["packet"]["scenario"]["quarter"])}
    if not matching:
        raise ValueError("The release does not match a pinned seal")
    if case.get("market_window"):
        raise ValueError("The release-stage input must precede market reconciliation")
    results = {name: reconcile(seal, raw, disk=disk, release_only=True) for name, seal in matching.items()}
    release = case["sources"]["release"]
    if release.get("timing_basis") == "sec_filing_acceptance":
        from scripts.replay_bundle import RELEASE_EVIDENCE, render_release_evidence

        manifest = f'corpus/MU/exhibits/{release["accession"]}.json'
        exhibits = {Path(key).name: disk.get_object(key) for key in (manifest, release["archive_path"])}
        shared = destination / "sealed-release"
        shared.mkdir(parents=True, exist_ok=True)
        for name, content in exhibits.items():
            (shared / name).write_bytes(content)
        evidence = render_release_evidence(destination, next(iter(results.values())))
        (destination / RELEASE_EVIDENCE).write_text(evidence, encoding="utf-8", newline="\n")
    for name, result in results.items():
        (destination / name.replace("-seal.json", "-release-input.json")).write_bytes(raw)
        (destination / name.replace("-seal.json", "-release-receipt.json")).write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    return matching


def reconcile_market(destination, receipts, release_raw, market, documents, disk):
    from nightdesk.market_capture import market_documents, verify_documents
    from nightdesk.scenario_capture import complete_market_replay

    verify_documents(json.loads(release_raw), market, documents)
    completed = complete_market_replay(release_raw, market)
    matching = reconcile_release(destination, receipts, release_raw, disk)
    results = {name: reconcile(seal, completed, disk=disk) for name, seal in matching.items()}
    shared = destination / "sealed-market"
    retained = shared / "documents"
    retained.mkdir(parents=True, exist_ok=True)
    for digest in set(market_documents(market).values()):
        (retained / digest).write_bytes((documents / digest).read_bytes())
    (shared / "market.json").write_text(json.dumps(market, indent=2) + "\n", encoding="utf-8", newline="\n")
    for name, result in results.items():
        result["checked_market_documents"] = True
        (destination / name.replace("-seal.json", "-market-receipt.json")).write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")


def restore_pinned_seals(destination, inventory, disk, *, verbose=True):
    receipts = {}
    for name, digest in inventory.items():
        if not re.fullmatch(r"[a-z0-9-]+-pre-release-seal\.json", name):
            raise ValueError(f"Unexpected seal filename {name}")
        path = destination / name
        if path.is_file():
            receipt = json.loads(path.read_bytes())
            archive_path = verify_seal(receipt, disk=disk)
            if Path(archive_path).stem != digest:
                raise ValueError(f"Existing receipt does not match the pinned seal for {name}")
        else:
            receipt = read_seal(disk, digest)
            path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
            if verbose:
                print(f"Restored {name}")
        receipts[name] = receipt
    return receipts


def restore(destination, outcomes, release_only=None, market_receipt=None, market_documents=None):
    inventory = json.loads((ROOT / "examples/upcoming/verified-seals.json").read_bytes())
    disk = archil_io.connect(create=False)
    receipts = restore_pinned_seals(destination, inventory, disk)
    reconcile_available(destination, receipts, outcomes, disk)
    if market_receipt is not None:
        reconcile_market(destination, receipts, release_only.read_bytes(), json.loads(market_receipt.read_bytes()),
                         market_documents, disk)
    elif release_only is not None:
        reconcile_release(destination, receipts, release_only.read_bytes(), disk)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--outcomes", type=Path, default=ROOT / "examples")
    parser.add_argument("--release-only", type=Path, help="include a verified release before the market closes")
    parser.add_argument("--market-receipt", type=Path, help="add the completed market stage to the verified release")
    parser.add_argument("--market-documents", type=Path, help="retained source documents for the market receipt")
    args = parser.parse_args()
    if (args.market_receipt or args.market_documents) and not (args.release_only and args.market_receipt and args.market_documents):
        parser.error("market reconciliation requires --release-only, --market-receipt and --market-documents")
    restore(args.destination, args.outcomes, args.release_only, args.market_receipt, args.market_documents)
