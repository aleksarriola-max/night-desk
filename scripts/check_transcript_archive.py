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

PACKET_CHECK = """
import json
import nd_engine
print(json.dumps([nd_engine.packet(ticker) for ticker in ('NVDA', 'MU', 'AMD')]))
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
    scratch.put_object(
        "watchlist.json", b'{"tickers":{"NVDA":{"name":"NVIDIA","cik":1045810},"MU":{"name":"Micron","cik":723125},"AMD":{"name":"AMD","cik":2488}}}', "application/json",
    )
    quarters = {"amd_q3_call": "2025Q3", "amd_q3_qa": "2025Q3", "q1_call": "2027Q1", "q1_qa": "2027Q1", "q2_call": "2027Q2", "q2_qa": "2027Q2",
                "prior_call": "2027Q2", "current_call": "2027Q3", "q3_qa": "2027Q3", "mu_q3_call": "2026Q3", "mu_q4_call": "2026Q4"}
    expected = {}
    for key, quarter in quarters.items():
        receipt = verified[key]["receipt"]
        ticker = verified[key]["case"].split("-", 1)[0].upper()
        expected[key] = archil_io.store_transcript_receipt(scratch, ticker, quarter, receipt)
        assert archil_io.store_transcript_receipt(scratch, ticker, quarter, receipt) == expected[key]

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
    assert len(records) == len(expected)
    for key, quarter in quarters.items():
        record = records[expected[key]]
        assert record["receipt"] == verified[key]["receipt"]
        assert record["fiscal_quarter"] == quarter
    print(json.dumps({"tickers": ["AMD", "MU", "NVDA"], "verified_receipts": len(records), "paths": expected}, indent=2))


if __name__ == "__main__":
    main()
