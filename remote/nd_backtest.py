"""Backtest of the history-only part of the setup rules, offline, over prints already on the disk (no requests).

For every print i that has at least 6 earlier prints, apply the stated rules to ONLY the earlier prints (stats over the last 8, with revisions
treated as flat because past consensus trails are not on the disk), then compare the verdict with what the print actually did.
This reports what happened, with sample sizes and intervals. It is not a trading result and the sample is small and overlapping."""
import math
from zoneinfo import ZoneInfo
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


def latest_complete_rows(history):
    by = {}
    for line, r in history:
        by[r["d"]] = {**r, "archive_line": line}
    return [by[d] for d in sorted(by) if by[d].get("est") is not None and by[d].get("rep") is not None]


def run(tickers, *, point_in_time=False):
    buckets = {}
    def add(name, sp):
        b = buckets.setdefault(name, {"n": 0, "beats": 0, "misses": 0, "meets": 0, "sp": []})
        b["n"] += 1; b["sp"].append(sp)
        b["beats" if sp > 0 else "misses" if sp < 0 else "meets"] += 1
    used, unavailable = 0, 0
    folds = []
    for t in tickers:
        history = E.history_rows(t)
        rows = latest_complete_rows(E.observed_by(history))
        for i, actual in enumerate(rows):
            if i < MIN_PRIOR:
                continue
            sp = E.surprise_pct(actual["est"], actual["rep"])
            if sp is None:
                continue
            prior = rows[:i]
            if point_in_time:
                # An earnings date alone cannot place a same-day capture before the release.
                cutoff = dt.datetime.combine(dt.date.fromisoformat(actual["d"]), dt.time(),
                                             tzinfo=ZoneInfo("America/New_York"))
                prior = [row for row in latest_complete_rows(E.observed_by(history, cutoff))
                         if row["d"] < actual["d"]]
            stats = E.stats(prior)
            if point_in_time:
                archive = f"earnings/{t}/history.jsonl"
                inputs = {row["d"]: row["archive_line"] for row in prior}
                fold = {"ticker": t, "earnings_date": actual["d"], "cutoff": cutoff.isoformat(),
                        "outcome_ref": f'{archive}:L{actual["archive_line"]}', "observed_surprise_pct": sp,
                        "usable_training_count": stats["n"],
                        "training_refs": [f"{archive}:L{inputs[date]}" for date in stats["dates"]]}
                folds.append(fold)
                if stats["n"] < MIN_PRIOR:
                    fold["status"] = "insufficient_observed_history"
                    unavailable += 1
                    continue
                fold["status"] = "scored"
            if not stats["n"]:
                continue
            v, _ = E.setup_verdict(stats, "flat")
            if point_in_time:
                fold["verdict"] = v
            add(v, sp); add("ALL", sp); used += 1
    out = {"prints_evaluated": used, "tickers": len(tickers), "rows": [], "caveats": [
        "Windows overlap and prints of one company are not independent: intervals are optimistic.",
        "Past consensus revision trails are not on the disk, so revisions are treated as flat: only the history part of Rule 1 and Rule 2 is tested.",
        "The watchlist was chosen from recent reporters: survivorship and selection bias are possible.",
        "Yahoo's history is unofficial and its depth varies by company.",
        "Descriptive only; not a trading result and not a recommendation."]}
    out["history_mode"] = "point_in_time" if point_in_time else "latest_provider_versions"
    out["insufficient_observed_history"] = unavailable
    if point_in_time:
        out["folds"] = folds
        out["caveats"].append("Signals use only earlier prints captured by midnight Eastern at the start of the event date. Outcomes use the latest provider version.")
    else:
        out["caveats"].append("Training rows use the latest observed provider versions and may include retrospective revisions.")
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
