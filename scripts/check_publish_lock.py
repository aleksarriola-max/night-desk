"""Verify that two Archil microVMs see the same exclusive publication lock."""
import shlex
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nightdesk import archil_io

PROGRAM = """
import sys
import time
from pathlib import Path

root = Path('/mnt/archil/replays/smoke')
root.mkdir(parents=True, exist_ok=True)
base = root / sys.argv[1]
role = sys.argv[2]
signal = base.with_suffix('.signal')
lockdir = base.with_suffix('.lease')

if role == 'holder':
    lockdir.mkdir()
    try:
        signal.touch()
        deadline = time.monotonic() + 60
        while signal.exists() and time.monotonic() < deadline:
            time.sleep(.2)
        assert not signal.exists(), "Contender did not respond"
    finally:
        signal.unlink(missing_ok=True)
        lockdir.rmdir()
else:
    deadline = time.monotonic() + 45
    while not signal.exists() and time.monotonic() < deadline:
        time.sleep(.2)
    assert signal.exists(), "Publisher never acquired the lock"
    try:
        try:
            lockdir.mkdir()
        except FileExistsError:
            print('Competing Archil exec was excluded')
        else:
            raise RuntimeError("Archil granted concurrent publication reservations")
    finally:
        signal.unlink(missing_ok=True)
"""


def main():
    disk = archil_io.connect(create=False)
    command = f"python3 -c {shlex.quote(PROGRAM)} {uuid.uuid4().hex}"
    holder = disk.exec(command + " holder", stream=True, timeout_seconds=90)
    contender = disk.exec(command + " contender", stream=True, timeout_seconds=90)
    errors = []
    for role, process in (("contender", contender), ("holder", holder)):
        try:
            result = process.wait()
        except (OSError, TimeoutError) as exc:
            errors.append(f"{role}: {type(exc).__name__}: {exc}")
            continue
        if result.exit_code:
            errors.append(f"{role} exited {result.exit_code}: {result.stderr.strip()}")
        if result.stdout.strip():
            print(result.stdout.strip())
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    main()
