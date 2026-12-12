"""Interrupt a synthetic publication on Archil and recover in a fresh exec."""
import io
import json
import sys
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io

PROGRAM = """
import json
import os
import sys
from pathlib import Path
import nd_engine as engine
from helpers import filing, watch

root = Path(os.environ['ND_ROOT'])
if sys.argv[1] == 'interrupt':
    root.mkdir()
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
    engine.night(attempt_id='1' * 32)
    raise RuntimeError('Fault injection did not hit the publication')
else:
    journal = root / '.night-publish.json'
    assert journal.exists()
    assert len(engine.jl_read(root / 'briefs' / 'claims.jsonl')) == 2
    (root / '.night-publish').rmdir()
    recovered = engine.night(attempt_id='2' * 32)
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
    env = {"ND_ROOT": f"/mnt/archil/replays/smoke/{run_id}", "ND_TODAY": "2026-12-11"}
    command = f"python3 /mnt/archil/{key}"
    interrupted = disk.exec(command + " interrupt", env=env, stream=True, timeout_seconds=60).wait()
    if interrupted.exit_code != 75:
        raise SystemExit(f"Interrupted publisher exited unexpectedly: {interrupted.exit_code} {interrupted.stderr}")
    recovered = disk.exec(command + " recover", env=env, stream=True, timeout_seconds=60).wait()
    if recovered.exit_code:
        raise SystemExit(f"Recovery failed: {recovered.stderr}")
    print(json.dumps(json.loads(recovered.stdout), indent=2))


if __name__ == "__main__":
    main()
