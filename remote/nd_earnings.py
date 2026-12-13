"""Earnings module: consensus snapshots (the revision trail), surprise history, descriptive range, rule-based setup.
Source: Yahoo Finance via yfinance (UNOFFICIAL). Pure functions below are testable without any network."""
import datetime as dt, glob, json, math, os, statistics, time
from nd_common import *

SRC = "Yahoo Finance via yfinance, unofficial"


def _f(x):
    try:
        x = float(x)
        return None if math.isnan(x) else round(x, 5)
    except Exception:
        return None


def surprise_pct(est, rep):
    if est is None or rep is None or est == 0:
        return None
    return round((rep - est) / abs(est) * 100, 2)


def pct_text(old, new, signed=True):
    """Percent change only where it means something: same sign and a base of at least 0.10."""
    if old is None or new is None or abs(old) < 0.10 or (old < 0) != (new < 0):
        return "percent not meaningful (near-zero or sign-changing base)" if old is not None and new is not None else ""
    return f"{(new - old) / abs(old) * 100:+.1f}%"


def significant(old, new):
    """Ignore rounding noise: need >=0.1% AND >=0.005 absolute movement."""
    return abs(new - old) >= max(0.005, 0.001 * abs(old))


# ------------------------------------------------------------------ pure logic
def stats(rows, max_n=8):
    """rows: [{d, est, rep}] -> descriptive surprise stats over the most recent max_n prints. Never a forecast."""
    by = {}
    for r in rows:  # latest line for a date wins
        by[r["d"]] = r
    rs = [by[d] for d in sorted(by, reverse=True) if by[d].get("est") is not None and by[d].get("rep") is not None][:max_n]
    sp = [surprise_pct(r["est"], r["rep"]) for r in rs]
    sp = [x for x in sp if x is not None]
    n = len(sp)
    out = {"n": n, "flags": [], "median": None, "q1": None, "q3": None, "beats": 0, "misses": 0, "meets": 0,
           "last_two_missed": False, "dates": [r["d"] for r in rs]}
    if n == 0:
        out["flags"].append("no_history")
        return out
    out["median"] = round(statistics.median(sp), 2)
    if n >= 4:
        q = statistics.quantiles(sp, n=4, method="inclusive")
        out["q1"], out["q3"] = round(q[0], 2), round(q[2], 2)
    out["beats"] = sum(1 for x in sp if x > 0)
    out["misses"] = sum(1 for x in sp if x < 0)
    out["meets"] = n - out["beats"] - out["misses"]
    out["last_two_missed"] = n >= 2 and sp[0] < 0 and sp[1] < 0
    ests = [r["est"] for r in rs]
    if n < 4:
        out["flags"].append("too_few_quarters")
    elif n < 6:
        out["flags"].append("thin_sample")
    if any(abs(e) < 0.10 for e in ests):
        out["flags"].append("near_zero_estimates")
    if any(e > 0 for e in ests) and any(e < 0 for e in ests):
        out["flags"].append("sign_changes")
    if out["q1"] is not None and (out["q3"] - out["q1"]) > 40:
        out["flags"].append("very_wide_distribution")
    return out


SEVERE = {"no_history", "too_few_quarters", "near_zero_estimates", "sign_changes", "very_wide_distribution"}


def expectation_range(consensus, st):
    """EPS interval = consensus moved by this company's own interquartile surprise. Evidence, not a prediction."""
    if consensus is None or st["q1"] is None or SEVERE & set(st["flags"]):
        return None
    lo = consensus + abs(consensus) * st["q1"] / 100
    hi = consensus + abs(consensus) * st["q3"] / 100
    return [round(lo, 3), round(hi, 3)]


def revision_dir(trend):
    """trend: {current, 7d, 30d, 60d, 90d} of the next-quarter consensus. up/down only if BOTH 30d and 90d moves exceed 1%."""
    if not trend or trend.get("current") is None:
        return "unknown", None, None

    def rel(a):
        return None if a in (None, 0) else (trend["current"] - a) / abs(a)
    r30, r90 = rel(trend.get("30d")), rel(trend.get("90d"))
    if r30 is None or r90 is None:
        return "unknown", r30, r90
    if r30 <= -0.01 and r90 <= -0.01:
        return "down", r30, r90
    if r30 >= 0.01 and r90 >= 0.01:
        return "up", r30, r90
    return "flat", r30, r90


def setup_verdict(st, rdir):
    """Stated rules (also printed in README + brief). Descriptive; never buy/sell advice."""
    bad = SEVERE & set(st["flags"])
    if bad:
        return "unreliable", "Surprise history is not informative here (" + ", ".join(sorted(bad)) + "); no tilt is stated."
    beat_rate = st["beats"] / st["n"]
    if st["n"] >= 6 and beat_rate >= 0.75 and st["median"] >= 3 and rdir != "down":
        return "conservative", f"Rule 1: beat in {st['beats']}/{st['n']} prints (median surprise {st['median']:+.1f}%) and consensus not cut -> the bar has looked conservative."
    if st["n"] >= 4 and (st["last_two_missed"] or beat_rate <= 0.40) and rdir != "up":
        why = "last two prints missed" if st["last_two_missed"] else f"beat in only {st['beats']}/{st['n']} prints"
        cut = " and consensus has been cut" if rdir == "down" else ""
        return "high", f"Rule 2: {why}{cut} -> the bar still looks high."
    return "mixed", f"Rule 3: no rule fired (beat {st['beats']}/{st['n']}, median {st['median']:+.1f}%, revisions {rdir}) -> no clear tilt."


# ------------------------------------------------------------------ snapshot IO
def snap_dir(t):
    return p("earnings", t, "snapshots")


def snapshots(t):
    out = []
    for f in sorted(glob.glob(os.path.join(snap_dir(t), "*.json"))):
        out.append((f, jload(f)))
    return out


def comparable(s):
    return {k: v for k, v in s.items() if k not in ("fetched", "observed_at")}


def snapshot_precedes_print(snapshot, print_day):
    """Use captures known strictly before the print date; retrospective seeds cannot qualify."""
    if "backfill" in (snapshot.get("source") or "").lower():
        return False
    captured = snapshot.get("observed_at") or snapshot.get("fetched") or ""
    return bool(captured) and captured[:10] < print_day


def history_rows(t):
    return jl_read(p("earnings", t, "history.jsonl"))


def observed_by(rows, cutoff=None):
    """Order captures chronologically, keeping undated legacy rows only in the current view."""
    eligible = []
    legacy = []
    for ref, row in rows:
        stamp = row.get("observed_at", row.get("fetched"))
        try:
            captured = dt.datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
        except (AttributeError, ValueError):
            captured = None
        if captured is None or captured.utcoffset() is None:
            if cutoff is None:
                legacy.append((ref, row))
        elif cutoff is None or captured <= cutoff:
            eligible.append((captured, ref, row))
    yield from legacy
    for _, ref, row in sorted(eligible, key=lambda item: item[0]):
        yield ref, row


def fetch_one(t, tdy, backfill_days=0):
    import yfinance as yf
    yt = yf.Ticker(t)
    info = {"ticker": t, "status": "ok"}
    cal = {}
    try:
        cal = yt.calendar or {}
    except Exception:
        pass
    ed = yt.get_earnings_dates(limit=12)
    if ed is None or len(ed) == 0:
        return {"ticker": t, "status": "no_data"}
    # ---- history (append-only)
    latest = {r["d"]: (r.get("est"), r.get("rep")) for _, r in observed_by(history_rows(t))}
    response = {}
    conflicts = set()
    for idx, row in ed.iterrows():
        rep, est = _f(row.get("Reported EPS")), _f(row.get("EPS Estimate"))
        if rep is None:
            continue
        if os.environ.get("ND_TODAY") and idx.date() > tdy:
            continue  # replay mode: never ingest prints from after the as-of date
        r = {"d": idx.date().isoformat(), "est": est, "rep": rep, "yahoo_surprise_pct": _f(row.get("Surprise(%)")), "fetched": now()}
        prior = response.setdefault(r["d"], r)
        if (prior["est"], prior["rep"]) != (est, rep):
            conflicts.add(r["d"])
    new_hist = [row for date, row in response.items()
                if date not in conflicts and latest.get(date) != (row["est"], row["rep"])]
    if conflicts:
        info["ambiguous_history_dates"] = sorted(conflicts)
    jl_append(p("earnings", t, "history.jsonl"), new_hist)
    # ---- next date: calendar first; fall back to a FUTURE unreported row (Yahoo's rows can be stale)
    nxt = None
    cd = cal.get("Earnings Date") if isinstance(cal, dict) else None
    if cd:
        d0 = min(cd)
        nxt = d0.isoformat() if d0 >= tdy else None
    if nxt is None:
        fut = [i.date() for i, row in ed.iterrows() if _f(row.get("Reported EPS")) is None and i.date() >= tdy]
        nxt = min(fut).isoformat() if fut else None
    captured = dt.datetime.now(dt.timezone.utc)
    stamp_dt = captured - dt.timedelta(days=backfill_days)
    snap = {"ticker": t, "fetched": stamp_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "observed_at": captured.strftime("%Y-%m-%dT%H:%M:%SZ"), "source": SRC, "next_earnings": nxt, "consensus": None, "trend": None, "revisions": None}
    try:
        ee = yt.earnings_estimate
        if ee is not None and "0q" in ee.index:
            r = ee.loc["0q"]
            snap["consensus"] = {"avg": _f(r.get("avg")), "low": _f(r.get("low")), "high": _f(r.get("high")), "analysts": int(r.get("numberOfAnalysts")) if _f(r.get("numberOfAnalysts")) is not None else None}
        tr = yt.eps_trend
        if tr is not None and "0q" in tr.index:
            r = tr.loc["0q"]
            snap["trend"] = {"current": _f(r.get("current")), "7d": _f(r.get("7daysAgo")), "30d": _f(r.get("30daysAgo")), "60d": _f(r.get("60daysAgo")), "90d": _f(r.get("90daysAgo"))}
        rv = yt.eps_revisions
        if rv is not None and "0q" in rv.index:
            r = rv.loc["0q"]
            snap["revisions"] = {"up7": _f(r.get("upLast7days")), "up30": _f(r.get("upLast30days")), "down30": _f(r.get("downLast30days")), "down7": _f(r.get("downLast7Days"))}
    except Exception as e:
        info["partial"] = f"{type(e).__name__}"
    if backfill_days:
        # Seed: Yahoo's OWN trend table says what consensus was N days ago. Real data, labeled as a backfill.
        tr = snap.get("trend") or {}
        key = "7d" if backfill_days <= 7 else "30d" if backfill_days <= 30 else "90d"
        if tr.get(key) is None:
            return {"ticker": t, "status": "no_trend_for_backfill"}
        snap["consensus"] = {"avg": tr[key], "low": None, "high": None, "analysts": None}
        snap["source"] = SRC + f"; backfill from Yahoo eps_trend ({key} ago)"
        snap["trend"] = None; snap["revisions"] = None
    snaps = snapshots(t)
    wrote = False
    if not snaps or comparable(snaps[-1][1]) != comparable(snap):
        stamp = snap["fetched"].replace("-", "").replace(":", "")
        jsave(os.path.join(snap_dir(t), f"{stamp}.json"), snap)
        wrote = True
    info.update({"snapshot_written": wrote, "new_history_rows": len(new_hist), "next_earnings": nxt})
    return info


def fetch_shard(tickers, tdy, backfill_days=0):
    import yfinance as yf
    try:
        yf.set_tz_cache_location("/tmp/yf_tz")
    except Exception:
        pass
    res, errs = [], []
    for t in tickers:
        for attempt in range(3):
            try:
                res.append(fetch_one(t, tdy, backfill_days)); break
            except Exception as e:
                if attempt == 2:
                    errs.append({"ticker": t, "error": f"{type(e).__name__}: {str(e)[:140]}"})
                time.sleep(2 * (attempt + 1))
        time.sleep(0.4)
    return res, errs
