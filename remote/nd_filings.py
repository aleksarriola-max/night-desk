"""Filings core: EDGAR fetch -> immutable corpus, 8-K item tags, XBRL facts, silent-restatement detection."""
import datetime as dt, json, os, re
from itertools import groupby
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo
from nd_common import *

FORMS = {"8-K", "10-K", "10-Q", "10-K/A", "10-Q/A", "8-K/A"}
PERIODIC = {"10-K", "10-Q"}
ITEMS = {
    "1.01": "Entry into a Material Definitive Agreement", "1.02": "Termination of a Material Definitive Agreement",
    "1.03": "Bankruptcy or Receivership", "2.01": "Completion of Acquisition or Disposition of Assets",
    "2.02": "Results of Operations and Financial Condition", "2.03": "Creation of a Direct Financial Obligation",
    "2.04": "Triggering Events That Accelerate an Obligation", "2.05": "Costs Associated with Exit or Disposal Activities",
    "2.06": "Material Impairments", "3.01": "Notice of Delisting or Failure to Satisfy a Listing Rule",
    "3.02": "Unregistered Sales of Equity Securities", "3.03": "Material Modification to Rights of Security Holders",
    "4.01": "Changes in Registrant's Certifying Accountant", "4.02": "Non-Reliance on Previously Issued Financial Statements",
    "5.01": "Changes in Control of Registrant", "5.02": "Departure or Appointment of Directors or Officers",
    "5.03": "Amendments to Articles or Bylaws", "5.07": "Submission of Matters to a Vote of Security Holders",
    "7.01": "Regulation FD Disclosure", "8.01": "Other Events", "9.01": "Financial Statements and Exhibits",
}
HIGH_SIGNAL = {"1.02", "1.03", "2.04", "2.06", "3.01", "4.01", "4.02", "5.01", "5.02"}
CONCEPTS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "GrossProfit", "OperatingIncomeLoss",
            "NetIncomeLoss", "EarningsPerShareDiluted", "Assets", "Liabilities", "StockholdersEquity",
            "CashAndCashEquivalentsAtCarryingValue", "NetCashProvidedByUsedInOperatingActivities"]


BLOCK = ["p", "div", "br", "tr", "li", "ul", "ol", "table", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "title", "body", "center", "blockquote"]


def html_to_text(raw: bytes) -> str:
    """Block-aware, deterministic text: inline spans stay on one line (no mid-word splits), blocks become lines,
    table cells join with a space. Line numbers in evidence pointers are therefore stable forever."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(raw.decode("utf-8", "replace"), "html.parser")
    for t in soup.find_all(["script", "style", "ix:header"]):
        t.decompose()
    for t in soup.find_all(BLOCK):
        t.insert_before("\n"); t.insert_after("\n")
    for t in soup.find_all(["td", "th"]):
        t.insert_after(" ")
    lines = [re.sub(r"[ \t\u00a0]+", " ", l).strip() for l in soup.get_text("").splitlines()]
    out, blank = [], False
    for l in lines:
        if l:
            out.append(l); blank = False
        elif not blank and out:
            out.append(""); blank = True
    return "\n".join(out).strip() + "\n"


def item_codes(items_field):
    return [x.strip() for x in (items_field or "").split(",") if x.strip()]


def load_index(t):
    """corpus/<T>/index.jsonl is append-only: one line per filing, never rewritten."""
    return {r["acc"]: (ln, r) for ln, r in jl_read(p("corpus", t, "index.jsonl"))}


def earnings_exhibit_links(raw, index_url):
    """Read exhibits 99.x from the SEC index, keeping only direct documents in the accession."""
    from bs4 import BeautifulSoup

    table = BeautifulSoup(raw, "html.parser").find("table", summary="Document Format Files")
    if table is None:
        raise ValueError("SEC filing index is missing the document table")
    accession = urlsplit(index_url).path.rsplit("/", 1)[0]
    links = {}
    for row in table.find_all("tr"):
        cells = row.find_all("td", recursive=False)
        if len(cells) < 4:
            continue
        kind = cells[3].get_text(strip=True).upper()
        link = cells[2].find("a", href=True)
        if not re.fullmatch(r"EX-99\.\d+", kind) or not link:
            continue
        url = urlsplit(urljoin(index_url, link["href"]))
        folder, filename = url.path.rsplit("/", 1)
        if (url.scheme == "https" and url.netloc == "www.sec.gov" and folder == accession
                and not url.query and not url.fragment
                and re.fullmatch(r"[A-Za-z0-9_.-]+\.html?", filename, re.IGNORECASE)):
            links[url.geturl()] = kind
    return links


def filing_acceptance_time(index_html):
    """Return the Eastern wall time displayed in EDGAR's filing index."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(index_html, "html.parser")
    for label in soup.select(".infoHead"):
        if label.get_text(strip=True) == "Accepted":
            value = label.find_next_sibling(class_="info")
            if value is not None:
                return dt.datetime.strptime(value.get_text(strip=True), "%Y-%m-%d %H:%M:%S").isoformat()
    return None


def acceptance_timestamp(value):
    try:
        stamp = dt.datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return stamp if stamp.utcoffset() is not None else None


def archived_filing_acceptance(entry, manifest):
    stamp = acceptance_timestamp(entry.get("accepted_at"))
    if stamp is not None:
        return stamp
    if manifest and manifest.get("acc") == entry["acc"]:
        eastern = manifest.get("accepted_eastern")
        if eastern:
            try:
                return dt.datetime.fromisoformat(eastern).replace(tzinfo=ZoneInfo("America/New_York"))
            except (TypeError, ValueError):
                return None
    return None


def archive_earnings_exhibits(ticker, entry):
    """Commit the manifest after the exhibit text, so interrupted batches can be retried."""
    acc = entry["acc"]
    folder = p("corpus", ticker, "exhibits")
    manifest = os.path.join(folder, f"{acc}.json")
    if os.path.exists(manifest):
        return
    index_url = entry["url"].rsplit("/", 1)[0] + f"/{acc}-index.htm"
    exhibits = []
    index_html = get(index_url)
    accepted = filing_acceptance_time(index_html)
    for url, kind in earnings_exhibit_links(index_html, index_url).items():
        name = f"{acc}-{url.rsplit('/', 1)[-1]}.txt"
        dest = os.path.join(folder, name)
        if not os.path.exists(dest):
            text = html_to_text(get(url))
            if not text.strip():
                raise ValueError("SEC exhibit has no extractable text")
            os.makedirs(folder, exist_ok=True)
            with open(dest + ".tmp", "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            os.replace(dest + ".tmp", dest)
        with open(dest, "rb") as f:
            content = f.read()
        exhibits.append({"type": kind, "url": url, "path": f"corpus/{ticker}/exhibits/{name}",
                         "sha256": sha(content), "lines": content.count(b"\n")})
    document = {"acc": acc, "filed": entry["filed"], "index_url": index_url, "exhibits": exhibits}
    if accepted is not None:
        document.update(accepted_eastern=accepted, index_sha256=sha(index_html))
    jsave(manifest, document)


def verify_earnings_exhibits():
    """Verify archived exhibit bytes independently of the brief claim ledger."""
    checked = 0
    errors = []
    for manifest_path in sorted(Path(p("corpus")).glob("*/exhibits/*.json")):
        manifest_ref = manifest_path.relative_to(p()).as_posix()
        try:
            manifest = jload(manifest_path)
            if manifest["acc"] != manifest_path.stem or not isinstance(manifest["exhibits"], list):
                raise ValueError("invalid accession or exhibit list")
        except (KeyError, TypeError, OSError, ValueError) as exc:
            errors.append({"path": manifest_ref, "reason": f"invalid manifest: {type(exc).__name__}"})
            continue

        expected_parent = manifest_path.parent.relative_to(p()).as_posix()
        for item in manifest["exhibits"]:
            ref = manifest_ref
            try:
                ref = item["path"]
                filename = ref.rsplit("/", 1)[-1]
                if ref != f"{expected_parent}/{filename}" or not re.fullmatch(
                    re.escape(manifest["acc"]) + r"-[A-Za-z0-9_.-]+\.html?\.txt", filename, re.IGNORECASE
                ):
                    raise ValueError("invalid archive path")
                path = manifest_path.parent / filename
                if path.is_symlink():
                    raise ValueError("invalid archive path")
                content = path.read_bytes()
                if sha(content) != item["sha256"] or content.count(b"\n") != item["lines"]:
                    raise ValueError("archive hash or line count changed")
                checked += 1
            except OSError:
                errors.append({"path": ref, "reason": "archive missing or unreadable"})
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                detail = str(exc) if isinstance(exc, ValueError) else "invalid exhibit entry"
                errors.append({"path": ref, "reason": detail})
    return {"verified": checked, "errors": errors}


def fetch_one(t, meta, as_of, lookback_days, max_new, keep_periodic=2):
    cik = meta["cik"]
    idx = load_index(t)
    sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    r = sub["filings"]["recent"]
    cutoff = (as_of - dt.timedelta(days=lookback_days)).isoformat()
    want, per_count = [], {}
    for i in range(len(r["accessionNumber"])):
        form, filed = r["form"][i], r["filingDate"][i]
        if form not in FORMS or filed > as_of.isoformat():
            continue
        base = form.split("/")[0]
        recent_enough = filed >= cutoff
        if base in ("10-K", "10-Q") and form in PERIODIC:
            per_count[form] = per_count.get(form, 0) + 1
            keep = per_count[form] <= keep_periodic or recent_enough  # latest N of each, for risk-language diffs
        else:
            keep = recent_enough
        if keep:
            want.append(i)
    acceptance_times = r.get("acceptanceDateTime") or []
    new, appended = [], []
    for i in want:
        acc = r["accessionNumber"][i]
        if acc in idx:
            continue
        if len(new) >= max_new:
            continue  # resumable: picked up next run
        doc, form, filed = r["primaryDocument"][i], r["form"][i], r["filingDate"][i]
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"
        text = html_to_text(get(url))
        path = p("corpus", t, "filings", f"{acc}.txt")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):  # immutable corpus
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        entry = {"acc": acc, "form": form, "filed": filed, "items": r["items"][i], "url": url,
                 "reportDate": r["reportDate"][i], "sha256": sha(text), "lines": text.count("\n"), "fetched": now()}
        if i < len(acceptance_times) and (accepted := acceptance_timestamp(acceptance_times[i])):
            entry["accepted_at"] = accepted.isoformat()
        jl_append(p("corpus", t, "index.jsonl"), [entry])  # persist per filing: a timeout never loses progress
        new.append(entry)
    # Include previously indexed earnings releases so a missing exhibit can be recovered.
    for i in want:
        acc = r["accessionNumber"][i]
        entry = idx.get(acc, (None, None))[1]
        if entry and entry["form"] in ("8-K", "8-K/A") and "2.02" in item_codes(entry["items"]):
            archive_earnings_exhibits(t, entry)
    for entry in new:
        if entry["form"] in ("8-K", "8-K/A") and "2.02" in item_codes(entry["items"]):
            archive_earnings_exhibits(t, entry)
    return {"ticker": t, "new": new, "considered": len(want), "total": len(load_index(t))}


# ---------------------------------------------------------------- XBRL facts (append-only JSONL)
def fetch_facts(t, meta, as_of):
    """Append new facts for selected concepts; existing lines never change (evidence stays valid)."""
    j = json.loads(get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{meta['cik']:010d}.json"))
    us = j.get("facts", {}).get("us-gaap", {})
    path = p("corpus", t, "facts.jsonl")
    have = {(r["c"], r["u"], r.get("s"), r["e"], r["a"]) for _, r in jl_read(path)}
    floor = (as_of - dt.timedelta(days=3 * 366)).isoformat()
    rows = []
    for c in CONCEPTS:
        for unit, facts in us.get(c, {}).get("units", {}).items():
            for f in facts:
                if f["end"] < floor or f["filed"] > as_of.isoformat() or f["form"] not in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
                    continue
                key = (c, unit, f.get("start"), f["end"], f["accn"])
                if key in have:
                    continue
                have.add(key)
                rows.append({"c": c, "u": unit, "s": f.get("start"), "e": f["end"], "v": f["val"], "a": f["accn"],
                             "fp": f.get("fp"), "fy": f.get("fy"), "form": f["form"], "filed": f["filed"]})
    rows.sort(key=lambda r: (r["filed"], r["a"], r["c"], r["e"], r["s"] or ""))
    jl_append(path, rows)
    return len(rows)


def _split_like(r):
    """True if the ratio is ~k or ~1/k for an integer k in 2..20 (a split adjustment, not a restatement)."""
    r = abs(r)
    for k in range(2, 21):
        if abs(r - k) / k < 0.02 or abs(r - 1 / k) * k < 0.02:
            return True
    return False


def restatements(t, min_rel=0.005, *, conflicts=None):
    """Same concept+period reported with a different value in a LATER filing. Returns list with line refs."""
    rows = jl_read(p("corpus", t, "facts.jsonl"))
    grp = {}
    for ln, r in rows:
        grp.setdefault((r["c"], r["u"], r["s"], r["e"]), []).append((ln, r))
    out = []
    for k, lst in grp.items():
        lst.sort(key=lambda x: (x[1]["filed"], x[0]))
        days = []
        for _, group in groupby(lst, key=lambda item: item[1]["filed"]):
            filings = list(group)
            # Companyfacts has filing dates. A day with conflicting values has no proven last value.
            consistent = len({row["v"] for _, row in filings}) == 1
            days.append(filings[-1] if consistent else None)
            if not consistent and conflicts is not None:
                conflicts.append(filings)
        for prior, current in zip(days, days[1:]):
            if prior is None or current is None:
                continue
            l0, a = prior
            l1, b = current
            if a["v"] == b["v"] or a["a"] == b["a"]:
                continue
            base = max(abs(a["v"]), 1e-9)
            rel = (b["v"] - a["v"]) / base
            if k[1].endswith("/shares") and a["v"] and b["v"] and _split_like(b["v"] / a["v"]):
                continue  # per-share values rescaled by a stock split are not restatements
            if abs(rel) >= min_rel:
                out.append({"ticker": t, "concept": k[0], "unit": k[1], "start": k[2], "end": k[3],
                            "old_line": l0, "new_line": l1, "old": a["v"], "new": b["v"], "rel": rel,
                            "old_acc": a["a"], "new_acc": b["a"], "new_filed": b["filed"]})
    return out
