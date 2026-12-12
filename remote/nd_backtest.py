"""Backtest of the history-only part of the setup rules, offline, over prints already on the disk (no requests).

For every print i that has at least 6 earlier prints, apply the stated rules to ONLY the earlier prints (stats over the last 8, with revisions
treated as flat because past consensus trails are not on the disk), then compare the verdict with what the print actually did.
This reports what happened, with sample sizes and intervals. It is not a trading result and the sample is small and overlapping."""
import math
import nd_earnings as E
from nd_common import *

MIN_PRIOR = 6


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return (round(max(0, c - h), 3), round(min(1, c + h), 3))


def rows_for(t):
    by = {}
    for _, r in E.history_rows(t):
        by[r["d"]] = r
    return [by[d] for d in sorted(by) if by[d].get("est") is not None and by[d].get("rep") is not None]


def run(tickers):
    buckets = {}
    def add(name, sp):
        b = buckets.setdefault(name, {"n": 0, "beats": 0, "misses": 0, "meets": 0, "sp": []})
        b["n"] += 1; b["sp"].append(sp)
        b["beats" if sp > 0 else "misses" if sp < 0 else "meets"] += 1
    used = 0
    for t in tickers:
        rows = rows_for(t)
        for i in range(MIN_PRIOR, len(rows)):
            sp = E.surprise_pct(rows[i]["est"], rows[i]["rep"])
            if sp is None:
                continue
            v, _ = E.setup_verdict(E.stats(rows[:i]), "flat")
            add(v, sp); add("ALL", sp); used += 1
    out = {"prints_evaluated": used, "tickers": len(tickers), "rows": [], "caveats": [
        "Windows overlap and prints of one company are not independent: intervals are optimistic.",
        "Past consensus revision trails are not on the disk, so revisions are treated as flat: only the history part of Rule 1 and Rule 2 is tested.",
        "The watchlist was chosen from recent reporters: survivorship and selection bias are possible.",
        "Yahoo's history is unofficial and covers about 12 prints per company.",
        "Descriptive only; not a trading result and not a recommendation."]}
    base = buckets.get("ALL")
    for name in ("conservative", "high", "mixed", "unreliable", "ALL"):
        b = buckets.get(name)
        if not b:
            out["rows"].append({"verdict": name, "n": 0})
            continue
        lo, hi = wilson(b["beats"], b["n"])
        sp = sorted(b["sp"])
        out["rows"].append({"verdict": name, "n": b["n"], "beat_rate": round(b["beats"] / b["n"], 3), "beat_ci95": [lo, hi],
                            "median_surprise_pct": round(sp[len(sp) // 2], 2), "base_beat_rate": round(base["beats"] / base["n"], 3) if base else None})
    return out
