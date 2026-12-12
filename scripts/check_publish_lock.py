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
        deadline = time.monotonic() + 20
        while signal.exists() and time.monotonic() < deadline:
            time.sleep(.2)
        assert not signal.exists(), "Contender did not respond"
    finally:
        lockdir.rmdir()
else:
    deadline = time.monotonic() + 15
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
        signal.unlink()
"""


def main():
    disk = archil_io.connect(create=False)
    command = f"python3 -c {shlex.quote(PROGRAM)} {uuid.uuid4().hex}"
    holder = disk.exec(command + " holder", stream=True, timeout_seconds=35)
    contender = disk.exec(command + " contender", stream=True, timeout_seconds=35)
    for process in (contender, holder):
        result = process.wait()
        if result.exit_code:
            raise SystemExit(result.stderr)
        if result.stdout.strip():
            print(result.stdout.strip())


if __name__ == "__main__":
    main()
