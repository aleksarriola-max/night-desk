"""Build and verify one Micron review stage from the archived seals and public evidence."""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "remote"))
from nd_filings import html_to_text
from nightdesk import archil_io
from nightdesk.market_capture import (
    CALENDAR, CALENDAR_CANONICAL, EASTERN, MarketClosesPending, NasdaqCalendarUnavailable, capture,
    expected_market_closes, fetch_market_document, read_nasdaq_calendar,
)
from nightdesk.replay import timestamp
from nightdesk.scenario_capture import MicronReleasePending, micron_release_from_archive, micron_release_period, read_seal
from scripts.build_replays import build_collection
from scripts.replay_bundle import PUBLIC_EXHIBIT, create_manifest, verify_manifest, verify_public_exhibit, write_review_page
from scripts.restore_review_seals import reconcile_market, reconcile_release, restore_pinned_seals

SEAL_REGISTRY = ROOT / "examples/upcoming/verified-seals.json"
PUBLIC_SCENARIO = ROOT / "examples/upcoming/mu-fy27q1.json"


def review_identity(receipts):
    identity = {
        (seal["packet"]["scenario"]["ticker"], seal["packet"]["scenario"]["quarter"],
         seal["packet"]["scheduled_release"]["at"]) for seal in receipts.values()
    }
    if len(identity) != 1:
        raise ValueError("The registry must contain seals for the same Micron quarter and release")
    return identity.pop()


def fetch_edgar(url):
    contact = os.environ.get("SEC_CONTACT")
    if not contact:
        raise ValueError("Set SEC_CONTACT to identify your EDGAR requests")
    request = Request(url, headers={"User-Agent": "NightDesk verification " + contact})
    with urlopen(request, timeout=20) as response:
        if response.geturl() != url:
            raise ValueError("EDGAR returned an unexpected redirect")
        raw = response.read(5_000_001)
    if len(raw) > 5_000_000:
        raise ValueError("EDGAR returned an oversized document")
    return raw


def find_micron_edgar_release(quarter, scheduled, observed, fetch=fetch_edgar):
    """Identify the quarterly EX-99.1 on EDGAR before the Archil shift sees it."""
    from bs4 import BeautifulSoup

    period = re.fullmatch(r"Q([1-4]) FY(20[0-9]{2})", quarter)
    if period is None:
        raise ValueError("Expected a Micron fiscal quarter")
    submissions = "https://data.sec.gov/submissions/CIK0000723125.json"
    recent = json.loads(fetch(submissions))["filings"]["recent"]
    candidates = []
    for accession, form, items, stamp in zip(
        recent["accessionNumber"], recent["form"], recent["items"], recent["acceptanceDateTime"], strict=True,
    ):
        if form != "8-K" or "2.02" not in {item.strip() for item in items.split(",")}:
            continue
        accepted = timestamp(stamp)
        if scheduled <= accepted <= observed and re.fullmatch(r"0000723125-[0-9]{2}-[0-9]{6}", accession):
            candidates.append((accession, accepted))
    if len(candidates) > 12:
        raise ValueError("Too many Micron earnings filings for automatic lookup")
    matches = []
    for accession, accepted in candidates:
        folder = f"/Archives/edgar/data/723125/{accession.replace('-', '')}"
        index = f"https://www.sec.gov{folder}/{accession}-index.htm"
        raw = fetch(index)
        exhibits = set()
        for row in BeautifulSoup(raw, "html.parser").select("table tr"):
            cells = row.find_all("td")
            if len(cells) < 4 or cells[3].get_text(strip=True).upper() != "EX-99.1":
                continue
            link = cells[2].find("a", href=True)
            if link and re.fullmatch(rf"{re.escape(folder)}/[A-Za-z0-9_.-]+\.html?", link["href"], re.IGNORECASE):
                exhibits.add(link["href"])
        for path in sorted(exhibits):
            exhibit = f"https://www.sec.gov{path}"
            exhibit_raw = fetch(exhibit)
            body = html_to_text(exhibit_raw)
            result_period = micron_release_period(period, " ".join(body.split()))
            if not result_period:
                continue
            matches.append({"accession": accession, "edgar_accepted_at": accepted.isoformat(),
                            "edgar_index": index, "edgar_exhibit": exhibit,
                            "index_sha256": hashlib.sha256(raw).hexdigest(),
                            "exhibit_sha256": hashlib.sha256(exhibit_raw).hexdigest(),
                            "exhibit_text_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
                            "fiscal_period_end": datetime.strptime(result_period.group(1), "%B %d, %Y").date().isoformat()})
    if len(matches) > 1:
        raise ValueError("Multiple EDGAR exhibits match the Micron quarter")
    return matches[0] if matches else None


def planned_market_window(cutoff, *, fetch):
    """Preview the close window if acceptance follows the scheduled cutoff."""
    assumed_release = (cutoff + timedelta(seconds=1)).astimezone(EASTERN)
    raw_calendar = read_nasdaq_calendar(fetch, year=assumed_release.year)
    first, last = expected_market_closes(assumed_release, raw_calendar)
    return {
        "status": "awaiting_release_acceptance",
        "basis": "assumes_release_after_scheduled_close",
        "before_close": first.isoformat(),
        "after_close": last.isoformat(),
        "calendar_source": CALENDAR,
        "calendar_sha256": hashlib.sha256(raw_calendar).hexdigest(),
    }


def market_status(release_at, observed, *, fetch):
    """Distinguish scheduled closes from observed source inputs."""
    release = timestamp(release_at).astimezone(EASTERN)
    raw_calendar = read_nasdaq_calendar(fetch, year=release.year)
    first, last = expected_market_closes(release, raw_calendar)
    window = {"before_close": first.isoformat(), "after_close": last.isoformat(),
              "calendar_source": CALENDAR, "calendar_sha256": hashlib.sha256(raw_calendar).hexdigest()}
    if observed < last:
        return {**window, "status": "awaiting_next_regular_close"}

    def retained_fetch(url):
        return raw_calendar if url == CALENDAR else fetch(url)

    case = {"ticker": "MU", "benchmark": "Nasdaq Composite",
            "sources": {"release": {"available": release_at}}}
    try:
        result = capture(case, now=observed, fetch=retained_fetch, use_calendar=True)
    except MarketClosesPending as exc:
        return {**window, "status": "awaiting_market_closes", "detail": str(exc),
                "missing_closes": exc.missing_closes}
    if any(result["window"][key] != window[key] for key in ("before_close", "after_close")):
        raise ValueError("Published price window disagrees with the scheduled Nasdaq window")
    return {**window, "status": "market_inputs_available", "source_rows": result["source_rows"]}


def market_status_or_unavailable(check, *args, fetch):
    """Keep independently established release status when only the Nasdaq calendar is unavailable."""
    try:
        return check(*args, fetch=fetch)
    except NasdaqCalendarUnavailable as error:
        return {"status": "calendar_unavailable", "calendar_source": CALENDAR, "detail": str(error)}


def public_status(*, now=None, edgar_fetch=fetch_edgar, market_fetch=None):
    """Check release evidence independently of the archival and seal state."""
    scenario = json.loads(PUBLIC_SCENARIO.read_bytes())
    schedule = scenario["scheduled_release"]
    observed = now or datetime.now(timezone.utc)
    cutoff = timestamp(schedule["at"])
    result = {
        "scope": "public_release", "ticker": scenario["ticker"], "quarter": scenario["quarter"],
        "scheduled_at": schedule["at"], "schedule_source": schedule["url"],
        "timing_basis": schedule["timing_basis"], "observed_at": observed.isoformat(),
        "archive_status": "unchecked", "seals_checked": 0,
    }
    if observed < cutoff:
        if market_fetch is not None:
            result["market"] = market_status_or_unavailable(planned_market_window, cutoff, fetch=market_fetch)
        return {**result, "status": "awaiting_scheduled_release"}
    candidate = find_micron_edgar_release(scenario["quarter"], cutoff, observed, fetch=edgar_fetch)
    if candidate is None:
        return {**result, "status": "awaiting_edgar_release"}
    result.update(status="edgar_release_found", **candidate)
    if market_fetch is not None:
        result["market"] = market_status_or_unavailable(market_status, candidate["edgar_accepted_at"], observed, fetch=market_fetch)
    return result


def review_status(disk, *, registry=SEAL_REGISTRY, now=None, edgar_fetch=None, market_fetch=None):
    """Read both pinned seals and the committed exhibit without writing to the disk."""
    inventory = json.loads(registry.read_bytes())
    receipts = {name: read_seal(disk, digest) for name, digest in inventory.items()}
    ticker, quarter, scheduled = review_identity(receipts)
    observed = now or datetime.now(timezone.utc)
    result = {"ticker": ticker, "quarter": quarter, "scheduled_at": scheduled,
              "observed_at": observed.isoformat(), "seals_checked": len(receipts)}
    scheduled_at = timestamp(scheduled)
    if observed < scheduled_at:
        if market_fetch is not None:
            result["market"] = market_status_or_unavailable(planned_market_window, scheduled_at, fetch=market_fetch)
        return {**result, "status": "awaiting_scheduled_release"}
    try:
        release = json.loads(micron_release_from_archive(next(iter(receipts.values())), None, disk))
        source = release["sources"]["release"]
        if timestamp(source["available"]) > observed:
            raise MicronReleasePending("Archived release is after the observation time")
    except MicronReleasePending:
        if edgar_fetch is None:
            return {**result, "status": "awaiting_sec_archive"}
        candidate = find_micron_edgar_release(quarter, scheduled_at, observed, fetch=edgar_fetch)
        if candidate is None:
            return {**result, "status": "awaiting_edgar_release"}
        result.update(status="awaiting_sec_archive", **candidate)
        if market_fetch is not None:
            result["market"] = market_status_or_unavailable(market_status, candidate["edgar_accepted_at"], observed, fetch=market_fetch)
        return result
    result.update(status="release_verified", accession=source["accession"], edgar_accepted_at=source["available"])
    if edgar_fetch is not None:
        candidate = find_micron_edgar_release(quarter, scheduled_at, observed, fetch=edgar_fetch)
        if candidate is None:
            result["edgar_corroboration"] = "awaiting_edgar_release"
        else:
            if (candidate["accession"] != source["accession"]
                    or candidate["edgar_exhibit"] != source["url"]
                    or candidate["exhibit_text_sha256"] != source["archive_sha256"]
                    or timestamp(candidate["edgar_accepted_at"]) != timestamp(source["available"])
                    or candidate["fiscal_period_end"] != release["quarter_end"]):
                raise ValueError("Public EDGAR release differs from the archived Micron exhibit")
            result.update(edgar_corroboration="confirmed", edgar=candidate)
    if market_fetch is not None:
        result["market"] = market_status_or_unavailable(market_status, source["available"], observed, fetch=market_fetch)
    return result


def verify_existing_review(destination, *, stage, registry, accession=None, calendar_document=None, require_public_exhibit=False):
    """Reuse a completed directory only when it verifies for the requested stage and inputs."""
    manifest = verify_manifest(destination, seal_registry=registry)
    seal_names = json.loads(registry.read_bytes())
    seals = {name: json.loads((destination / name).read_bytes()) for name in seal_names}
    ticker, quarter, _ = review_identity(seals)
    release_names = [name.replace("-seal.json", "-release-receipt.json") for name in seals]
    market_names = [name.replace("-seal.json", "-market-receipt.json") for name in seals]
    files = manifest["files"]
    if "review.html" not in files or not all(name in files for name in release_names):
        raise ValueError("Existing review has no verified release stage")
    has_public_exhibit = PUBLIC_EXHIBIT in files
    if require_public_exhibit and not has_public_exhibit:
        raise ValueError("Existing review lacks the public SEC exhibit")
    has_market = all(name in files for name in market_names)
    if has_market != (stage == "market"):
        raise ValueError("Existing review is for a different stage")
    releases = [json.loads((destination / name).read_bytes())["actual_release"] for name in release_names]
    release = releases[0]
    if any(row != release for row in releases[1:]):
        raise ValueError("Existing reviews must use the same release for every seal")
    if accession is not None and release["accession"] != accession:
        raise ValueError("Existing review is for a different EDGAR accession")
    if calendar_document is not None:
        market = json.loads((destination / "sealed-market/market.json").read_bytes())
        if market["sources"]["calendar"]["sha256"] != hashlib.sha256(calendar_document.read_bytes()).hexdigest():
            raise ValueError("Existing review uses a different Nasdaq calendar document")
    return {"status": "verified", "stage": stage, "ticker": ticker, "quarter": quarter,
            "accession": release["accession"], "seals_checked": len(seals),
            "files_verified": len(files), "public_exhibit_checked": has_public_exhibit, "review": str(destination / "review.html"), "reused": True}


def build_review(destination, disk, *, stage, registry=SEAL_REGISTRY, accession=None,
                 calendar_document=None, fetch=fetch_market_document, edgar_fetch=None):
    """Promote only a complete verified directory. Keep an earlier stage intact."""
    destination = destination.resolve()
    if destination.exists():
        return verify_existing_review(destination, stage=stage, registry=registry, accession=accession,
                                      calendar_document=calendar_document, require_public_exhibit=edgar_fetch is not None)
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
        source = json.loads(raw)["sources"]["release"]
        verified_accession = source["accession"]
        if edgar_fetch is not None:
            public_raw = edgar_fetch(source["url"])
            verify_public_exhibit(public_raw, source)
            (bundle / PUBLIC_EXHIBIT).write_bytes(public_raw)
        if stage == "market":
            documents = Path(scratch) / "documents"
            documents.mkdir()
            saved_calendar = calendar_document.read_bytes() if calendar_document else None

            def retain(url):
                data = (saved_calendar if saved_calendar is not None and url in (CALENDAR, CALENDAR_CANONICAL)
                        else fetch(url))
                (documents / hashlib.sha256(data).hexdigest()).write_bytes(data)
                return data

            market = capture(json.loads(raw), now=datetime.now(timezone.utc), fetch=retain, use_calendar=True)
            reconcile_market(bundle, receipts, raw, market, documents, disk)
        elif stage == "release":
            reconcile_release(bundle, receipts, raw, disk)
        else:
            raise ValueError(f"Unknown Micron review stage: {stage}")
        build_collection(ROOT / "examples", bundle)
        write_review_page(bundle)
        create_manifest(bundle)
        manifest = verify_manifest(bundle, seal_registry=registry)
        try:
            bundle.rename(destination)
        except OSError:
            if not destination.exists():
                raise
            return verify_existing_review(destination, stage=stage, registry=registry, accession=verified_accession,
                                          calendar_document=calendar_document, require_public_exhibit=edgar_fetch is not None)
    return {"status": "verified", "stage": stage, "ticker": ticker, "quarter": quarter,
            "accession": verified_accession,
            "seals_checked": len(receipts), "files_verified": len(manifest["files"]),
            "public_exhibit_checked": edgar_fetch is not None,
            "review": str(destination / "review.html")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("status", "release", "market"))
    parser.add_argument("destination", type=Path, nargs="?")
    parser.add_argument("--disk", help="Archil disk holding the pinned seals and SEC exhibit")
    parser.add_argument("--accession", help="select the EDGAR accession when multiple exhibits match")
    parser.add_argument("--calendar-document", type=Path, help="saved official Nasdaq market schedule")
    parser.add_argument("--check-edgar", action="store_true", help="cross-check the public EDGAR release and retain its HTML when building a review")
    parser.add_argument("--check-market", action="store_true", help="check the expected closing window and availability of market inputs")
    parser.add_argument("--public", action="store_true", help="check the public announcement and EDGAR without Archil")
    args = parser.parse_args()
    if args.public and (args.stage != "status" or args.disk or args.check_edgar):
        parser.error("--public applies to status and already includes the EDGAR check after the cutoff")
    if args.stage != "status" and args.check_market:
        parser.error("--check-market applies to status")
    if args.stage != "market" and not args.check_market and args.calendar_document:
        parser.error("--calendar-document applies to market or status --check-market")
    if args.stage == "status" and (args.destination or args.accession):
        parser.error("status uses the pinned registry and takes no destination or accession")
    if args.stage != "status" and args.destination is None:
        parser.error("release and market require a destination")
    try:
        archil_io.load_env()

        def fetch_status_document(url):
            if args.calendar_document and url in (CALENDAR, CALENDAR_CANONICAL):
                return args.calendar_document.read_bytes()
            return fetch_market_document(url)

        market_fetch = fetch_status_document if args.check_market else None
        if args.public:
            print(json.dumps(public_status(market_fetch=market_fetch), indent=2))
            return
        if args.destination is not None and args.destination.exists():
            result = verify_existing_review(
                args.destination.resolve(), stage=args.stage, registry=SEAL_REGISTRY,
                accession=args.accession, calendar_document=args.calendar_document,
                require_public_exhibit=args.check_edgar,
            )
            print(json.dumps(result, indent=2))
            return
        if not os.environ.get("ARCHIL_API_KEY"):
            raise ValueError("Set ARCHIL_API_KEY to verify the archive, or use status --public to check the public release")
        disk = archil_io.connect(args.disk, create=False)
        if args.stage == "status":
            result = review_status(disk, edgar_fetch=fetch_edgar if args.check_edgar else None,
                                   market_fetch=market_fetch)
        else:
            result = build_review(args.destination, disk, stage=args.stage, accession=args.accession,
                                  calendar_document=args.calendar_document, edgar_fetch=fetch_edgar if args.check_edgar else None)
    except (MicronReleasePending, MarketClosesPending) as exc:
        status = "awaiting_sec_archive" if isinstance(exc, MicronReleasePending) else "awaiting_market_closes"
        result = {"status": status, "stage": args.stage, "detail": str(exc)}
        if isinstance(exc, MarketClosesPending) and exc.missing_closes:
            result["missing_closes"] = exc.missing_closes
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
