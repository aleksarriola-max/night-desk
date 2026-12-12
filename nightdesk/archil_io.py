"""Thin wrapper: the ONLY place the local orchestrator talks to Archil."""
import json, os, pathlib
import archil

DEFAULT_DISK = "nightdesk"
REMOTE_DIR = pathlib.Path(__file__).resolve().parent.parent / "remote"
PYLIB = "/mnt/archil/.pylib"
APP = "/mnt/archil/app"


def load_env(path=None):
    path = path or pathlib.Path(__file__).resolve().parent.parent / ".env"
    if os.path.exists(path):
        for line in open(path):
            if "=" in line and not line.startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k, v)


def connect(name=None, create=True):
    load_env()
    archil.configure(api_key=os.environ["ARCHIL_API_KEY"], region=os.environ.get("ARCHIL_REGION", "aws-us-east-1"))
    name = name or os.environ.get("ND_DISK", DEFAULT_DISK)
    disks = [d for d in archil.list_disks() if d.name == name]
    if disks:
        return disks[0]
    if not create:
        raise SystemExit(f"disk '{name}' not found")
    return archil.create_disk(name=name).disk


def deploy(disk):
    """Ship remote/*.py onto the disk (S3 API: no exec call needed)."""
    for f in REMOTE_DIR.glob("*.py"):
        disk.put_object(f"app/{f.name}", f.read_bytes(), "text/x-python")


def ensure_deps(disk):
    r = disk.exec(f"test -d {PYLIB}/yfinance && echo ok || (pip install --target {PYLIB} -q yfinance beautifulsoup4 2>&1 | tail -2; echo installed)",
                  timeout_seconds=280)
    return r.stdout.strip()


def run_remote(disk, args: str, timeout=290, today=None):
    """One exec = one billed tool call. STREAMED because only streamed execs honor `env` (SEC contact never touches the disk)."""
    ua = "NightDesk-hackathon " + os.environ["SEC_CONTACT"]
    env = {"SEC_UA": ua}
    if today:
        env["ND_TODAY"] = today
    p = disk.exec(f"PYTHONPATH={PYLIB} python3 {APP}/nd_remote.py {args}", env=env, stream=True, timeout_seconds=timeout)
    res = p.wait()
    lines = [l for l in (res.stdout or "").splitlines() if l.strip()]
    try:
        out = json.loads(lines[-1])
    except Exception:
        out = {"ok": False, "error": "no JSON from remote", "stdout_tail": (res.stdout or "")[-400:]}
    if res.exit_code != 0:
        out["ok"] = False
        out["stderr_tail"] = (res.stderr or "")[-600:]
    return out


def read(disk, key):
    try:
        return disk.get_object(key).decode("utf-8", "replace")
    except Exception:
        return None
