#!/usr/bin/env python3
"""Scale proof: run a COLD N-ticker night shift on a scratch Archil disk, then a warm no-change run, and report wall time,
verified claims and coverage. Usage: python scripts/scale_test.py [--n 100] [--keep]"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nightdesk import archil_io as A

DISK = "nightdesk-scale"
POOL = """AAPL MSFT NVDA AMZN GOOGL META AVGO TSLA BRK-B LLY JPM V XOM UNH MA COST HD PG JNJ ORCL ABBV BAC KO MRK CVX CRM AMD NFLX PEP TMO ADBE WMT LIN ACN MCD CSCO ABT DHR GE TXN QCOM INTU VZ AMGN IBM PM CAT NOW ISRG DIS SPGI UBER GS RTX PFE LOW HON UNP AXP BKNG NEE T SYK ELV COP LMT MS BLK PLD TJX MDT ETN VRTX MU PANW ADI REGN LRCX KLAC C BSX MMC SBUX CB ADP FI GILD BMY AMAT MDLZ DE ANET SNPS CDNS CRWD PLTR COIN MSTR RH LULU NKE""".split()


def main():
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 100
    A.load_env()
    wl = ",".join(POOL[:n])
    def cli(*a):
        t = time.time()
        r = subprocess.run([sys.executable, "-m", "nightdesk.cli", "--disk", DISK, *a], capture_output=True, text=True, cwd=os.path.join(os.path.dirname(__file__), ".."))
        return r.returncode, r.stdout + r.stderr, time.time() - t
    rc, out, t1 = cli("run", "--watchlist", wl, "--shards", "4")
    line = [l for l in out.splitlines() if l.startswith("--- ")]
    print(f"COLD  {n} tickers: rc={rc} {t1:.0f}s", *line, sep="\n  ")
    if rc:
        print("  COLD FAILURE TAIL:", out[-1800:], flush=True)
    rc2, out2, t2 = cli("run", "--shards", "4")
    print(f"WARM  rc={rc2} {t2:.0f}s", *[l for l in out2.splitlines() if l.startswith("--- ")], sep="\n  ")
    d = A.connect(DISK, create=False)
    print("Archil usage this month:", d.monthly_usage, flush=True)
    rc3, out3, _ = cli("verify")
    print("verify ok:", rc3 == 0)
    if "--keep" not in sys.argv:
        d.delete(); print("scratch disk deleted")


if __name__ == "__main__":
    main()
