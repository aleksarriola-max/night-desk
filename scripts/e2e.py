#!/usr/bin/env python3
"""End-to-end proof on a scratch Archil disk with REAL data (3 tickers, a few minutes):
  1. seed the disk as of 7 days ago (filings + Yahoo's own 7-day-ago consensus), then run tonight's shift
  2. run again: must be "No changes" and leave the research artifacts byte-identical (idempotency)
  3. verify: every archived claim re-derives
  4. tamper with one stored filing line: verify must fail and name the claim
Usage: python scripts/e2e.py [--keep]"""
import datetime as dt, json, os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nightdesk import archil_io as A

DISK = "nightdesk-e2e"
TICKERS = "MSTR,ORCL,COST"
FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def cli(*args):
    r = subprocess.run([sys.executable, "-m", "nightdesk.cli", "--disk", DISK, *args], capture_output=True, text=True, cwd=os.path.join(os.path.dirname(__file__), ".."))
    return r.returncode, r.stdout + r.stderr


def tree_hash(d):
    r = d.exec("cd /mnt/archil && find corpus earnings notebook briefs state.json watchlist.json -type f 2>/dev/null | sort | xargs sha256sum | sha256sum")
    return r.stdout.strip()


def main():
    A.load_env()
    try:
        A.connect(DISK, create=False).delete()
    except SystemExit:
        pass
    seed_day = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    rc, out = cli("run", "--watchlist", TICKERS, "--as-of", seed_day, "--seed-estimates", "7", "--shards", "3")
    check("seed run succeeds", rc == 0 and "verified change" in out, out[-300:])
    rc, out = cli("run", "--shards", "3")
    check("live run succeeds", rc == 0, out[-300:])
    check("live run reports verified changes with evidence stamps", "## What changed" in out and "[corpus/" in out and "0 claims dropped" in out)
    d = A.connect(DISK, create=False)
    h1 = tree_hash(d)
    rc, out = cli("run", "--shards", "3")
    h2 = tree_hash(d)
    check("second run says 'No changes'", "**No changes.**" in out, out[:300])
    check("second run leaves research artifacts byte-identical (idempotent)", h1 == h2, f"{h1[:12]} vs {h2[:12]}")
    rc, out = cli("verify")
    check("verify: all archived claims re-derive", rc == 0 and '"ok": true' in out, out[-300:])
    # ---- tamper: change one character on one filing line that a claim points at
    led = [json.loads(l) for l in A.read(d, "briefs/claims.jsonl").splitlines()]
    target = next(c for c in led if c["kind"] in ("new_filing", "filing_high"))
    path, line = target["evidence"][-1]["path"], target["evidence"][-1]["line"]
    d.exec(f"cd /mnt/archil && sed -i '{line}s/./#/1' {path}")
    rc, out = cli("verify")
    check("tamper detected: verify fails", rc == 2 and "immutable filing modified" in out or "evidence changed" in out, out[-300:])
    check("tamper names the dropped claim", target["ticker"] in out)
    print("\n" + ("ALL CHECKS PASSED" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    if "--keep" not in sys.argv:
        d.delete()
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
