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
print(json.dumps(nd_engine.packet('NVDA')))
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
        "watchlist.json", b'{"tickers":{"NVDA":{"name":"NVIDIA","cik":1045810}}}', "application/json",
    )
    quarters = {"q1_call": "2027Q1", "q1_qa": "2027Q1", "q2_call": "2027Q2", "q2_qa": "2027Q2",
                "prior_call": "2027Q2", "current_call": "2027Q3"}
    expected = {}
    for key, quarter in quarters.items():
        receipt = verified[key]["receipt"]
        expected[key] = archil_io.store_transcript_receipt(scratch, "NVDA", quarter, receipt)
        assert archil_io.store_transcript_receipt(scratch, "NVDA", quarter, receipt) == expected[key]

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
    packet = json.loads(result.stdout)
    records = {item["path"]: item for item in packet["transcript_receipts"]}
    assert packet["ok"] and len(packet["transcript_receipts"]) == len(expected)
    for key, quarter in quarters.items():
        record = records[expected[key]]
        assert record["receipt"] == verified[key]["receipt"]
        assert record["fiscal_quarter"] == quarter
    print(json.dumps({"ticker": "NVDA", "verified_receipts": len(records), "paths": expected}, indent=2))


if __name__ == "__main__":
    main()
