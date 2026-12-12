"""Verify that two Archil microVMs see the same exclusive publication lock."""
import shlex
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nightdesk import archil_io

PROGRAM = """
import errno
import fcntl
import sys
import time
from pathlib import Path

root = Path('/mnt/archil/replays/smoke')
root.mkdir(parents=True, exist_ok=True)
base = root / sys.argv[1]
role = sys.argv[2]
signal = base.with_suffix('.signal')
lockfile = base.with_suffix('.lock')

if role == 'holder':
    with lockfile.open('a+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        signal.touch()
        deadline = time.monotonic() + 20
        while signal.exists() and time.monotonic() < deadline:
            time.sleep(.2)
        assert not signal.exists(), "Contender did not respond"
    lockfile.unlink()
else:
    deadline = time.monotonic() + 15
    while not signal.exists() and time.monotonic() < deadline:
        time.sleep(.2)
    assert signal.exists(), "Publisher never acquired the lock"
    try:
        with lockfile.open('a+b') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                if exc.errno not in (errno.EAGAIN, errno.EACCES):
                    raise
                print('Competing Archil exec was excluded')
            else:
                raise RuntimeError("Archil granted concurrent exclusive locks")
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
