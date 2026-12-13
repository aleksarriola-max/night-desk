"""Test interruption recovery and concurrent publication on Archil."""
import hashlib
import io
import json
import sys
import uuid
import zipfile
from pathlib import Path
from time import perf_counter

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
import time
from pathlib import Path
from time import perf_counter
import nd_engine as engine
from helpers import filing, watch

root = Path(os.environ['ND_ROOT'])
mode, coverage_id = sys.argv[1:]
signal = root / 'writer-ready'
def seed():
    root.mkdir(exist_ok=True)
    watch('AAA')
    filing('AAA', '0001-26-000001', '8-K', '2026-12-10', '2.02,9.01')
    assert engine.night(attempt_id='0' * 32, coverage_id=coverage_id)['wrote']


if mode == 'seed':
    seed()
elif mode == 'observe':
    from brief_archive import read_archive
    from hashlib import sha256

    def read(path):
        try:
            return (root / path).read_bytes()
        except FileNotFoundError:
            return None

    snapshot = read_archive(read)
    print(json.dumps(None if snapshot is None else {
        'path': snapshot['path'], 'attempt': snapshot['run'].get('attempt_id'),
        'sha256': sha256(snapshot['brief']).hexdigest(), 'bytes': len(snapshot['brief']),
        'committed_paths': snapshot['committed_paths'],
    }))
elif mode == 'hold':
    original = engine.calculate_night

    def hold_publication(*args, **kwargs):
        signal.touch()
        deadline = time.monotonic() + 45
        try:
            while signal.exists() and time.monotonic() < deadline:
                time.sleep(.2)
            assert not signal.exists(), "Competing publisher did not respond"
        finally:
            signal.unlink(missing_ok=True)
        return original(*args, **kwargs)

    engine.calculate_night = hold_publication
    print(json.dumps(engine.night(attempt_id='3' * 32, coverage_id=coverage_id)))
elif mode == 'compete':
    deadline = time.monotonic() + 30
    while not signal.exists() and time.monotonic() < deadline:
        time.sleep(.2)
    assert signal.exists(), "First publisher never entered the critical section"
    try:
        print(json.dumps(engine.night(attempt_id='4' * 32, coverage_id=coverage_id)))
    finally:
        signal.unlink(missing_ok=True)
elif mode in ('interrupt', 'interrupt-only'):
    if mode == 'interrupt':
        seed()
    filing('AAA', '0001-26-000002', '8-K', '2026-12-11', '5.02')
    original = engine.jl_append

    def interrupt_after_log(path, rows):
        original(path, rows)
        if path == engine.p('runs.jsonl'):
            os._exit(75)

    engine.jl_append = interrupt_after_log
    engine.night(attempt_id='1' * 32, coverage_id=coverage_id)
    raise RuntimeError('Fault injection did not hit the publication')
elif mode == 'repeat':
    repeated = engine.night(attempt_id='5' * 32, coverage_id=coverage_id)
    assert repeated['ok'] and not repeated['wrote']
    print(json.dumps({'wrote': repeated['wrote']}))
elif mode == 'recover':
    journal = root / '.night-publish.json'
    assert journal.exists()
    assert len(engine.jl_read(root / 'briefs' / 'claims.jsonl')) == 2
    (root / '.night-publish').rmdir()
    recovered = engine.night(attempt_id='2' * 32, coverage_id=coverage_id)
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
else:
    raise ValueError(f'Unknown mode: {mode}')
"""


def stage_publication_fixture(disk):
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        for path in (ROOT / "remote").glob("*.py"):
            archive.write(path, path.name)
        archive.write(ROOT / "tests" / "helpers.py", "helpers.py")
        archive.write(ROOT / "nightdesk" / "brief_archive.py", "brief_archive.py")
        archive.writestr("__main__.py", PROGRAM)
    run_id = uuid.uuid4().hex
    key = f"replays/smoke/{run_id}.zip"
    disk.put_object(key, payload.getvalue(), "application/zip")
    prefix = f"replays/smoke/{run_id}/"
    disk.put_object(f"{prefix}coverage/{COVERAGE_ID}.json", COVERAGE, "application/json")
    env = {"ND_ROOT": f"/mnt/archil/{prefix}", "ND_TODAY": "2026-12-11"}
    command = f"python3 /mnt/archil/{key}"
    return prefix, env, command


def main():
    disk = archil_io.connect(create=False)
    prefix, env, command = stage_publication_fixture(disk)
    started = perf_counter()
    interrupted = disk.exec(f"{command} interrupt {COVERAGE_ID}", env=env, stream=True, timeout_seconds=60).wait()
    interrupt_seconds = perf_counter() - started
    if interrupted.exit_code != 75:
        raise SystemExit(f"Interrupted publisher exited unexpectedly: {interrupted.exit_code} {interrupted.stderr}")
    interrupted_journal = publication_journal_status(disk, prefix=prefix)
    if interrupted_journal != "pending":
        raise SystemExit(f"Interrupted publication journal status: {interrupted_journal}")
    if find_committed_run(disk, "1" * 32, COVERAGE_ID, prefix=prefix) is not None:
        raise SystemExit("Lookup confirmed a publication with an unresolved journal")
    started = perf_counter()
    recovered = disk.exec(f"{command} recover {COVERAGE_ID}", env=env, stream=True, timeout_seconds=60).wait()
    recovery_seconds = perf_counter() - started
    if recovered.exit_code:
        raise SystemExit(f"Recovery failed: {recovered.stderr}")
    result = json.loads(recovered.stdout)
    committed = find_committed_run(disk, "2" * 32, COVERAGE_ID, prefix=prefix)
    if not committed or not committed["wrote"] or not committed["brief"]:
        raise SystemExit("Committed publication could not be confirmed from Archil")
    brief = disk.get_object(prefix + committed["brief"])
    if not brief:
        raise SystemExit("Confirmed publication brief is missing")
    if find_committed_run(disk, "1" * 32, COVERAGE_ID, prefix=prefix) is not None:
        raise SystemExit("Lookup confirmed a rolled-back publication")
    recovered_journal = publication_journal_status(disk, prefix=prefix)
    if recovered_journal != "absent":
        raise SystemExit(f"Recovered publication journal status: {recovered_journal}")
    holder = disk.exec(f"{command} hold {COVERAGE_ID}", env=env, stream=True, timeout_seconds=75)
    try:
        contender = disk.exec(f"{command} compete {COVERAGE_ID}", env=env, stream=True, timeout_seconds=75).wait()
    finally:
        held = holder.wait()
    if contender.exit_code or held.exit_code:
        raise SystemExit(f"Concurrent publication check failed: {contender.stderr} {held.stderr}")
    competing = json.loads(contender.stdout)
    held_result = json.loads(held.stdout)
    if competing.get("ok") is not False or "already publishing" not in competing.get("error", ""):
        raise SystemExit(f"Competing publisher did not report lock contention: {competing}")
    if not held_result["ok"] or held_result["wrote"]:
        raise SystemExit(f"Unexpected result from the first publisher: {held_result}")
    if find_committed_run(disk, "4" * 32, COVERAGE_ID, prefix=prefix) is not None:
        raise SystemExit("Competing attempt unexpectedly recorded a publication")
    confirmed_again = disk.get_object(prefix + committed["brief"])
    if confirmed_again != brief:
        raise SystemExit("Confirmed publication changed after competing attempts")
    print(json.dumps({**result, "interrupt_wall_seconds": round(interrupt_seconds, 6),
                      "recovery_wall_seconds": round(recovery_seconds, 6),
                      "confirmed_brief_sha256": hashlib.sha256(brief).hexdigest(),
                      "confirmed_brief_bytes": len(brief), "confirmed_from_archil": True, "rolled_back_unconfirmed": True,
                      "concurrent_attempt_rejected": True,
                      "journal_after_interrupt": interrupted_journal, "journal_after_recovery": recovered_journal}, indent=2))


if __name__ == "__main__":
    main()
