"""Thin wrapper: the ONLY place the local orchestrator talks to Archil."""
import time, json, os, pathlib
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


def ensure_deps(disk, attempts=3):
    """Install yfinance + bs4 onto the disk once. A completion marker (not mere directory existence) says it worked,
    so a timed-out half install is detected and retried rather than trusted."""
    cmd = (f"export PYTHONPATH={PYLIB}; python3 -c 'import yfinance, bs4' 2>/dev/null && touch {PYLIB}/.ok && echo ok || "
           f"(pip install --target {PYLIB} -q yfinance beautifulsoup4 2>&1 | tail -2; python3 -c 'import yfinance, bs4' && touch {PYLIB}/.ok && echo installed)")
    last = None
    for i in range(attempts):
        try:
            r = disk.exec(cmd, timeout_seconds=280)
            if r.stdout.strip().endswith(("ok", "installed")):
                return r.stdout.strip()
            last = r.stdout.strip() or r.stderr
        except Exception as e:  # exec timeout / transport blip: try again, pip resumes from what is already on the disk
            last = f"{type(e).__name__}: {e}"
    raise SystemExit(f"could not install dependencies after {attempts} attempts: {last}")


def run_remote(disk, args: str, timeout=290, today=None):
    """One exec = one billed tool call. STREAMED because only streamed execs honor `env` (SEC contact never touches the disk)."""
    ua = "NightDesk-hackathon " + os.environ["SEC_CONTACT"]
    env = {"SEC_UA": ua}
    if today:
        env["ND_TODAY"] = today
    idempotent = args.split()[0] in ("fetch-filings", "fetch-earnings", "fetch-insiders", "query", "packet", "verify", "init")  # safe to repeat after a transport failure
    for attempt in range(2 if idempotent else 1):
        try:
            p = disk.exec(f"PYTHONPATH={PYLIB} python3 {APP}/nd_remote.py {args}", env=env, stream=True, timeout_seconds=timeout)
            res = p.wait()
            break
        except Exception as e:
            if attempt == 1 or not idempotent:
                return {"ok": False, "remote_failure": "transport", "error": f"exec failed: {type(e).__name__}: {str(e)[:200]}"}
            time.sleep(10)
    lines = [l for l in (res.stdout or "").splitlines() if l.strip()]
    try:
        out = json.loads(lines[-1]) if lines else None
    except json.JSONDecodeError:
        out = None
    if not isinstance(out, dict):
        out = {"ok": False, "remote_failure": "invalid_response",
               "error": "no JSON object from remote", "stdout_tail": (res.stdout or "")[-400:]}
    if res.exit_code != 0:
        out["ok"] = False
        out["stderr_tail"] = (res.stderr or "")[-600:]
    return out


def read_optional_object(disk, key):
    """Read raw bytes, treating only a missing key as absent."""
    try:
        return disk.get_object(key)
    except archil.ArchilS3Error as error:
        if error.status == 404 and error.code == "NoSuchKey":
            return None
        raise


def read(disk, key):
    try:
        return disk.get_object(key).decode("utf-8", "replace")
    except Exception:
        return None


def store_replay(disk, raw):
    """Pin a validated case by its content hash. An identical retry uses the same object."""
    from hashlib import sha256

    from .replay import phases

    phases(raw)
    digest = sha256(raw).hexdigest()
    disk.put_object(f"replays/cases/{digest}.json", raw, "application/json")
    return digest


def run_replay(disk, digest):
    """Read the pinned case from a mounted disk and compute every recorded phase in a fresh exec."""
    import re
    from hashlib import sha256

    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Replay ID must be a lowercase SHA-256 hash")
    engine = pathlib.Path(__file__).with_name("replay.py").read_bytes()
    engine_key = f"replays/engines/{sha256(engine).hexdigest()}.py"
    case_key = f"replays/cases/{digest}.json"
    disk.put_object(engine_key, engine, "text/x-python")
    command = f"python3 /mnt/archil/{engine_key} /mnt/archil/{case_key} {digest}"
    process = disk.exec(command, timeout_seconds=60)
    if process.exit_code:
        detail = (getattr(process, "stderr", "") or "").strip()[-450:]
        raise ValueError(f"Archil could not replay the pinned case (exit {process.exit_code}): {detail}")
    results = json.loads(process.stdout)
    if len(results) not in (3, 4) or any(row.get("input_sha256") != digest for row in results):
        raise ValueError("Archil returned an incomplete or mismatched replay")
    return results


def store_transcript_receipt(disk, ticker, quarter, receipt):
    """Store only the receipt, under a content-addressed research path."""
    import re
    from hashlib import sha256

    ticker = ticker.upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,14}", ticker):
        raise ValueError("Invalid issuer ticker")
    if not re.fullmatch(r"[0-9]{4}Q[1-4]", quarter):
        raise ValueError("Fiscal quarter must use YYYYQ1 through YYYYQ4")
    document = {"schema": 1, "ticker": ticker, "fiscal_quarter": quarter, "receipt": receipt}
    raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = sha256(raw).hexdigest()
    path = f"corpus/{ticker}/transcript-receipts/{digest}.json"
    disk.put_object(path, raw, "application/json")
    return path


def store_transcript_index(disk, discovery):
    """Persist public index observations before any excerpts are verified."""
    from hashlib import sha256

    ticker = discovery["ticker"]
    if ticker not in ("AMD", "NVDA") or discovery["status"] != "completed":
        raise ValueError("Expected a completed publisher index observation")
    raw = json.dumps(discovery, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = sha256(raw).hexdigest()
    path = f"corpus/{ticker}/transcript-index/{digest}.json"
    disk.put_object(path, raw, "application/json")
    return path


def read_transcript_index(disk, ticker, digest):
    import re
    from hashlib import sha256

    if ticker not in ("AMD", "NVDA") or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Expected a supported issuer and a lowercase SHA-256 hash")
    path = f"corpus/{ticker}/transcript-index/{digest}.json"
    raw = disk.get_object(path)
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Archived transcript index failed its integrity check")
    discovery = json.loads(raw)
    if discovery.get("ticker") != ticker or discovery.get("status") != "completed":
        raise ValueError("Archived transcript index has an unexpected issuer or status")
    return {**discovery, "archive_path": path}
