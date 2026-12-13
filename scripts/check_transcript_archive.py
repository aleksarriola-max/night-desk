"""Round-trip verified transcript receipts through a fresh Archil exec."""
import io
import json
import sys
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io, site
from nightdesk.transcript import inspect_publisher_document, inspected_locator, refresh_transcripts
from check_transcripts import EVIDENCE

PACKET_CHECK = """
import json
import nd_engine
tickers = sorted(nd_engine.watchlist())
cutoff = __CUTOFF__
print(json.dumps({
    "current": [nd_engine.packet(ticker) for ticker in tickers],
    "historical": [nd_engine.packet(ticker, transcripts_as_of=cutoff) for ticker in tickers],
}))
"""


class ScopedDisk:
    def __init__(self, disk, prefix):
        self.disk = disk
        self.prefix = prefix

    def put_object(self, key, content, media_type):
        self.disk.put_object(f"{self.prefix}/{key}", content, media_type)


def main():
    verified = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    disk = archil_io.connect(create=False)
    prefix = f"replays/smoke/transcripts-{uuid.uuid4().hex}"
    scratch = ScopedDisk(disk, prefix)
    tickers, expected = {}, {}
    for key, row in verified.items():
        ticker = row["ticker"]
        cik = int(row["cik"])
        issuer = tickers.setdefault(ticker, {"name": ticker, "cik": cik})
        if issuer["cik"] != cik:
            raise ValueError(f"Inconsistent issuer CIK for {ticker}")
        quarter = row["document_fiscal_quarter"]
        receipt = row["receipt"]
        expected[key] = archil_io.store_transcript_receipt(scratch, ticker, quarter, receipt)
        assert archil_io.store_transcript_receipt(scratch, ticker, quarter, receipt) == expected[key]
    key = "amd_2024_q3_call"
    row = verified[key]
    receipt = row["receipt"]
    locator = {"ticker": row["ticker"], "fiscal_quarter": row["document_fiscal_quarter"],
               "source": receipt["source"], "available_at": receipt["available_at"],
               "page": receipt["page"], "evidence": EVIDENCE[key][-1]}
    discovered_locator = {field: value for field, value in locator.items() if field != "source"}
    refreshed, missing, unlisted = refresh_transcripts(
        scratch, [discovered_locator, {**locator, "page": 1_000_000},
                  {**discovered_locator, "fiscal_quarter": "2099Q1"}]
    )
    assert refreshed["status"] == "verified" and refreshed["archive_path"] == expected[key], refreshed
    assert len(refreshed["index_sha256"]) == 64 and refreshed["index_observed_at"]
    assert missing["status"] == "failed" and missing["stage"] == "verify", missing
    assert unlisted["stage"] == "discovery" and unlisted["error"] == "unlisted", unlisted
    micron = verified["mu_q4_call"]
    excerpt = EVIDENCE["mu_q4_call"][-1]
    inspected = inspect_publisher_document("MU", micron["document_fiscal_quarter"], micron["receipt"]["source"], excerpt)
    plan = inspected_locator(inspected, excerpt)
    assert plan["page"] == micron["receipt"]["page"]
    replayed, duplicate = refresh_transcripts(scratch, [plan, plan])
    assert replayed == {**duplicate, "row": 1} and replayed["status"] == "verified"
    archived_inspection = replayed["archive_path"]
    html = site.transcript_evidence({"transcript_results": [replayed]})
    assert "Prepared remarks</a>" in html and "verified at <time" in html
    assert inspected["receipt"]["page_url"] in html

    scratch.put_object("watchlist.json", json.dumps({"tickers": tickers}).encode(), "application/json")

    available = {key: datetime.fromisoformat(row["receipt"]["available_at"])
                 for key, row in verified.items()}
    cutoff = min(available.values()).astimezone(timezone.utc)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        for path in (ROOT / "remote").glob("*.py"):
            archive.write(path, path.name)
        archive.writestr("__main__.py", PACKET_CHECK.replace("__CUTOFF__", repr(cutoff.isoformat())))
    scratch.put_object("packet-check.zip", payload.getvalue(), "application/zip")
    mounted = f"/mnt/archil/{prefix}"
    result = disk.exec(f"python3 {mounted}/packet-check.zip", env={"ND_ROOT": mounted},
                       stream=True, timeout_seconds=45).wait()
    if result.exit_code:
        raise SystemExit(result.stderr)
    views = json.loads(result.stdout)
    packets = views["current"]
    historical = views["historical"]
    archived_by_cutoff = {
        expected[key] for key, when in available.items() if when <= cutoff
    }
    assert 0 < len(archived_by_cutoff) < len(set(expected.values()))
    assert all(packet["ok"] and packet["transcripts_as_of"] == cutoff.isoformat() for packet in historical)
    assert {item["path"] for packet in historical
            for item in packet["transcript_receipts"]} == archived_by_cutoff
    assert all(packet["ok"] for packet in packets)
    records = {item["path"]: item for packet in packets for item in packet["transcript_receipts"]}
    observed = records.pop(archived_inspection)["receipt"]
    assert observed == {**inspected["receipt"], "timing_basis": "verified_at"}
    assert records.keys() == set(expected.values())
    for key, row in verified.items():
        record = records[expected[key]]
        assert record["receipt"] == row["receipt"]
        assert record["fiscal_quarter"] == row["document_fiscal_quarter"]
        assert record["ticker"] == row["ticker"]
    print(json.dumps({"tickers": sorted(tickers), "verified_receipts": len(expected),
                      "unique_archived_pages": len(records), "paths": expected,
                      "verified_at_roundtrip": {"path": archived_inspection, "available_at": observed["available_at"]}}, indent=2))


if __name__ == "__main__":
    main()
