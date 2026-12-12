import json, os
from nd_common import p, sha, jl_append, jsave


def watch(*tickers):
    jsave(p("watchlist.json"), {"tickers": {t: {"cik": 1, "name": f"{t} Inc"} for t in tickers}})


def filing(t, acc, form, filed, items="", lines=None):
    text = "\n".join(lines or ([f"FORM {form}"] + [f"Item {i}. something" for i in items.split(",") if i] + ["body text"])) + "\n"
    path = p("corpus", t, "filings", f"{acc}.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8", newline="\n").write(text)
    jl_append(p("corpus", t, "index.jsonl"), [{"acc": acc, "form": form, "filed": filed, "items": items, "url": "u", "reportDate": filed, "sha256": sha(text), "lines": text.count("\n"), "fetched": "x"}])
    return path


def snapshot(t, fetched, avg, nxt="2026-12-16", trend=None, rev=None):
    s = {"ticker": t, "fetched": fetched, "source": "test", "next_earnings": nxt,
         "consensus": None if avg is None else {"avg": avg, "low": avg - 0.1, "high": avg + 0.1, "analysts": 10},
         "trend": trend, "revisions": rev}
    jsave(p("earnings", t, "snapshots", fetched.replace("-", "").replace(":", "") + ".json"), s)


def history(t, rows):
    jl_append(p("earnings", t, "history.jsonl"), [{"d": d, "est": e, "rep": r, "yahoo_surprise_pct": None, "fetched": "x"} for d, e, r in rows])


def tree_hash():
    import hashlib
    h = hashlib.sha256()
    from nd_common import ROOT
    for dp, _, fs in sorted(os.walk(ROOT)):
        for f in sorted(fs):
            if f == "runs.jsonl":
                continue
            fp = os.path.join(dp, f)
            h.update(fp.encode()); h.update(open(fp, "rb").read())
    return h.hexdigest()
