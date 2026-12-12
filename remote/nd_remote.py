#!/usr/bin/env python3
"""Night Desk — entry point that runs INSIDE an Archil exec (microVM) with the disk at /mnt/archil.
Each subcommand prints one JSON object as its last stdout line. Secrets (SEC contact) arrive only as env of a streamed exec."""
import argparse, datetime as dt, json, sys, time, traceback
from nd_common import *
import nd_filings as F, nd_earnings as E, nd_engine as G, nd_insider as I, nd_backtest as B


BUDGET = float(os.environ.get("ND_BUDGET", "230"))  # seconds of work per exec: an exec is hard-capped at 5 minutes, so a big shard stops cleanly and defers the rest


def shard(names, spec, only=None):
    i, n = (int(x) for x in spec.split("/"))
    mine = [t for k, t in enumerate(sorted(names)) if k % n == i]
    return [t for t in mine if not only or t in only.split(",")]


def cmd_init(a):
    tickers = [t.strip().upper() for t in a.tickers.split(",") if t.strip()]
    m = json.loads(get("https://www.sec.gov/files/company_tickers.json"))
    by = {v["ticker"].upper(): v for v in m.values()}
    cur = jload(p("watchlist.json"), {"tickers": {}})["tickers"]
    missing = []
    for t in tickers:
        if t in by:
            cur[t] = {"cik": int(by[t]["cik_str"]), "name": by[t]["title"]}
        else:
            missing.append(t)
    jsave(p("watchlist.json"), {"tickers": cur, "updated": now()})
    st = jload(p("state.json"), {"created": now(), "tickers": {}})
    for t in cur:
        st["tickers"].setdefault(t, {})
    jsave(p("state.json"), st)
    print(json.dumps({"ok": True, "tickers": len(cur), "missing": missing}))


def cmd_fetch_filings(a):
    wl = jload(p("watchlist.json"), {"tickers": {}})["tickers"]
    as_of = dt.date.fromisoformat(a.as_of) if a.as_of else today()
    res, errs, deferred = [], [], []
    dl = time.time() + BUDGET
    for t in shard(wl, a.shard, a.tickers):
        if time.time() > dl:
            deferred.append(t); continue
        try:
            r = F.fetch_one(t, wl[t], as_of, a.lookback, a.max_new)
            if any(e["form"] in F.PERIODIC for e in r["new"]) or not os.path.exists(p("corpus", t, "facts.jsonl")):
                r["facts_added"] = F.fetch_facts(t, wl[t], as_of)
            res.append(r)
        except Exception as e:  # one bad ticker must not sink the shard
            errs.append({"ticker": t, "error": f"{type(e).__name__}: {str(e)[:160]}"})
    print(json.dumps({"ok": not errs, "shard": a.shard, "results": res, "errors": errs, "deferred": deferred}))


def cmd_fetch_earnings(a):
    wl = jload(p("watchlist.json"), {"tickers": {}})["tickers"]
    mine, res, errs, deferred = shard(wl, a.shard, a.tickers), [], [], []
    dl = time.time() + BUDGET
    for k, t in enumerate(mine):
        if time.time() > dl:
            deferred += mine[k:]; break
        r, e = E.fetch_shard([t], today(), a.backfill_days)
        res += r; errs += e
    print(json.dumps({"ok": not errs, "shard": a.shard, "results": res, "errors": errs, "deferred": deferred}))


def cmd_fetch_insiders(a):
    wl = jload(p("watchlist.json"), {"tickers": {}})["tickers"]
    as_of = dt.date.fromisoformat(a.as_of) if a.as_of else today()
    res, errs, deferred = [], [], []
    dl = time.time() + BUDGET
    for t in shard(wl, a.shard, a.tickers):
        if time.time() > dl:
            deferred.append(t); continue
        try:
            res.append(I.fetch_one(t, wl[t], as_of, min(a.lookback, 30), a.max_new))
        except Exception as e:
            errs.append({"ticker": t, "error": f"{type(e).__name__}: {str(e)[:160]}"})
    print(json.dumps({"ok": not errs, "shard": a.shard, "results": res, "errors": errs, "deferred": deferred}))


def cmd_night(a):
    r = G.night(day=a.day, no_write=a.no_write, coverage_id=a.coverage_id, attempt_id=a.attempt_id)
    print(json.dumps(r))


def cmd_query(a):
    import base64
    print(json.dumps(G.run_query(base64.b64decode(a.sql_b64).decode(), a.limit)))


def cmd_backtest(a):
    print(json.dumps(B.run(sorted(jload(p("watchlist.json"), {"tickers": {}})["tickers"]), point_in_time=a.point_in_time)))


def cmd_packet(a):
    print(json.dumps(G.packet(a.ticker, a.eps_as_of, a.transcripts_as_of, a.filings_as_of, as_of=a.as_of)))


def cmd_verify(a):
    print(json.dumps(G.verify_all()))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("init"); s.add_argument("--tickers", required=True); s.set_defaults(f=cmd_init)
    for name, f in (("fetch-filings", cmd_fetch_filings), ("fetch-earnings", cmd_fetch_earnings), ("fetch-insiders", cmd_fetch_insiders)):
        s = sp.add_parser(name); s.add_argument("--shard", default="0/1"); s.add_argument("--tickers")
        s.add_argument("--as-of"); s.add_argument("--lookback", type=int, default=45); s.add_argument("--max-new", type=int, default=40)
        s.add_argument("--backfill-days", type=int, default=0)
        s.set_defaults(f=f)
    s = sp.add_parser("night"); s.add_argument("--day"); s.add_argument("--no-write", action="store_true"); s.add_argument("--coverage-id"); s.add_argument("--attempt-id"); s.set_defaults(f=cmd_night)
    s = sp.add_parser("verify"); s.set_defaults(f=cmd_verify)
    s = sp.add_parser("query"); s.add_argument("sql_b64"); s.add_argument("--limit", type=int, default=500); s.set_defaults(f=cmd_query)
    s = sp.add_parser("backtest"); s.add_argument("--point-in-time", action="store_true"); s.set_defaults(f=cmd_backtest)
    s = sp.add_parser("packet"); s.add_argument("ticker"); s.add_argument("--eps-as-of"); s.add_argument("--transcripts-as-of"); s.add_argument("--filings-as-of"); s.add_argument("--as-of"); s.set_defaults(f=cmd_packet)
    a = ap.parse_args()
    try:
        a.f(a)
    except SystemExit:
        raise
    except Exception:
        print(json.dumps({"ok": False, "error": traceback.format_exc()[-900:]}))
        sys.exit(1)


if __name__ == "__main__":
    main()
