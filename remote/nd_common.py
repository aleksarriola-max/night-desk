"""Shared helpers (run inside the microVM AND importable locally for tests)."""
import datetime as dt, hashlib, json, os, threading, time
import urllib.error, urllib.request

ROOT = os.environ.get("ND_ROOT", "/mnt/archil")
UA = os.environ.get("SEC_UA", "")
_rl_lock, _rl_last = threading.Lock(), [0.0]


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today():
    """Calendar date in the user's timezone (default America/New_York) so brief dates match the person's day."""
    if os.environ.get("ND_TODAY"):
        return dt.date.fromisoformat(os.environ["ND_TODAY"])
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo(os.environ.get("ND_TZ", "America/New_York"))).date()
    except Exception:
        return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=5)).date()


def p(*parts):
    return os.path.join(ROOT, *parts)


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def jload(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def jsave(path, obj):
    """Atomic write: an exec that times out never leaves half-written state."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


def jl_read(path):
    """Append-only JSONL: returns list of (line_no_1based, dict)."""
    out = []
    try:
        with open(path) as f:
            for i, l in enumerate(f, 1):
                if l.strip():
                    out.append((i, json.loads(l)))
    except FileNotFoundError:
        pass
    return out


def jl_append(path, rows):
    """Append rows; existing lines are NEVER rewritten, so old evidence pointers stay valid."""
    if not rows:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n")


def read_line(path, n):
    """1-based line n of a text file, or None."""
    try:
        with open(path, errors="replace") as f:
            for i, l in enumerate(f, 1):
                if i == n:
                    return l.rstrip("\n")
    except FileNotFoundError:
        return None
    return None


def find_line(path, pred):
    try:
        with open(path, errors="replace") as f:
            for i, l in enumerate(f, 1):
                if pred(l.rstrip("\n")):
                    return i, l.rstrip("\n")
    except FileNotFoundError:
        pass
    return None, None


RATE = float(os.environ.get("ND_RATE", "1.5"))  # req/s PER microVM; 4 shards x 1.5 = 6 req/s combined, well under SEC's 10. It is an overnight job: slow is fine.


def get(url, rate=None, retries=4):
    """SEC fair access: identify ourselves, stay far below 10 req/s (per-process limiter)."""
    if not UA:
        raise SystemExit("SEC_UA missing (use a streamed exec with env)")
    rate = rate or RATE
    for a in range(retries):
        with _rl_lock:
            wait = _rl_last[0] + 1.0 / rate - time.time()
            if wait > 0:
                time.sleep(wait)
            _rl_last[0] = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and a < retries - 1:
                time.sleep(4 * (a + 1))  # patient back-off on 429/503
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if a == retries - 1:
                raise
            time.sleep(1.5)


def acceptance_timestamp(value):
    try:
        stamp = dt.datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return stamp if stamp.utcoffset() is not None else None
