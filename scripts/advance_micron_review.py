"""Build and verify one Micron review stage from the archived seals and public evidence."""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.market_capture import CALENDAR, capture, fetch_market_document
from nightdesk.scenario_capture import micron_release_from_archive
from scripts.build_replays import build_collection
from scripts.replay_bundle import create_manifest, verify_manifest, write_review_page
from scripts.restore_review_seals import reconcile_market, reconcile_release, restore_pinned_seals

SEAL_REGISTRY = ROOT / "examples/upcoming/verified-seals.json"


def build_review(destination, disk, *, stage, registry=SEAL_REGISTRY, accession=None,
                 calendar_document=None, fetch=fetch_market_document):
    """Promote only a complete verified directory. Keep an earlier stage intact."""
    destination = destination.resolve()
    if destination.exists():
        raise ValueError(f"Review directory already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    inventory = json.loads(registry.read_bytes())
    if not inventory:
        raise ValueError("The seal registry is empty")
    with TemporaryDirectory(prefix=".micron-review-", dir=destination.parent) as scratch:
        bundle = Path(scratch) / "bundle"
        bundle.mkdir()
        receipts = restore_pinned_seals(bundle, inventory, disk, verbose=False)
        anchor = next(iter(receipts.values()))
        scenario = anchor["packet"]["scenario"]
        identity = scenario["ticker"], scenario["quarter"]
        if any((seal["packet"]["scenario"]["ticker"], seal["packet"]["scenario"]["quarter"]) != identity
               for seal in receipts.values()):
            raise ValueError("The registry must contain seals for the same Micron quarter")
        raw = micron_release_from_archive(anchor, accession, disk)
        if stage == "market":
            documents = Path(scratch) / "documents"
            documents.mkdir()

            def retain(url):
                data = calendar_document.read_bytes() if calendar_document and url == CALENDAR else fetch(url)
                (documents / hashlib.sha256(data).hexdigest()).write_bytes(data)
                return data

            market = capture(json.loads(raw), now=datetime.now(timezone.utc), fetch=retain,
                             use_calendar=calendar_document is not None)
            reconcile_market(bundle, receipts, raw, market, documents, disk)
        elif stage == "release":
            reconcile_release(bundle, receipts, raw, disk)
        else:
            raise ValueError(f"Unknown Micron review stage: {stage}")
        build_collection(ROOT / "examples", bundle)
        write_review_page(bundle)
        create_manifest(bundle)
        manifest = verify_manifest(bundle, seal_registry=registry)
        bundle.rename(destination)
    return {"stage": stage, "ticker": identity[0], "quarter": identity[1],
            "accession": json.loads(raw)["sources"]["release"]["accession"],
            "seals_checked": len(receipts), "files_verified": len(manifest["files"]),
            "review": str(destination / "review.html")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("release", "market"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--disk", help="Archil disk holding the pinned seals and SEC exhibit")
    parser.add_argument("--accession", help="select the EDGAR accession when multiple exhibits match")
    parser.add_argument("--calendar-document", type=Path, help="saved official Nasdaq market schedule")
    args = parser.parse_args()
    if args.stage == "release" and args.calendar_document:
        parser.error("--calendar-document applies to the market stage")
    try:
        disk = archil_io.connect(args.disk, create=False)
        result = build_review(args.destination, disk, stage=args.stage, accession=args.accession,
                              calendar_document=args.calendar_document)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
