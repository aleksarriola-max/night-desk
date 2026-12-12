"""Round-trip verified transcript receipts through a fresh Archil exec."""
import io
import json
import sys
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.transcript import refresh_transcripts
from check_transcripts import EVIDENCE

PACKET_CHECK = """
import json
import nd_engine
print(json.dumps([nd_engine.packet(ticker) for ticker in sorted(nd_engine.watchlist())]))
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
    refreshed, missing = refresh_transcripts(
        scratch, [locator, {**locator, "page": 1_000_000}]
    )
    assert refreshed["status"] == "verified" and refreshed["archive_path"] == expected[key], refreshed
    assert missing["status"] == "failed" and missing["stage"] == "verify", missing
    scratch.put_object("watchlist.json", json.dumps({"tickers": tickers}).encode(), "application/json")

    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        for path in (ROOT / "remote").glob("*.py"):
            archive.write(path, path.name)
        archive.writestr("__main__.py", PACKET_CHECK)
    scratch.put_object("packet-check.zip", payload.getvalue(), "application/zip")
    mounted = f"/mnt/archil/{prefix}"
    result = disk.exec(f"python3 {mounted}/packet-check.zip", env={"ND_ROOT": mounted},
                       stream=True, timeout_seconds=45).wait()
    if result.exit_code:
        raise SystemExit(result.stderr)
    packets = json.loads(result.stdout)
    assert all(packet["ok"] for packet in packets)
    records = {item["path"]: item for packet in packets for item in packet["transcript_receipts"]}
    assert records.keys() == set(expected.values())
    for key, row in verified.items():
        record = records[expected[key]]
        assert record["receipt"] == row["receipt"]
        assert record["fiscal_quarter"] == row["document_fiscal_quarter"]
        assert record["ticker"] == row["ticker"]
    print(json.dumps({"tickers": sorted(tickers), "verified_receipts": len(expected),
                      "unique_archived_pages": len(records), "paths": expected}, indent=2))


if __name__ == "__main__":
    main()
