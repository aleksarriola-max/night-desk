"""Fetch and validate a real SEC earnings exhibit inside an isolated Archil exec."""
import hashlib
import io
import json
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io

REMOTE_CHECK = """
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import nd_common
import nd_filings

accession = '0001045810-26-000088'
base = 'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000088'
entry = {'acc': accession, 'filed': '2026-11-17', 'url': f'{base}/nvda-20261117.htm'}
with TemporaryDirectory() as root:
    nd_common.ROOT = root
    nd_filings.archive_earnings_exhibits('NVDA', entry)
    manifest = nd_common.jload(nd_common.p('corpus', 'NVDA', 'exhibits', accession + '.json'))
    release = next(row for row in manifest['exhibits'] if row['url'] == f'{base}/q3fy27pr.htm')
    text = Path(nd_common.p(release['path'])).read_bytes()
    assert release['type'] == 'EX-99.1'
    assert release['sha256'] == nd_common.sha(text)
    assert b'$115.8' in text and b'$2.70' in text
    check = nd_filings.verify_earnings_exhibits()
    assert check == {'verified': len(manifest['exhibits']), 'errors': []}
    def unexpected_request(url):
        raise RuntimeError('Archive retry unexpectedly fetched an already committed exhibit')
    nd_filings.get = unexpected_request
    nd_filings.archive_earnings_exhibits('NVDA', entry)
    print(json.dumps({'accession': accession, 'url': release['url'],
                      'sha256': release['sha256'], 'lines': release['lines'],
                      'archived_exhibits': len(manifest['exhibits']), 'retry_used_network': False}))
"""


def main():
    disk = archil_io.connect(create=False)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        for name in ("nd_common.py", "nd_filings.py"):
            archive.write(ROOT / "remote" / name, name)
        archive.writestr("__main__.py", REMOTE_CHECK)
    raw = payload.getvalue()
    key = f"replays/smoke/{hashlib.sha256(raw).hexdigest()}.zip"
    disk.put_object(key, raw, "application/zip")
    env = {"PYTHONPATH": archil_io.PYLIB, "SEC_UA": "NightDesk-hackathon " + os.environ["SEC_CONTACT"]}
    result = disk.exec(f"python3 /mnt/archil/{key}", env=env, stream=True, timeout_seconds=150).wait()
    if result.exit_code:
        raise SystemExit(f"Live SEC exhibit validation failed: {result.stderr}")
    receipt = json.loads(result.stdout)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
