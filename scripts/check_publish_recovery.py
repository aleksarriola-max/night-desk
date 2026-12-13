"""Interrupt a synthetic publication on Archil and recover in a fresh exec."""
import hashlib
import io
import json
import sys
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.cli import find_committed_run, publication_journal_status

COVERAGE = b'{"failed":{},"skipped_sources":[]}'
COVERAGE_ID = hashlib.sha256(COVERAGE).hexdigest()

PROGRAM = """
import json
import os
import sys
from pathlib import Path
import nd_engine as engine
from helpers import filing, watch

root = Path(os.environ['ND_ROOT'])
if sys.argv[1] == 'interrupt':
    root.mkdir(exist_ok=True)
    watch('AAA')
    filing('AAA', '0001-26-000001', '8-K', '2026-12-10', '2.02,9.01')
    assert engine.night()['wrote']
    filing('AAA', '0001-26-000002', '8-K', '2026-12-11', '5.02')
    original = engine.jl_append

    def interrupt_after_log(path, rows):
        original(path, rows)
        if path == engine.p('runs.jsonl'):
            os._exit(75)

    engine.jl_append = interrupt_after_log
    engine.night(attempt_id='1' * 32, coverage_id=sys.argv[2])
    raise RuntimeError('Fault injection did not hit the publication')
else:
    journal = root / '.night-publish.json'
    assert journal.exists()
    assert len(engine.jl_read(root / 'briefs' / 'claims.jsonl')) == 2
    (root / '.night-publish').rmdir()
    recovered = engine.night(attempt_id='2' * 32, coverage_id=sys.argv[2])
    assert recovered['wrote']
    assert not journal.exists()
    claims = engine.jl_read(root / 'briefs' / 'claims.jsonl')
    assert len(claims) == 2 and len({row['id'] for _, row in claims}) == 2
    ids = {row.get('attempt_id') for _, row in engine.jl_read(root / 'runs.jsonl')}
    assert '1' * 32 not in ids and '2' * 32 in ids
    assert engine.verify_all()['ok']
    assert not engine.night()['wrote']
    print(json.dumps({'interrupted_exit': 75, 'recovered_claims': len(claims),
                      'retry_published': True, 'repeat_published': False}))
"""


def main():
    disk = archil_io.connect(create=False)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        for path in (ROOT / "remote").glob("*.py"):
            archive.write(path, path.name)
        archive.write(ROOT / "tests" / "helpers.py", "helpers.py")
        archive.writestr("__main__.py", PROGRAM)
    run_id = uuid.uuid4().hex
    key = f"replays/smoke/{run_id}.zip"
    disk.put_object(key, payload.getvalue(), "application/zip")
    prefix = f"replays/smoke/{run_id}/"
    disk.put_object(f"{prefix}coverage/{COVERAGE_ID}.json", COVERAGE, "application/json")
    env = {"ND_ROOT": f"/mnt/archil/{prefix}", "ND_TODAY": "2026-12-11"}
    command = f"python3 /mnt/archil/{key}"
    interrupted = disk.exec(f"{command} interrupt {COVERAGE_ID}", env=env, stream=True, timeout_seconds=60).wait()
    if interrupted.exit_code != 75:
        raise SystemExit(f"Interrupted publisher exited unexpectedly: {interrupted.exit_code} {interrupted.stderr}")
    interrupted_journal = publication_journal_status(disk, prefix=prefix)
    if interrupted_journal != "pending":
        raise SystemExit(f"Interrupted publication journal status: {interrupted_journal}")
    if find_committed_run(disk, "1" * 32, COVERAGE_ID, prefix=prefix) is not None:
        raise SystemExit("Lookup confirmed a publication with an unresolved journal")
    recovered = disk.exec(f"{command} recover {COVERAGE_ID}", env=env, stream=True, timeout_seconds=60).wait()
    if recovered.exit_code:
        raise SystemExit(f"Recovery failed: {recovered.stderr}")
    result = json.loads(recovered.stdout)
    committed = find_committed_run(disk, "2" * 32, COVERAGE_ID, prefix=prefix)
    if not committed or not committed["wrote"] or not committed["brief"]:
        raise SystemExit("Committed publication could not be confirmed from Archil")
    if not archil_io.read(disk, prefix + committed["brief"]):
        raise SystemExit("Confirmed publication brief is missing")
    if find_committed_run(disk, "1" * 32, COVERAGE_ID, prefix=prefix) is not None:
        raise SystemExit("Lookup confirmed a rolled-back publication")
    recovered_journal = publication_journal_status(disk, prefix=prefix)
    if recovered_journal != "absent":
        raise SystemExit(f"Recovered publication journal status: {recovered_journal}")
    print(json.dumps({**result, "confirmed_from_archil": True, "rolled_back_unconfirmed": True,
                      "journal_after_interrupt": interrupted_journal, "journal_after_recovery": recovered_journal}, indent=2))


if __name__ == "__main__":
    main()
