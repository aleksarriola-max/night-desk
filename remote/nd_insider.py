"""Form 4 insider transactions -> immutable text evidence files on the Archil disk.

Scope is deliberately narrow and honest: we surface OPEN-MARKET PURCHASES (transaction code P) of at least
MIN_BUY_USD. Sales are not surfaced: they are dominated by 10b5-1 plans, tax withholding and diversification,
so a bare 'insider sold' line carries little information and would be noise.
Each transaction becomes ONE self-contained line, so a claim can point at it as file:line evidence and the
verifier can re-derive shares x price from the line itself."""
import datetime as dt, re, xml.etree.ElementTree as ET
from nd_common import *

MIN_BUY_USD = 100_000
CODES = {"P": "open-market purchase", "S": "open-market sale", "A": "grant/award", "M": "option exercise", "F": "tax withholding",
         "G": "gift", "D": "disposition to issuer", "C": "conversion", "X": "option exercise (in the money)"}


def _strip_ns(xml):
    return re.sub(r'\sxmlns(:\w+)?="[^"]+"', "", xml, count=3)


def _v(node, path):
    n = node.find(path)
    if n is None:
        return None
    x = n.find("value")
    return (x.text if x is not None else n.text or "").strip() or None


def parse_form4(xml):
    """Return {'issuer': sym, 'owners': [(name, role)], 'tx': [dict]} from a Form 4 XML document."""
    root = ET.fromstring(_strip_ns(xml))
    owners = []
    for ro in root.findall("reportingOwner"):
        name = _v(ro, "reportingOwnerId/rptOwnerName") or "?"
        rel = ro.find("reportingOwnerRelationship")
        role = []
        if rel is not None:
            if _v(rel, "isDirector") in ("1", "true"):
                role.append("Director")
            if _v(rel, "isOfficer") in ("1", "true"):
                role.append(_v(rel, "officerTitle") or "Officer")
            if _v(rel, "isTenPercentOwner") in ("1", "true"):
                role.append("10% owner")
        owners.append((name, "/".join(role) or "insider"))
    who = "; ".join(f"{n} ({r})" for n, r in owners) or "?"
    tx = []
    for t in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        try:
            sh = float(_v(t, "transactionAmounts/transactionShares") or 0)
            px = _v(t, "transactionAmounts/transactionPricePerShare")
            tx.append({"date": _v(t, "transactionDate"), "code": _v(t, "transactionCoding/transactionCode") or "?",
                       "ad": _v(t, "transactionAmounts/transactionAcquiredDisposedCode") or "?", "shares": sh,
                       "price": float(px) if px else None, "after": float(_v(t, "postTransactionAmounts/sharesOwnedFollowingTransaction") or 0),
                       "security": (_v(t, "securityTitle") or "?")[:40], "who": who})
        except (TypeError, ValueError):
            continue
    return {"issuer": _v(root, "issuer/issuerTradingSymbol"), "owners": owners, "tx": tx}


def tx_line(x):
    px = "n/a" if x["price"] is None else f"{x['price']:.4f}".rstrip("0").rstrip(".")
    sh = f"{x['shares']:.4f}".rstrip("0").rstrip(".")
    return f"TX {x['date']} | {x['code']} | {x['ad']} | {sh} sh @ {px} | owned after {x['after']:g} | {x['security']} | {x['who']}"


_RX = re.compile(r"^TX (\S+) \| (\w+) \| (\w) \| ([\d.]+) sh @ (\S+) \| owned after \S+ \| .*? \| (.*)$")


def parse_tx_line(line):
    """Inverse of tx_line, used by the verifier to re-derive value from the evidence line itself."""
    m = _RX.match(line or "")
    if not m:
        return None
    d, code, ad, sh, px, who = m.groups()
    return {"date": d, "code": code, "ad": ad, "shares": float(sh), "price": None if px == "n/a" else float(px), "who": who}


def buy_value(x):
    return x["shares"] * x["price"] if x and x["code"] == "P" and x["ad"] == "A" and x.get("price") else 0.0


def doc_text(acc, filed, parsed):
    return "\n".join([f"FORM 4 {acc} filed {filed} | issuer {parsed['issuer']}"] + [tx_line(x) for x in parsed["tx"]]) + "\n"


def load_index(t):
    return {r["acc"]: (ln, r) for ln, r in jl_read(p("corpus", t, "insider", "index.jsonl"))}


def fetch_one(t, meta, as_of, lookback=30, max_new=25):
    cik = meta["cik"]
    sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    r = sub["filings"]["recent"]
    cutoff = (as_of - dt.timedelta(days=lookback)).isoformat()
    idx = load_index(t)
    todo = [i for i in range(len(r["accessionNumber"])) if r["form"][i] == "4" and cutoff <= r["filingDate"][i] <= as_of.isoformat() and r["accessionNumber"][i] not in idx]
    todo.sort(key=lambda i: r["filingDate"][i], reverse=True)  # newest first; the rest is picked up next run
    acceptance_times = r.get("acceptanceDateTime") or []
    new = []
    for i in todo[:max_new]:
        acc, filed, doc = r["accessionNumber"][i], r["filingDate"][i], r["primaryDocument"][i].split("/")[-1]
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"
        try:
            parsed = parse_form4(get(url).decode("utf-8", "replace"))
        except ET.ParseError:
            continue  # unreadable document: skipped, never guessed at
        text = doc_text(acc, filed, parsed)
        path = p("corpus", t, "insider", f"{acc}.txt")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):  # immutable
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        entry = {"acc": acc, "filed": filed, "sha256": sha(text), "lines": text.count("\n"), "url": url,
                 "buy_usd": round(sum(buy_value(x) for x in parsed["tx"]), 2), "fetched": now()}
        if i < len(acceptance_times) and (accepted := acceptance_timestamp(acceptance_times[i])):
            entry["accepted_at"] = accepted.isoformat()
        jl_append(p("corpus", t, "insider", "index.jsonl"), [entry])
        new.append(entry)
    return {"ticker": t, "new": new, "pending": max(0, len(todo) - max_new)}
