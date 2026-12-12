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
from nightdesk.market_capture import CALENDAR, MarketClosesPending, capture, fetch_market_document
from nightdesk.replay import timestamp
from nightdesk.scenario_capture import MicronReleasePending, micron_release_from_archive, read_seal
from scripts.build_replays import build_collection
from scripts.replay_bundle import create_manifest, verify_manifest, write_review_page
from scripts.restore_review_seals import reconcile_market, reconcile_release, restore_pinned_seals

SEAL_REGISTRY = ROOT / "examples/upcoming/verified-seals.json"


def review_identity(receipts):
    identity = {
        (seal["packet"]["scenario"]["ticker"], seal["packet"]["scenario"]["quarter"],
         seal["packet"]["scheduled_release"]["at"]) for seal in receipts.values()
    }
    if len(identity) != 1:
        raise ValueError("The registry must contain seals for the same Micron quarter and release")
    return identity.pop()


def review_status(disk, *, registry=SEAL_REGISTRY, now=None):
    """Read both pinned seals and the committed exhibit without writing to the disk."""
    inventory = json.loads(registry.read_bytes())
    receipts = {name: read_seal(disk, digest) for name, digest in inventory.items()}
    ticker, quarter, scheduled = review_identity(receipts)
    observed = now or datetime.now(timezone.utc)
    result = {"ticker": ticker, "quarter": quarter, "scheduled_at": scheduled,
              "observed_at": observed.isoformat(), "seals_checked": len(receipts)}
    try:
        release = json.loads(micron_release_from_archive(next(iter(receipts.values())), None, disk))
    except MicronReleasePending:
        status = "awaiting_scheduled_release" if observed < timestamp(scheduled) else "awaiting_sec_archive"
        return {**result, "status": status}
    source = release["sources"]["release"]
    return {**result, "status": "release_verified", "accession": source["accession"],
            "edgar_accepted_at": source["available"]}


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
        ticker, quarter, _ = review_identity(receipts)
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
    return {"status": "verified", "stage": stage, "ticker": ticker, "quarter": quarter,
            "accession": json.loads(raw)["sources"]["release"]["accession"],
            "seals_checked": len(receipts), "files_verified": len(manifest["files"]),
            "review": str(destination / "review.html")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("status", "release", "market"))
    parser.add_argument("destination", type=Path, nargs="?")
    parser.add_argument("--disk", help="Archil disk holding the pinned seals and SEC exhibit")
    parser.add_argument("--accession", help="select the EDGAR accession when multiple exhibits match")
    parser.add_argument("--calendar-document", type=Path, help="saved official Nasdaq market schedule")
    args = parser.parse_args()
    if args.stage != "market" and args.calendar_document:
        parser.error("--calendar-document applies to the market stage")
    if args.stage == "status" and (args.destination or args.accession):
        parser.error("status uses the pinned registry and takes no destination or accession")
    if args.stage != "status" and args.destination is None:
        parser.error("release and market require a destination")
    try:
        disk = archil_io.connect(args.disk, create=False)
        if args.stage == "status":
            result = review_status(disk)
        else:
            result = build_review(args.destination, disk, stage=args.stage, accession=args.accession,
                                  calendar_document=args.calendar_document)
    except (MicronReleasePending, MarketClosesPending) as exc:
        status = "awaiting_sec_archive" if isinstance(exc, MicronReleasePending) else "awaiting_market_closes"
        result = {"status": status, "stage": args.stage, "detail": str(exc)}
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
