"""Engine: diff -> claims -> templated brief -> RE-DERIVING verifier -> commit. No LLM anywhere: code computes and writes.
Runs inside one exec (reads/writes only the Archil disk); pure helpers are importable for tests."""
import base64
import datetime as dt, difflib, hashlib, json, os, re, sqlite3, tempfile
from contextlib import closing
from pathlib import Path
from nd_common import *
import nd_filings as F
import nd_earnings as E
import nd_insider as I

SETUP_WINDOW_DAYS = 30
FIRST_RUN_WINDOW_DAYS = 7
PRIORITY = {"restatement": 0, "filing_high": 1, "insider_buy": 2, "risk_change": 3, "new_print": 4, "belief_change": 4.5, "eps_basis": 5.5, "estimate_revision": 5, "date_change": 6, "new_filing": 7, "filing_batch": 8}


# ============================================================ evidence + claims
def ev(rel, line):
    txt = read_line(p(rel), line)
    return {"path": rel, "line": line, "line_sha256": sha(txt or ""), "preview": (txt or "")[:240]}


def evs(rel, lines):
    return [ev(rel, l) for l in lines if l]


def mk(kind, t, text, evidence, data, marks=None):
    cid = sha(json.dumps([kind, t, data], sort_keys=True))[:10]
    return {"id": cid, "kind": kind, "ticker": t, "text": text, "evidence": evidence, "data": data, "marks": marks or {}}


def public_filing_changes(claims):
    """Project independently verified filing claims without exposing raw evidence text."""
    indexes = {}
    changes = []
    for claim in claims:
        if claim["kind"] not in {"new_filing", "filing_high"}:
            continue
        ticker = claim["ticker"]
        if ticker not in indexes:
            indexes[ticker] = F.load_index(ticker)
        data = claim["data"]
        indexed = indexes[ticker].get(data["acc"])
        if not indexed or not indexed[1].get("url"):
            continue
        evidence = claim["evidence"][-1]
        changes.append({
            "ticker": ticker, "kind": claim["kind"], "accession": data["acc"],
            "form": data["form"], "filed": data["filed"], "source_url": indexed[1]["url"],
            "filing_sha256": data["sha256"], "line": evidence["line"],
            "line_sha256": evidence["line_sha256"],
        })
    return changes


def fmt_refs(evidence):
    by = {}
    for e in evidence:
        by.setdefault(e["path"], []).append(e["line"])
    out = []
    for path, ls in by.items():
        ls = sorted(set(ls)); rs = []; s = prev = None
        for l in ls:
            if s is None:
                s = prev = l
            elif l == prev + 1:
                prev = l
            else:
                rs.append((s, prev)); s = prev = l
        rs.append((s, prev))
        out.append(f"[{path}:" + ",".join(f"L{a}" if a == b else f"L{a}-L{b}" for a, b in rs) + "]")
    return " ".join(out)


# ============================================================ risk-language diff (Item 1A)
_S = re.compile(r"^item\s*1a\b", re.I)
_E = re.compile(r"^item\s*(1b|2)\b", re.I)


def _is_1a(lines, i):
    if not _S.match(lines[i].strip()):
        return False
    nxt = " ".join(l for l in lines[i + 1:i + 4] if l.strip())[:60]
    return "risk" in (lines[i] + " " + nxt).lower()


def item1a(path):
    try:
        lines = open(path, errors="replace").read().split("\n")
    except FileNotFoundError:
        return []
    best = None
    for i in range(len(lines)):
        if _is_1a(lines, i):
            e = next((j for j in range(i + 1, len(lines)) if _E.match(lines[j].strip())), len(lines))
            if best is None or (e - i) > (best[1] - best[0]):
                best = (i, e)
    if not best:
        return []
    return [(i + 1, lines[i]) for i in range(best[0] + 1, best[1]) if len(lines[i].split()) >= 12]


def _norm(s):
    return " ".join(re.sub(r"[^a-z0-9 ]", "", s.lower()).split())


def risk_diff(new_path, old_path):
    N, O = item1a(new_path), item1a(old_path)
    if not N or not O:
        return None
    nk = [(ln, _norm(t), t) for ln, t in N]
    ok = [(ln, _norm(t), t) for ln, t in O]
    oset, nset = {k for _, k, _ in ok}, {k for _, k, _ in nk}
    added = [x for x in nk if x[1] not in oset]
    removed = [x for x in ok if x[1] not in nset]
    modified, used = [], set()
    rem_sets = [(set(k.split()), x) for x in removed for k in [x[1]]]
    for a in list(added):
        aset = set(a[1].split())
        for j, (rs, r) in enumerate(rem_sets):
            if j in used:
                continue
            jac = len(aset & rs) / max(1, len(aset | rs))
            if jac >= 0.6 and difflib.SequenceMatcher(None, a[1], r[1]).ratio() >= 0.8:
                modified.append((a[0], r[0])); used.add(j); added.remove(a); break
    removed = [r for j, (_, r) in enumerate(rem_sets) if j not in used]
    return {"added": [(l, t) for l, _, t in added], "removed": [(l, t) for l, _, t in removed], "modified": modified, "n_new": len(N), "n_old": len(O)}


# Deterministic theme families for NEW risk-factor paragraphs. Plain keyword rules, so a skeptic can read, dispute and re-run them.
THEMES = {
    "litigation": r"\blawsuits?\b|\blitigation\b|\bclass action|\bsubpoena|\bgovernment investigation|\bsettlement",
    "cybersecurity": r"\bcyber|\bransomware|\bdata breach|\bsecurity incident|\bunauthorized access",
    "tariffs and trade": r"\btariffs?\b|\bexport controls?\b|\btrade restrictions?\b|\bsanctions?\b|\btrade war",
    "liquidity and going concern": r"\bgoing concern|\bsubstantial doubt|\bcovenants?\b|\bliquidity\b|\brefinanc",
    "customer concentration": r"\blargest customers?\b|\blimited number of customers|\bconcentration of (our )?(revenue|customers)|\bsignificant portion of our (revenue|sales)",
    "AI": r"\bartificial intelligence|\bgenerative ai\b|\bmachine learning\b",
    "supply chain": r"\bsupply chain|\bsole[- ]source|\bsingle[- ]source|\bsupply shortages?\b",
    "key people": r"\bkey personnel|\bsuccession\b|\bretain (our )?(key|senior)|\bexecutive officers",
    "digital assets": r"\bbitcoin|\bdigital assets?\b|\bcrypto",
}
_THEME_RX = {k: re.compile(v, re.I) for k, v in THEMES.items()}


def themes_of(text):
    return sorted(k for k, rx in _THEME_RX.items() if rx.search(text or ""))


# ============================================================ state
def load_state():
    return jload(p("state.json"), {"created": now(), "tickers": {}})


def watchlist():
    return jload(p("watchlist.json"), {"tickers": {}})["tickers"]


def rel(path):
    return os.path.relpath(path, ROOT)


def filing_anchor(t, acc, form):
    path = p("corpus", t, "filings", f"{acc}.txt")
    pred = (lambda l: re.match(r"^item\s+\d\.\d\d", l, re.I)) if form.startswith("8-K") else (lambda l: re.match(r"^(annual report|quarterly report|form\s+10-[kq])", l, re.I))
    ln, txt = find_line(path, lambda l: bool(pred(l)))
    if ln is None:
        ln, txt = find_line(path, lambda l: bool(l.strip()))
    return ln, (txt or "")[:100]


# ============================================================ claim builders
def build_change_claims(t, name, state, tdy):
    claims, notes = [], {"risk_compared": 0, "risk_unchanged": 0}
    ts = state["tickers"].setdefault(t, {})
    briefed = set(ts.get("briefed", []))
    idx = F.load_index(t)
    new = sorted([(r["filed"], acc) for acc, (_, r) in idx.items() if acc not in briefed])
    new_accs = {a for _, a in new}
    # --- restatements first (facts are the strongest signal)
    fact_conflicts = []
    rs = [r for r in F.restatements(t, conflicts=fact_conflicts) if r["new_acc"] in new_accs]
    recent_conflicts = [rows for rows in fact_conflicts if any(row["a"] in new_accs for _, row in rows)]
    if recent_conflicts:
        notes.setdefault("extra", []).append(
            f"{t}: {len(recent_conflicts)} same-day XBRL fact groups disagree. "
            "Filing dates alone leave their revision order unresolved."
        )
        for rows in recent_conflicts[:3]:
            fact = rows[0][1]
            path = f"corpus/{t}/facts.jsonl"
            lines = [line for line, _ in rows]
            label = f"{t}: {fact['c']} ({fact['u']}, period ending {fact['e']}, filed {fact['filed']})."
            notes["extra"].append(f"{label} See `{path}`, lines {', '.join(map(str, lines))}.")
            notes.setdefault("fact_conflicts", []).append({"label": label, "evidence": evs(path, lines)})
    rs.sort(key=lambda r: -abs(r["rel"]))
    for r in rs[:3]:
        text = (f"{t} {r['concept']} for the period ending {r['end']} now reads {r['new']:,.4g} {r['unit']} in filing {r['new_acc']} "
                f"versus {r['old']:,.4g} in {r['old_acc']} ({r['rel']*100:+.1f}%): a restatement or reclassification candidate.")
        data = {"old_line": r["old_line"], "new_line": r["new_line"], "old": r["old"], "new": r["new"], "rel": round(r["rel"], 6), "concept": r["concept"], "end": r["end"]}
        claims.append(mk("restatement", t, text, evs(f"corpus/{t}/facts.jsonl", [r["old_line"], r["new_line"]]), data))
    if len(rs) > 3:
        notes.setdefault("extra", []).append(f"{t}: {len(rs)-3} further changed XBRL values not listed")
    # --- filings
    for filed, acc in new:
        ln_idx, e = idx[acc]
        form, items = e["form"], F.item_codes(e["items"])
        high = [i for i in items if i in F.HIGH_SIGNAL]
        label = ", ".join(f"{i} {F.ITEMS.get(i,'')}".strip() for i in items) if items else ""
        aln, anchor = filing_anchor(t, acc, form)
        art = "an" if form.startswith("8") else "a"
        text = f"{t} filed {art} {form} on {filed}" + (f" (Items: {label})" if label else "") + (". High-signal item: " + ", ".join(high) if high else "") + "."
        data = {"acc": acc, "form": form, "filed": filed, "items": e["items"], "sha256": e["sha256"], "anchor": anchor}
        evidence = evs(f"corpus/{t}/index.jsonl", [ln_idx]) + evs(f"corpus/{t}/filings/{acc}.txt", [aln])
        evidence[-1]["file_sha256"] = e["sha256"]
        claims.append(mk("filing_high" if high else "new_filing", t, text, evidence, data, {"briefed": [t, acc]}))
        # --- risk-language diff vs previous same-form filing
        if form in F.PERIODIC:
            prev = sorted([(r["filed"], a) for a, (_, r) in idx.items() if r["form"] == form and r["filed"] < filed], reverse=True)
            if prev:
                oacc = prev[0][1]
                d = risk_diff(p("corpus", t, "filings", f"{acc}.txt"), p("corpus", t, "filings", f"{oacc}.txt"))
                if d is None:
                    notes.setdefault("extra", []).append(f"{t}: Item 1A not parseable in {acc} or {oacc}")
                else:
                    notes["risk_compared"] += 1
                    if not (d["added"] or d["removed"] or d["modified"]):
                        notes["risk_unchanged"] += 1
                    else:
                        big = max(d["added"], key=lambda x: len(x[1]), default=None)
                        gone = max(d["removed"], key=lambda x: len(x[1]), default=None)
                        text = (f"{t} {form} filed {filed} changes Item 1A (Risk Factors) versus the {form} filed {prev[0][0]}: "
                                f"{len(d['added'])} new, {len(d['modified'])} reworded, {len(d['removed'])} dropped paragraphs (of {d['n_new']}).")
                        if big:
                            text += f' Largest new paragraph: "{big[1][:170].rstrip()}..."'
                        evidence = []
                        if big: evidence += evs(f"corpus/{t}/filings/{acc}.txt", [big[0]])
                        elif d["modified"]: evidence += evs(f"corpus/{t}/filings/{acc}.txt", [d["modified"][0][0]])
                        if gone: evidence += evs(f"corpus/{t}/filings/{oacc}.txt", [gone[0]])
                        data = {"new_acc": acc, "old_acc": oacc, "added": len(d["added"]), "removed": len(d["removed"]), "modified": len(d["modified"])}
                        th = {}
                        for ln, _ in d["added"][:400]:
                            for fam in themes_of(read_line(p("corpus", t, "filings", f"{acc}.txt"), ln)):
                                th.setdefault(fam, []).append(ln)
                        if th:
                            data["themes"] = {k: v[:3] for k, v in sorted(th.items())}
                            text += " New paragraphs touch: " + ", ".join(f"{k} ({len(v)})" for k, v in sorted(th.items(), key=lambda kv: -len(kv[1]))[:4]) + "."
                            evidence += evs(f"corpus/{t}/filings/{acc}.txt", [v[0] for _, v in sorted(th.items(), key=lambda kv: -len(kv[1]))[:3]])
                        claims.append(mk("risk_change", t, text, evidence, data))
    routine = [c for c in claims if c["kind"] == "new_filing" and c["data"]["form"].startswith("8-K")]
    if len(routine) > 3:
        keep = [c for c in claims if c not in routine]
        ds = sorted(c["data"]["filed"] for c in routine)
        from collections import Counter
        cnt = Counter(i for c in routine for i in F.item_codes(c["data"]["items"]))
        items = ", ".join(f"{k} x{v}" for k, v in sorted(cnt.items()))
        text = f"{t} filed {len(routine)} routine 8-Ks between {ds[0]} and {ds[-1]} (no high-signal items; Items: {items})."
        evidence = [e for c in routine for e in c["evidence"][:1]]
        data = {"accs": sorted(c["data"]["acc"] for c in routine), "shas": {c["data"]["acc"]: c["data"]["sha256"] for c in routine}}
        claims = keep + [mk("filing_batch", t, text, evidence, data, {"briefed_many": [t, data["accs"]]})]
    # --- earnings changes
    snaps = E.snapshots(t)
    hist = E.history_rows(t)
    if snaps:
        names = [os.path.basename(f) for f, _ in snaps]
        last = ts.get("snap")
        if last in names and names[-1] != last:
            a = snaps[names.index(last)][1]; bf, b = snaps[-1]
            af = snaps[names.index(last)][0]
            ca, cb = (a.get("consensus") or {}).get("avg"), (b.get("consensus") or {}).get("avg")
            if ca is not None and cb is not None and E.significant(ca, cb):
                pt = E.pct_text(ca, cb)
                seed = " The earlier value is Yahoo's own 7/30/90-day-ago figure used to seed the trail." if "backfill" in a.get("source", "") else ""
                text = (f"{t} consensus EPS for the next print moved from {ca:.2f} to {cb:.2f}" + (f" ({pt})" if pt else "") +
                        f" between {a['fetched']} and {b['fetched']} ({E.SRC}).{seed}")
                evidence = [ev(rel(af), find_line(af, lambda l: '"avg"' in l)[0]), ev(rel(bf), find_line(bf, lambda l: '"avg"' in l)[0])]
                claims.append(mk("estimate_revision", t, text, evidence, {"old_snap": rel(af), "new_snap": rel(bf), "old": ca, "new": cb}, {"snap": [t, names[-1]]}))
            if a.get("next_earnings") != b.get("next_earnings"):
                text = f"{t} next earnings date changed from {a.get('next_earnings')} to {b.get('next_earnings')} ({E.SRC})."
                evidence = [ev(rel(af), find_line(af, lambda l: '"next_earnings"' in l)[0]), ev(rel(bf), find_line(bf, lambda l: '"next_earnings"' in l)[0])]
                claims.append(mk("date_change", t, text, evidence, {"old_snap": rel(af), "new_snap": rel(bf), "old": a.get("next_earnings"), "new": b.get("next_earnings")}, {"snap": [t, names[-1]]}))
    hl = ts.get("hist", 0)
    previous_prints = {row["d"]: (line, row) for line, row in hist if line <= hl and row.get("rep") is not None}
    seen_dates = set()
    for ln, r in sorted(hist, key=lambda x: -x[0]):
        if ln <= hl or r.get("rep") is None or r["d"] in seen_dates:
            continue
        seen_dates.add(r["d"])
        sp = E.surprise_pct(r["est"], r["rep"])
        text = f"Yahoo Finance lists {t} reported EPS of {r['rep']:.2f} for {r['d']}"
        if r["est"] is not None:
            text += f" versus Yahoo consensus {r['est']:.2f}"
            if sp is not None:
                text += f" ({E.pct_text(r['est'], r['rep'])} surprise)"
        else:
            text += "; Yahoo consensus is unavailable"
        text += ". The provider row does not establish the issuer’s accounting basis."
        evidence = evs(f"earnings/{t}/history.jsonl", [ln])
        data = {"line": ln, "d": r["d"], "est": r["est"], "rep": r["rep"], "sur": sp}
        if prior := previous_prints.get(r["d"]):
            prior_line, prior_row = prior
            previous = (prior_row["est"], prior_row["rep"])
            if previous != (r["est"], r["rep"]):
                before_estimate = f'{prior_row["est"]:.2f}' if prior_row["est"] is not None else "unavailable"
                text += f' Revised provider row. Previously archived: EPS {prior_row["rep"]:.2f}, estimate {before_estimate}.'
                evidence.extend(evs(f"earnings/{t}/history.jsonl", [prior_line]))
                data.update(previous_line=prior_line, previous_est=prior_row["est"], previous_rep=prior_row["rep"])
        # ---- our own ledger: the consensus WE had on disk before the print (only a persistent disk can have this)
        pre = [(f, s) for f, s in snaps if E.snapshot_precedes_print(s, r["d"]) and (s.get("next_earnings") or "") >= r["d"][:8] and (s.get("consensus") or {}).get("avg") is not None and (s.get("next_earnings") or "")[:7] == r["d"][:7]]
        if pre:
            pf, ps = pre[-1]
            mine = ps["consensus"]["avg"]; sp2 = E.surprise_pct(mine, r["rep"])
            text += f" Our own snapshot of {ps['fetched']} had consensus at {mine:.2f}" + (f" ({E.pct_text(mine, r['rep'])} versus our file)." if sp2 is not None else ".")
            evidence.extend(evs(rel(pf), [
                find_line(pf, lambda l, field=field: field in l)[0]
                for field in ('"avg"', '"fetched"', '"observed_at"', '"source"')
            ]))
            data.update({"our_snap": rel(pf), "our_est": mine, "our_sur": sp2})
        claims.append(mk("new_print", t, text, evidence, data, {"hist": [t, ln]}))
    claims += build_insider_claims(t, ts, tdy)
    claims += build_eps_basis_claims(t, ts)
    return claims, notes


def build_insider_claims(t, ts, tdy):
    """Open-market purchases (code P) of >= MIN_BUY_USD, one claim per Form 4. Evidence = the transaction lines themselves."""
    out, done = [], set(ts.get("insider_briefed", []))
    for acc, (ln_idx, r) in sorted(I.load_index(t).items(), key=lambda kv: kv[1][1]["filed"]):
        if acc in done or r["buy_usd"] < I.MIN_BUY_USD:
            continue
        rel_ = f"corpus/{t}/insider/{acc}.txt"
        lines = [(n, I.parse_tx_line(l)) for n, l in ((i, read_line(p(rel_), i)) for i in range(2, r["lines"] + 1))]
        buys = [(n, x) for n, x in lines if x and I.buy_value(x) > 0]
        if not buys:
            continue
        tot = sum(I.buy_value(x) for _, x in buys); shares = sum(x["shares"] for _, x in buys)
        who = buys[0][1]["who"]
        text = (f"{t} insider open-market purchase: {who} bought {shares:,.0f} shares for about ${tot:,.0f} "
                f"(average ${tot/shares:,.2f}) on {buys[0][1]['date']}, reported on a Form 4 filed {r['filed']}.")
        ev_ = evs(f"corpus/{t}/insider/index.jsonl", [ln_idx]) + evs(rel_, [n for n, _ in buys])
        ev_[-1]["file_sha256"] = r["sha256"]
        out.append(mk("insider_buy", t, text, ev_, {"acc": acc, "filed": r["filed"], "sha256": r["sha256"], "lines": [n for n, _ in buys], "usd": round(tot, 2), "shares": shares}, {"insider": [t, acc]}))
    return out


def build_setup_claims(t, name, tdy):
    snaps = E.snapshots(t)
    if not snaps:
        return []
    sf, s = snaps[-1]
    nxt = s.get("next_earnings")
    if not nxt:
        return []
    days = (dt.date.fromisoformat(nxt) - tdy).days
    if days < 0 or days > SETUP_WINDOW_DAYS:
        return []
    hist = E.history_rows(t)
    upto = max([ln for ln, _ in hist], default=0)
    st = E.stats([r for _, r in hist])
    cons = s.get("consensus") or {}
    avg = cons.get("avg")
    rdir, r30, r90 = E.revision_dir(s.get("trend"))
    rng = E.expectation_range(avg, st)
    srel = rel(sf)
    out = []
    # consensus + date
    if avg is not None:
        text = (f"{t} reports {nxt} (in {days} day{'s' if days != 1 else ''}). Consensus EPS {avg:.2f}"
                f" from {cons.get('analysts')} analysts (low {cons.get('low')}, high {cons.get('high')}) per {E.SRC}, snapshot {s['fetched']}.")
        lines = [find_line(sf, lambda l, k=k: k in l)[0] for k in ('"avg"', '"low"', '"high"', '"analysts"', '"next_earnings"')]
        out.append(mk("setup_consensus", t, text, evs(srel, lines), {"snap": srel, "avg": avg, "next": nxt, "days": days}))
    # surprise history + range
    sel = sorted({r["d"]: ln for ln, r in hist if r.get("rep") is not None}.items(), reverse=True)
    byd = {}
    for ln, r in hist:
        byd[r["d"]] = ln  # latest line per date wins
    used = [byd[d] for d in st["dates"]]
    if st["n"]:
        if st["q1"] is not None:
            iqr = f"IQR {st['q1']:+.1f}% to {st['q3']:+.1f}%"
        else:
            iqr = "IQR not computed (n<4)"
        text = (f"{t} surprise history over the last {st['n']} prints: median {st['median']:+.1f}%, {iqr}; beat {st['beats']}, missed {st['misses']}, in line {st['meets']}.")
        if rng:
            text += f" Realistic EPS range around consensus from its own history: {rng[0]:.2f} to {rng[1]:.2f} (descriptive statistics, n={st['n']}; not a forecast)."
        else:
            text += " No EPS range is shown: " + (", ".join(sorted(E.SEVERE & set(st["flags"]))) or "insufficient history") + "."
        if "thin_sample" in st["flags"]:
            text += " Thin sample."
        out.append(mk("setup_history", t, text, evs(f"earnings/{t}/history.jsonl", used), {"hist_upto": upto, "stats": st, "range": rng, "avg": avg}))
    # revisions
    tr, rv = s.get("trend"), s.get("revisions")
    if tr and tr.get("current") is not None:
        def pc(x): return "n/a" if x is None else f"{x*100:+.1f}%"
        text = f"{t} consensus for the coming print versus 30 days ago {pc(r30)}, versus 90 days ago {pc(r90)} -> revisions {rdir} (rule: both moves beyond 1%)."
        if rv:
            text += f" Yahoo analyst revisions, last 30 days: {int(rv['up30'] or 0)} up / {int(rv['down30'] or 0)} down."
        lines = [find_line(sf, lambda l, k=k: k in l)[0] for k in ('"current"', '"30d"', '"90d"')] + ([find_line(sf, lambda l: '"up30"' in l)[0], find_line(sf, lambda l: '"down30"' in l)[0]] if rv else [])
        # our own trail: how many distinct snapshots we hold
        if len(snaps) > 1:
            avs = [(x.get("consensus") or {}).get("avg") for _, x in snaps]
            moves = sum(1 for a, b in zip(avs, avs[1:]) if a is not None and b is not None and a != b)
            text += f" Our own revision trail holds {len(snaps)} snapshots with {moves} consensus change{'s' if moves != 1 else ''}."
        out.append(mk("setup_revisions", t, text, evs(srel, lines), {"snap": srel, "rdir": rdir}))
    # verdict
    verdict, why = E.setup_verdict(st, rdir)
    text = f"Setup for {t}: {why} (descriptive evidence from stated rules; not a recommendation to buy or sell)."
    ev_all = evs(f"earnings/{t}/history.jsonl", used) + evs(srel, [find_line(sf, lambda l: '"current"' in l)[0]] if tr else [])
    out.append(mk("setup_verdict", t, text, ev_all, {"hist_upto": upto, "snap": srel, "verdict": verdict, "why": why}))
    return out


# ============================================================ EPS basis cross-check (Yahoo reported EPS vs SEC XBRL GAAP diluted EPS)
EPS_GAP_REL, EPS_GAP_ABS = 0.15, 0.05


def _d(x):
    return dt.date.fromisoformat(x)


def eps_pairs(t):
    """Match each Yahoo-reported quarterly EPS to the SEC GAAP diluted EPS for the quarter that ended 7-100 days before the print.
    Only quarterly (80-100 day) durations qualify: annual and year-to-date values are a different period, never compared."""
    facts = [(ln, r) for ln, r in jl_read(p("corpus", t, "facts.jsonl")) if r["c"] == "EarningsPerShareDiluted" and r["u"] == "USD/shares" and r.get("s")]
    by = {}
    for ln, r in E.history_rows(t):
        by[r["d"]] = (ln, r)  # latest line per print date
    out = []
    for d, (hln, h) in sorted(by.items()):
        if h.get("rep") is None:
            continue
        cands = [(ln, r) for ln, r in facts if 80 <= (_d(r["e"]) - _d(r["s"])).days <= 100 and 7 <= (_d(d) - _d(r["e"])).days <= 100]
        if not cands:
            continue
        latest = max((row["e"], row["filed"]) for _, row in cands)
        same_day = [(line, row) for line, row in cands if (row["e"], row["filed"]) == latest]
        if len({(row["s"], row["v"]) for _, row in same_day}) != 1:
            continue
        fln, f = same_day[-1]
        gaap = f["v"]
        if not gaap or abs(h["rep"] - gaap) < EPS_GAP_ABS or abs(h["rep"] - gaap) / abs(gaap) < EPS_GAP_REL:
            continue
        out.append({"key": f"{t}|{d}", "d": d, "hln": hln, "fln": fln, "rep": h["rep"], "gaap": gaap, "end": f["e"], "acc": f["a"], "gap": (h["rep"] - gaap) / abs(gaap)})
    return out


def build_eps_basis_claims(t, ts):
    done = set(ts.get("eps_briefed", []))
    out = []
    for x in eps_pairs(t):
        if x["key"] in done:
            continue
        text = (f"{t} print of {x['d']}: Yahoo reports EPS {x['rep']:g}, while SEC XBRL GAAP diluted EPS for the quarter ended {x['end']} is {x['gaap']:g} "
                f"(filing {x['acc']}), a gap of {x['gap']*100:+.0f}%. The SEC figure is GAAP diluted EPS. The Yahoo row does not identify its accounting basis. The quarter match uses fiscal dates, and the gap alone does not establish a source error.")
        out.append(mk("eps_basis", t, text, evs(f"earnings/{t}/history.jsonl", [x["hln"]]) + evs(f"corpus/{t}/facts.jsonl", [x["fln"]]),
                      {k: x[k] for k in ("d", "hln", "fln", "rep", "gaap", "end", "acc")}, {"eps": [t, x["key"]]}))
    return out


# ============================================================ belief ledger: what the dossier believed last time
def last_belief(t):
    rows = [(ln, r) for ln, r in jl_read(p("beliefs.jsonl")) if r["t"] == t]
    return rows[-1] if rows else None


def build_belief_claims(ok_setups, tdy):
    """Flag a company whose earnings setup now differs from what this disk said the last time it was written down.
    Evidence = the earlier ledger line (immutable) + the evidence of the current setup; the verifier re-derives the new verdict from the rules."""
    out = []
    for c in ok_setups:
        if c["kind"] != "setup_verdict":
            continue
        t, prev = c["ticker"], last_belief(c["ticker"])
        if not prev:
            continue
        ln, r = prev
        if r["day"] >= tdy.isoformat() or r["verdict"] == c["data"]["verdict"]:
            continue
        text = (f"{t} setup changed since this dossier last recorded it on {r['day']}: then \"{r['why']}\"; now \"{c['data']['why']}\" "
                f"(descriptive, from stated rules; not a recommendation).")
        out.append(mk("belief_change", t, text, evs("beliefs.jsonl", [ln]) + c["evidence"],
                      {"prev_ln": ln, "prev_day": r["day"], "prev_verdict": r["verdict"], "prev_why": r["why"], "now": c["data"]}))
    return out


def record_beliefs(ok_setups, day, run_ts):
    """Append what we believe now, only when it differs from the last line, so the ledger stays small and every line is a real change."""
    new = []
    for c in ok_setups:
        if c["kind"] != "setup_verdict":
            continue
        last = last_belief(c["ticker"])
        if not last or (last[1]["verdict"], last[1]["why"]) != (c["data"]["verdict"], c["data"]["why"]):
            new.append({"t": c["ticker"], "day": day, "run": run_ts, "verdict": c["data"]["verdict"], "why": c["data"]["why"], "snap": c["data"]["snap"]})
    if new:
        jl_append(p("beliefs.jsonl"), new)


# ============================================================ verifier (re-derives; never just "file exists")
class Verifier:
    def __init__(self):
        self.cache = {}

    def line(self, path, n):
        k = (path, n)
        if k not in self.cache:
            self.cache[k] = read_line(p(path), n)
        return self.cache[k]

    def check_evidence(self, e):
        txt = self.line(e["path"], e["line"])
        if txt is None:
            return f"evidence missing: {e['path']}:L{e['line']}"
        if sha(txt) != e["line_sha256"]:
            return f"evidence changed: {e['path']}:L{e['line']} no longer matches its recorded hash"
        if e.get("file_sha256"):
            try:
                if sha(open(p(e["path"]), "rb").read().decode("utf-8", "replace")) != e["file_sha256"]:
                    return f"immutable filing modified: {e['path']}"
            except FileNotFoundError:
                return f"file missing: {e['path']}"
        return None

    def rederive(self, c):
        d, k, t = c["data"], c["kind"], c["ticker"]
        if k in ("new_filing", "filing_high"):
            idx = F.load_index(t).get(d["acc"])
            if not idx:
                return "filing not in index"
            r = idx[1]
            if (r["form"], r["filed"], r["items"], r["sha256"]) != (d["form"], d["filed"], d["items"], d["sha256"]):
                return "index metadata differs from claim"
            ln = c["evidence"][-1]["line"]
            if d["anchor"] and d["anchor"] != (self.line(c["evidence"][-1]["path"], ln) or "")[:100]:
                return "filing anchor line differs"
        elif k == "insider_buy":
            rel_ = f"corpus/{t}/insider/{d['acc']}.txt"
            xs = [I.parse_tx_line(self.line(rel_, n)) for n in d["lines"]]
            if not xs or any(x is None or I.buy_value(x) <= 0 for x in xs):
                return "evidence lines are not open-market purchases"
            if abs(sum(I.buy_value(x) for x in xs) - d["usd"]) > 0.01 or abs(sum(x["shares"] for x in xs) - d["shares"]) > 1e-6 or d["usd"] < I.MIN_BUY_USD:
                return "purchase value does not re-derive from the transaction lines"
            ix = I.load_index(t).get(d["acc"])
            if not ix or ix[1]["sha256"] != d["sha256"] or ix[1]["filed"] != d["filed"]:
                return "insider index differs from claim"
        elif k == "eps_basis":
            hist, fact = dict(E.history_rows(t)), dict(jl_read(p("corpus", t, "facts.jsonl")))
            h, f = hist.get(d["hln"]), fact.get(d["fln"])
            if not h or not f or h["d"] != d["d"] or h.get("rep") != d["rep"] or f["c"] != "EarningsPerShareDiluted" or f["v"] != d["gaap"] or f["e"] != d["end"] or f["a"] != d["acc"]:
                return "EPS pair does not match the evidence lines"
            if not (80 <= (_d(f["e"]) - _d(f["s"])).days <= 100) or not (7 <= (_d(h["d"]) - _d(f["e"])).days <= 100):
                return "periods are not comparable quarters"
            if abs(d["rep"] - d["gaap"]) < EPS_GAP_ABS or abs(d["rep"] - d["gaap"]) / abs(d["gaap"]) < EPS_GAP_REL:
                return "gap is below the reporting threshold"
        elif k == "belief_change":
            ln, n = d["prev_ln"], d["now"]
            row = next((r for l, r in jl_read(p("beliefs.jsonl")) if l == ln), None)
            if not row or row["t"] != t or (row["day"], row["verdict"], row["why"]) != (d["prev_day"], d["prev_verdict"], d["prev_why"]):
                return "earlier belief line does not match the ledger"
            rows = [r for l, r in E.history_rows(t) if l <= n["hist_upto"]]
            v, w = E.setup_verdict(E.stats(rows), E.revision_dir(jload(p(n["snap"])).get("trend"))[0])
            if (v, w) != (n["verdict"], n["why"]):
                return "current verdict does not re-derive from stated rules"
            if v == d["prev_verdict"]:
                return "verdict did not actually change"
        elif k == "filing_batch":
            idx = F.load_index(t)
            for acc in d["accs"]:
                if acc not in idx or idx[acc][1]["sha256"] != d["shas"][acc]:
                    return f"batched filing {acc} does not re-derive"
        elif k == "risk_change":
            r = risk_diff(p("corpus", t, "filings", f"{d['new_acc']}.txt"), p("corpus", t, "filings", f"{d['old_acc']}.txt"))
            if not r or (len(r["added"]), len(r["removed"]), len(r["modified"])) != (d["added"], d["removed"], d["modified"]):
                return "risk-language diff does not re-derive"
            for fam, lns in (d.get("themes") or {}).items():
                for ln in lns:
                    if fam not in themes_of(self.line(f"corpus/{t}/filings/{d['new_acc']}.txt", ln)) or ln not in [a[0] for a in r["added"]]:
                        return f"theme '{fam}' does not re-derive from line {ln}"
        elif k == "restatement":
            a = json.loads(self.line(f"corpus/{t}/facts.jsonl", d["old_line"])); b = json.loads(self.line(f"corpus/{t}/facts.jsonl", d["new_line"]))
            rel_ = (b["v"] - a["v"]) / max(abs(a["v"]), 1e-9)
            if (a["v"], b["v"]) != (d["old"], d["new"]) or abs(rel_ - d["rel"]) > 1e-5 or a["c"] != b["c"] or a["e"] != b["e"]:
                return "restatement does not re-derive from the two fact lines"
        elif k == "estimate_revision":
            a = jload(p(d["old_snap"]))["consensus"]["avg"]; b = jload(p(d["new_snap"]))["consensus"]["avg"]
            if (a, b) != (d["old"], d["new"]):
                return "consensus values do not re-derive"
        elif k == "date_change":
            if (jload(p(d["old_snap"])).get("next_earnings"), jload(p(d["new_snap"])).get("next_earnings")) != (d["old"], d["new"]):
                return "date change does not re-derive"
        elif k == "new_print":
            r = json.loads(self.line(f"earnings/{t}/history.jsonl", d["line"]))
            if (r["d"], r["est"], r["rep"]) != (d["d"], d["est"], d["rep"]) or E.surprise_pct(r["est"], r["rep"]) != d["sur"]:
                return "reported/estimate/surprise do not re-derive"
            if previous_line := d.get("previous_line"):
                previous = json.loads(self.line(f"earnings/{t}/history.jsonl", previous_line))
                if (previous_line >= d["line"] or previous["d"] != r["d"]
                        or (previous["est"], previous["rep"]) != (d["previous_est"], d["previous_rep"])
                        or (previous["est"], previous["rep"]) == (r["est"], r["rep"])):
                    return "previous provider row does not re-derive"
            if d.get("our_snap"):
                snap = jload(p(d["our_snap"]), {})
                if not E.snapshot_precedes_print(snap, d["d"]):
                    return "estimate snapshot was not observed before the print"
                if ((snap.get("consensus") or {}).get("avg") != d["our_est"]
                        or E.surprise_pct(d["our_est"], d["rep"]) != d["our_sur"]):
                    return "own snapshot surprise does not re-derive"
        elif k in ("setup_consensus", "setup_history", "setup_revisions", "setup_verdict"):
            rows = [r for ln, r in E.history_rows(t) if ln <= d.get("hist_upto", 10**9)] if "hist_upto" in d else None
            snap = jload(p(d["snap"])) if d.get("snap") else None
            if k == "setup_consensus":
                if (snap["consensus"]["avg"], snap["next_earnings"]) != (d["avg"], d["next"]):
                    return "consensus/date do not re-derive"
            elif k == "setup_history":
                st = E.stats(rows)
                if json.loads(json.dumps(st)) != d["stats"] or E.expectation_range(d["avg"], st) != d["range"]:
                    return "surprise stats / range do not re-derive"
            elif k == "setup_revisions":
                if E.revision_dir(snap.get("trend"))[0] != d["rdir"]:
                    return "revision direction does not re-derive"
            else:
                v, w = E.setup_verdict(E.stats(rows), E.revision_dir(snap.get("trend"))[0])
                if (v, w) != (d["verdict"], d["why"]):
                    return "verdict does not re-derive from stated rules"
        return None

    def verify(self, claims):
        ok, dropped = [], []
        for c in claims:
            err = None
            for e in c["evidence"]:
                err = self.check_evidence(e)
                if err:
                    break
            if not err:
                try:
                    err = self.rederive(c)
                except Exception as ex:
                    err = f"re-derivation error: {type(ex).__name__}"
            if err:
                dropped.append({"id": c["id"], "ticker": c["ticker"], "kind": c["kind"], "reason": err})  # dropped, never softened
            else:
                ok.append(c)
        return ok, dropped


# ============================================================ brief
LIMITS = [
    "Filings covered: 8-K, 10-K, 10-Q (and amendments) from SEC EDGAR; Item 2.02 HTML exhibits are archived separately for research packets. Proxy statements are not imported. Form 4 insider filings are read only to surface open-market purchases of $100k or more (sales are not surfaced: plans and tax withholding make them mostly noise). Diffs cannot see what a filing omits or text inside images/exhibits.",
    "Restatement flags compare XBRL values for the same period across filings: they include legitimate reclassifications and are candidates, not conclusions.",
    f"Consensus, dates and reported EPS come from {E.SRC}; it can be wrong, stale or blocked. Revision history before our first snapshot is Yahoo's own trend table.",
    "Surprise ranges are descriptive statistics over at most 8 quarters (thin). Percent surprises are unreliable when estimates are near zero or change sign (e.g. fair-value accounting) and no range is shown then.",
    "Nothing here is investment advice; setups state rules and evidence, never a recommendation.",
]


def render_brief(day, run_ts, n_tickers, names, changes, setups, dropped, notes, limits=True):
    L = [f"# Night Desk brief — {day}", "", f"*Run {run_ts} UTC · {n_tickers} tickers watched · {len(changes)} verified change{'s' if len(changes) != 1 else ''} · {len(dropped)} claim{'s' if len(dropped) != 1 else ''} dropped by the verifier*", ""]
    if changes:
        from collections import Counter
        lab = {"restatement": "restatement candidates", "filing_high": "high-signal 8-Ks", "risk_change": "risk-language rewrites", "new_print": "earnings prints",
               "estimate_revision": "consensus revisions", "date_change": "earnings-date moves", "new_filing": "new filings", "filing_batch": "batched routine 8-Ks", "insider_buy": "insider open-market purchases", "belief_change": "setups that changed versus the dossier", "eps_basis": "EPS basis gaps (Yahoo vs SEC)"}
        cnt = Counter(c["kind"] for c in changes)
        L += ["**At a glance:** " + " · ".join(f"{cnt[k]} {lab[k]}" for k in PRIORITY if cnt.get(k)) + ".", ""]
    L += ["## What changed", ""]
    if not changes and (notes.get("failed") or notes.get("skipped_sources") or notes.get("ambiguous_eps") or dropped):
        L += ["**No verified changes.** See the refresh coverage and verification results below.", ""]
    elif not changes:
        L += ["**No changes.** No new filings, estimate revisions, date moves or reported prints since the last verified run. Silence is a result.", ""]
    else:
        by = {}
        for c in sorted(changes, key=lambda c: (PRIORITY[c["kind"]], c["ticker"], c["data"].get("filed", ""))):
            by.setdefault(c["ticker"], []).append(c)
        for t in sorted(by, key=lambda t: (min(PRIORITY[c["kind"]] for c in by[t]), t)):
            L += [f"### {t} — {names.get(t, '')}", ""] + [f"- {c['text']} {fmt_refs(c['evidence'])}" for c in by[t]] + [""]
    if setups:
        L += [f"## Earnings setups (reporting within {SETUP_WINDOW_DAYS} days)", ""]
        by = {}
        for c in setups:
            by.setdefault(c["ticker"], []).append(c)
        order = {"setup_consensus": 0, "setup_history": 1, "setup_revisions": 2, "setup_verdict": 3}
        for t in sorted(by, key=lambda t: (by[t][0]["data"].get("days", 99) if by[t][0]["kind"] == "setup_consensus" else 99, t)):
            L += [f"### {t} — {names.get(t, '')}", ""]
            for c in sorted(by[t], key=lambda c: order[c["kind"]]):
                pre = "- **Setup:** " if c["kind"] == "setup_verdict" else "- "
                L.append(pre + c["text"].replace("Setup for " + t + ": ", "") + " " + fmt_refs(c["evidence"]))
            L.append("")
    L += ["## Verification", "", f"Every bullet above carries pointers into files on the Archil disk. The verifier re-opened each pointed line, checked its recorded hash (filings also by whole-file hash) and re-derived the numbers; claims that failed were dropped, not softened.", ""]
    L += [f"- Verified {len(changes) + len(setups)} claims; dropped {len(dropped)}."] + [f"- DROPPED {d['ticker']} {d['kind']}: {d['reason']}" for d in dropped]
    if notes.get("risk_compared"):
        L += [f"- Item 1A language compared for {notes['risk_compared']} periodic filing(s); {notes['risk_unchanged']} unchanged."]
    for ticker, dates in sorted(notes.get("ambiguous_eps", {}).items()):
        L.append(f"- {ticker}: the provider supplied conflicting EPS rows for {', '.join(dates)}. "
                 "Any displayed EPS for those dates comes from the prior archive.")
    L += [f"- {x}" for x in notes.get("extra", [])]
    if notes.get("failed"):
        L += [f"- COVERAGE GAP: {len(notes['failed'])} of {n_tickers} tickers could not be fully refreshed tonight ({', '.join(sorted(notes['failed']))}); their sections show the last good data. Silence about them is not a result."]
    elif not notes.get("skipped_sources"):
        L += [f"- Coverage: all {n_tickers} tickers refreshed."]
    if skipped := notes.get("skipped_sources"):
        L += [f"- Sources skipped for this run: {', '.join(skipped)}."]
    L += [""]
    if limits:
        L += ["## Sources and honest limits", ""] + [f"- {x}" for x in LIMITS] + [""]
        L += ["Setup rules: (1) conservative if n>=6, beat rate >=75%, median surprise >=+3% and consensus not cut; (2) high if the last two prints missed or beat rate <=40%, and consensus not raised; (3) otherwise mixed. Range = consensus moved by the company's own surprise IQR."]
    return "\n".join(L) + "\n"


# ============================================================ night shift (diff -> analyze -> write -> verify -> commit)
def first_run_baseline(state, tdy):
    """Per-ticker: on its very first run, only the last 7 days count as news; older material is marked seen silently."""
    cut = (tdy - dt.timedelta(days=FIRST_RUN_WINDOW_DAYS)).isoformat()
    for t in watchlist():
        ts = state["tickers"].setdefault(t, {})
        if ts.get("baselined"):
            if "eps_briefed" not in ts:  # existing basis gaps are history, not news
                ts["eps_briefed"] = sorted(x["key"] for x in eps_pairs(t))
            if "insider_briefed" not in ts:  # disk predates the insider module: old Form 4s are history, not news
                ts["insider_briefed"] = sorted(a for a, (_, r) in I.load_index(t).items() if r["filed"] < cut)
            continue
        idx = F.load_index(t)
        ts["briefed"] = sorted(a for a, (_, r) in idx.items() if r["filed"] < cut)
        snaps = E.snapshots(t)
        ts["snap"] = os.path.basename(snaps[0][0]) if snaps else None  # first snapshot is the baseline, not a change
        ts["hist"] = max([ln for ln, r in E.history_rows(t) if r["d"] < cut], default=0)
        ts["insider_briefed"] = sorted(a for a, (_, r) in I.load_index(t).items() if r["filed"] < cut)
        ts["eps_briefed"] = sorted(x["key"] for x in eps_pairs(t))
        ts["baselined"] = True


def apply_marks(state, claims):
    for c in claims:
        m = c["marks"]
        ts = state["tickers"].setdefault(c["ticker"], {})
        if "briefed" in m:
            ts.setdefault("briefed", []).append(m["briefed"][1])
        if "briefed_many" in m:
            ts.setdefault("briefed", []).extend(m["briefed_many"][1])
        if "eps" in m:
            ts.setdefault("eps_briefed", []).append(m["eps"][1])
        if "insider" in m:
            ts.setdefault("insider_briefed", []).append(m["insider"][1])
        if "snap" in m:
            ts["snap"] = m["snap"][1]
        if "hist" in m:
            ts["hist"] = max(ts.get("hist", 0), m["hist"][1])


def series_for(tickers):
    """Real data only: our consensus snapshots (revision trail) and the last 8 surprises, for the page's charts."""
    out = {}
    for t in tickers:
        snaps = [(x["fetched"], (x.get("consensus") or {}).get("avg"), x.get("source", "")) for _, x in E.snapshots(t)]
        by = {}
        for ln, r in E.history_rows(t):
            by[r["d"]] = r
        sur = [[d, E.surprise_pct(by[d]["est"], by[d]["rep"]), by[d]["est"], by[d]["rep"]] for d in sorted(by, reverse=True)[:8] if by[d].get("rep") is not None]
        last = E.snapshots(t)[-1][1] if snaps else {}
        out[t] = {"snaps": snaps, "surprises": sur[::-1], "consensus": last.get("consensus"), "next": last.get("next_earnings")}
    return out


def recover_publication():
    """Undo writes from an interrupted publication before computing a replacement."""
    journal = Path(p(".night-publish.json"))
    record = jload(journal)
    if record is None:
        return
    for relpath, size in record["append_files"].items():
        path = Path(p(relpath))
        if size is None:
            path.unlink(missing_ok=True)
        else:
            with path.open("r+b") as file:
                file.truncate(size)
    state = Path(p("state.json"))
    previous = record["state"]
    if previous is None:
        state.unlink(missing_ok=True)
    else:
        temp = state.with_suffix(".restore")
        temp.write_bytes(base64.b64decode(previous))
        temp.replace(state)
    journal.unlink()


def load_run_coverage(coverage_id):
    if coverage_id is None:
        return jload(p("coverage.json"), {"failed": {}})
    if not re.fullmatch(r"[0-9a-f]{64}", coverage_id):
        raise ValueError("Invalid coverage snapshot ID")
    path = Path(p("coverage", coverage_id + ".json"))
    if not path.is_file():
        raise ValueError("Coverage snapshot is missing")
    raw = path.read_bytes()
    if sha(raw) != coverage_id:
        raise ValueError("Coverage snapshot hash mismatch")
    snapshot = json.loads(raw)
    if (not isinstance(snapshot, dict) or not isinstance(snapshot.get("failed"), dict)
            or not isinstance(snapshot.get("skipped_sources"), list)):
        raise ValueError("Coverage snapshot has an invalid structure")
    return snapshot


def night(day=None, no_write=False, coverage_id=None, attempt_id=None):
    if attempt_id is not None and not re.fullmatch(r"[0-9a-f]{32}", attempt_id):
        raise ValueError("Invalid night shift attempt ID")
    if no_write:
        return calculate_night(day, no_write=True, coverage_id=coverage_id)
    lock = Path(p(".night-publish"))
    try:
        lock.mkdir()
    except FileExistsError:
        return {"ok": False, "error": "A night shift is already publishing. Retry after it finishes."}
    try:
        recover_publication()
        try:
            return calculate_night(day, coverage_id=coverage_id, attempt_id=attempt_id)
        except Exception:
            recover_publication()
            raise
    finally:
        lock.rmdir()


def calculate_night(day=None, no_write=False, coverage_id=None, attempt_id=None):
    cov = load_run_coverage(coverage_id)
    tdy = today()
    day = day or tdy.isoformat()
    wl = watchlist()
    names = {t: v["name"] for t, v in wl.items()}
    state = load_state()
    first_run_baseline(state, tdy)
    run_ts = now()
    changes, notes = [], {"risk_compared": 0, "risk_unchanged": 0}
    for t in sorted(wl):
        c, n = build_change_claims(t, names[t], state, tdy)
        changes += c
        notes["risk_compared"] += n["risk_compared"]; notes["risk_unchanged"] += n["risk_unchanged"]
        notes.setdefault("extra", []).extend(n.get("extra", []))
        notes.setdefault("fact_conflicts", []).extend(n.get("fact_conflicts", []))
    setups = []
    for t in sorted(wl):
        setups += build_setup_claims(t, names[t], tdy)
    V = Verifier()
    ok_changes, d1 = V.verify(changes)
    ok_setups, d2 = V.verify(setups)
    dropped = d1 + d2
    ok_b, d3 = V.verify(build_belief_claims(ok_setups, tdy))
    ok_changes += ok_b; dropped += d3
    notes["failed"] = cov.get("failed", {})
    notes["skipped_sources"] = cov.get("skipped_sources", [])
    notes["by_source"] = cov.get("by_source")
    notes["ambiguous_eps"] = cov.get("ambiguous_eps", {})
    brief = render_brief(day, run_ts, len(wl), names, ok_changes, ok_setups, dropped, notes)
    res = {"ok": True, "date": day, "run_ts": run_ts, "tickers": len(wl), "names": names, "changes": len(ok_changes), "setups": len(ok_setups),
           "dropped": dropped, "wrote": False, "brief": brief, "claims": ok_changes + ok_setups, "notes": notes,
           "series": series_for(sorted({c["ticker"] for c in ok_setups}))}
    public_changes = public_filing_changes(ok_changes)
    if public_changes:
        res["public_filing_changes"] = public_changes
    if no_write:
        return res
    result_path = f"attempts/completed/{attempt_id}.json" if attempt_id else None
    if result_path and os.path.exists(p(result_path)):
        raise ValueError("Night shift attempt already has an archived result")
    if ok_changes:
        # Publish research files only when there are changes to report.
        name = f"{day}.md"
        k = 2
        while os.path.exists(p("briefs", name)):
            name = f"{day}-{k}.md"; k += 1
        by = {}
        for c in ok_changes:
            by.setdefault(c["ticker"], []).append(c)
        backup_paths = [f"briefs/{name}", "briefs/claims.jsonl", "beliefs.jsonl", "runs.jsonl"]
        backup_paths.extend(f"notebook/{t}.md" for t in by)
        if result_path:
            backup_paths.append(result_path)
        append_files = {
            relpath: os.path.getsize(p(relpath)) if os.path.exists(p(relpath)) else None
            for relpath in backup_paths
        }
        state_path = Path(p("state.json"))
        previous = base64.b64encode(state_path.read_bytes()).decode("ascii") if state_path.exists() else None
        jsave(p(".night-publish.json"), {"state": previous, "append_files": append_files})
        os.makedirs(p("briefs"), exist_ok=True)
        with open(p("briefs", name), "w", encoding="utf-8") as f:
            f.write(brief)
        jl_append(p("briefs", "claims.jsonl"), [{**c, "brief": f"briefs/{name}", "run": run_ts} for c in ok_changes + ok_setups])
        for t, cs in by.items():
            nb = p("notebook", f"{t}.md")
            os.makedirs(os.path.dirname(nb), exist_ok=True)
            if not os.path.exists(nb):
                with open(nb, "w") as f:
                    f.write(f"# {t} — {names[t]}\n\n*Living dossier on an Archil disk. Append-only; every line cites evidence.*\n")
            with open(nb, "a") as f:
                f.write(f"\n## {day} · run {run_ts}\n\n" + "\n".join(f"- {c['text']} {fmt_refs(c['evidence'])}" for c in sorted(cs, key=lambda c: PRIORITY[c['kind']])) + "\n")
        record_beliefs(ok_setups, day, run_ts)
        apply_marks(state, ok_changes)
        state["last_run"] = run_ts
        jsave(p("state.json"), state)
        res.update({"wrote": True, "brief_path": f"briefs/{name}"})
    else:
        # baseline bookkeeping only (e.g. first run of a ticker with nothing newsworthy)
        old = jload(p("state.json"))
        if old is None or any(not (old.get("tickers", {}).get(t) or {}).get("baselined") for t in wl):
            jsave(p("state.json"), state)
    result_digest = {}
    if result_path:
        jsave(p(result_path), res)
        result_digest["result_sha256"] = sha(Path(p(result_path)).read_bytes())
    jl_append(p("runs.jsonl"), [{
        **result_digest,
        "ts": run_ts, "attempt_id": attempt_id, "brief": res.get("brief_path"), "changes": len(ok_changes),
        "setups": len(ok_setups), "dropped": len(dropped), "wrote": res["wrote"],
        "coverage_sha256": coverage_id, "by_source": notes["by_source"], "failed": sorted(notes["failed"]), "skipped_sources": notes["skipped_sources"], "tickers": len(wl),
        **({"ambiguous_eps": notes["ambiguous_eps"]} if notes["ambiguous_eps"] else {}),
        **({"fact_conflicts": notes["fact_conflicts"]} if notes.get("fact_conflicts") else {}),
    }])
    if res["wrote"]:
        Path(p(".night-publish.json")).unlink()
        ensure_sqlite()
    return res


def _fingerprint():
    """Cheap digest of everything the database is derived from, so it is rebuilt only when the sources changed."""
    h = hashlib.sha256()
    for t in sorted(watchlist()):
        for rel_ in (f"corpus/{t}/index.jsonl", f"corpus/{t}/facts.jsonl", f"corpus/{t}/insider/index.jsonl", f"earnings/{t}/history.jsonl"):
            h.update(f"{rel_}:{len(jl_read(p(rel_)))};".encode())
        h.update(f"snaps:{len(E.snapshots(t))};".encode())
    h.update(f"claims:{len(jl_read(p('briefs', 'claims.jsonl')))};runs:{len(jl_read(p('runs.jsonl')))}".encode())
    return h.hexdigest()


def ensure_sqlite(force=False):
    fp = _fingerprint()
    if not force and os.path.exists(p("index.sqlite")) and (jload(p("index.fingerprint.json"), {}) or {}).get("fp") == fp:
        return False
    build_sqlite()
    jsave(p("index.fingerprint.json"), {"fp": fp})
    return True


def build_sqlite():
    """A real query layer over the disk: plain SQLite, rebuilt from the append-only files (the files stay the source of truth)."""
    with tempfile.TemporaryDirectory(prefix=".nd-index-", dir=p()) as workdir:
        tmp = os.path.join(workdir, "index.sqlite")
        with closing(sqlite3.connect(tmp)) as db:
            db.executescript("""
    CREATE TABLE filings(ticker, acc, form, filed, items, sha256, lines);
    CREATE TABLE snapshots(ticker, file, fetched, next_earnings, consensus_avg, consensus_low, consensus_high, analysts);
    CREATE TABLE history(ticker, d, est, rep, surprise_pct);
    CREATE TABLE facts(ticker, concept, unit, start, end, val, acc, filed, line);
    CREATE TABLE insider(ticker, acc, filed, buy_usd, lines, sha256);
    CREATE TABLE claims(id, brief, ticker, kind, text, evidence, run);
    CREATE TABLE runs(ts, changes, setups, dropped, wrote, tickers, failed);
    CREATE INDEX i_filings ON filings(ticker, filed); CREATE INDEX i_hist ON history(ticker, d); CREATE INDEX i_claims ON claims(ticker, kind);
    CREATE VIEW v_latest_consensus AS SELECT s.* FROM snapshots s JOIN (SELECT ticker, MAX(fetched) m FROM snapshots GROUP BY ticker) x ON x.ticker=s.ticker AND x.m=s.fetched;
    CREATE VIEW v_insider_buys AS SELECT * FROM insider WHERE buy_usd > 0 ORDER BY filed DESC;""")
            for t in watchlist():
                for acc, (_, r) in F.load_index(t).items():
                    db.execute("INSERT INTO filings VALUES(?,?,?,?,?,?,?)", (t, acc, r["form"], r["filed"], r["items"], r["sha256"], r["lines"]))
                for f, s in E.snapshots(t):
                    c = s.get("consensus") or {}
                    db.execute("INSERT INTO snapshots VALUES(?,?,?,?,?,?,?,?)", (t, rel(f), s["fetched"], s.get("next_earnings"), c.get("avg"), c.get("low"), c.get("high"), c.get("analysts")))
                for _, r in E.history_rows(t):
                    db.execute("INSERT INTO history VALUES(?,?,?,?,?)", (t, r["d"], r["est"], r["rep"], E.surprise_pct(r["est"], r["rep"])))
                for ln, r in jl_read(p("corpus", t, "facts.jsonl")):
                    db.execute("INSERT INTO facts VALUES(?,?,?,?,?,?,?,?,?)", (t, r["c"], r["u"], r["s"], r["e"], r["v"], r["a"], r["filed"], ln))
                for acc, (_, r) in I.load_index(t).items():
                    db.execute("INSERT INTO insider VALUES(?,?,?,?,?,?)", (t, acc, r["filed"], r["buy_usd"], r["lines"], r["sha256"]))
            for _, c in jl_read(p("briefs", "claims.jsonl")):
                db.execute("INSERT INTO claims VALUES(?,?,?,?,?,?,?)", (c["id"], c["brief"], c["ticker"], c["kind"], c["text"], json.dumps(c["evidence"]), c.get("run")))
            for _, r in jl_read(p("runs.jsonl")):
                db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)", (r["ts"], r.get("changes"), r.get("setups"), r.get("dropped"), int(bool(r.get("wrote"))), r.get("tickers"), json.dumps(r.get("failed", []))))
            db.commit()
        os.replace(tmp, p("index.sqlite"))


def run_query(sql, limit=500):
    """Read-only SQL over the disk's database. Hard guarantees: opened read-only, query_only pragma, single statement, row cap."""
    ensure_sqlite()
    if ";" in sql.strip().rstrip(";"):
        return {"ok": False, "error": "one statement only"}
    uri = Path(p("index.sqlite")).resolve().as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("PRAGMA query_only=1")
            cur = db.execute(sql.strip().rstrip(";"))
            cols = [c[0] for c in cur.description or []]
            rows = cur.fetchmany(limit + 1)
    except sqlite3.Error as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    return {"ok": True, "columns": cols, "rows": [list(r) for r in rows[:limit]], "truncated": len(rows) > limit}


def latest_transcript_index(ticker, cutoff):
    latest = None
    for path in Path(p("corpus", ticker, "transcript-index")).glob("*.json"):
        try:
            raw = path.read_bytes()
            if sha(raw) != path.stem:
                continue
            item = json.loads(raw)
            if item["ticker"] != ticker or item["status"] != "completed" or not isinstance(item["documents"], list):
                continue
            observed = acceptance_timestamp(item["observed_at"])
        except (OSError, KeyError, TypeError, ValueError):
            continue
        if observed is None or (cutoff is not None and observed > cutoff):
            continue
        rank = (observed, path.name)
        if latest is None or rank > latest[0]:
            latest = (rank, {**item, "archive_path": path.relative_to(p()).as_posix()})
    return latest[1] if latest else None


def packet(t, eps_as_of=None, transcripts_as_of=None, filings_as_of=None, *, as_of=None):
    """Research packet: everything the disk knows about one company, with evidence pointers, for an analyst (human or agent)."""
    t = t.upper()
    wl = watchlist()
    if t not in wl:
        return {"ok": False, "error": f"{t} is not on the watchlist"}
    packet_cutoff = acceptance_timestamp(as_of)
    if as_of is not None:
        if packet_cutoff is None:
            return {"ok": False, "error": "Packet cutoff requires an ISO 8601 timestamp with UTC offset"}
        if any(value is not None for value in (eps_as_of, transcripts_as_of, filings_as_of)):
            return {"ok": False, "error": "Choose a packet cutoff or section cutoffs"}
        eps_as_of = transcripts_as_of = filings_as_of = as_of
    cutoff = None
    if eps_as_of is not None:
        try:
            cutoff = dt.datetime.fromisoformat(eps_as_of.replace("Z", "+00:00"))
            if cutoff.utcoffset() is None:
                raise ValueError
        except ValueError:
            return {"ok": False, "error": "EPS cutoff requires an ISO 8601 timestamp with UTC offset"}
    transcript_cutoff = None
    if transcripts_as_of is not None:
        try:
            transcript_cutoff = dt.datetime.fromisoformat(transcripts_as_of.replace("Z", "+00:00"))
            if transcript_cutoff.utcoffset() is None:
                raise ValueError
        except ValueError:
            return {"ok": False, "error": "Transcript cutoff requires an ISO 8601 timestamp with UTC offset"}
    filing_cutoff = acceptance_timestamp(filings_as_of)
    if filings_as_of is not None and filing_cutoff is None:
        return {"ok": False, "error": "Filing cutoff requires an ISO 8601 timestamp with UTC offset"}
    nb = p("notebook", f"{t}.md")
    snapshots = [(path, row) for path, row in E.snapshots(t) if isinstance(row, dict)]
    if cutoff is not None:
        snapshots = E.observed_by(
            ((path, row) for path, row in snapshots if "backfill" not in (row.get("source") or "").lower()),
            cutoff,
        )
    consensus_evidence = [
        {"fetched": row["fetched"], "observed_at": row.get("observed_at", row["fetched"]),
         "estimate": (row.get("consensus") or {}).get("avg"), "next_earnings": row.get("next_earnings"),
         "source": row.get("source", ""), "path": Path(path).relative_to(p()).as_posix()}
        for path, row in snapshots
    ]
    snaps = [(row["fetched"], row["estimate"], row["next_earnings"], row["source"])
             for row in consensus_evidence]
    by = {}
    history = E.history_rows(t)
    for line, row in E.observed_by(history, cutoff):
        by.setdefault(row["d"], []).append((line, row))
    hist, versions = [], []
    for date, observations in sorted(by.items()):
        line, row = observations[-1]
        if row.get("rep") is None:
            continue
        hist.append({"d": date, "est": row["est"], "rep": row["rep"],
                     "surprise_pct": E.surprise_pct(row["est"], row["rep"]),
                     "ref": f"earnings/{t}/history.jsonl:L{line}"})
        reported = [(line, row) for line, row in observations if row.get("rep") is not None]
        if len({(row["est"], row["rep"]) for _, row in reported}) > 1:
            versions.append({"d": date, "observations": [
                {"est": row["est"], "rep": row["rep"], "fetched": row.get("fetched"),
                 "ref": f"earnings/{t}/history.jsonl:L{line}"}
                for line, row in reported
            ]})
    idx, exhibits, filing_evidence = [], [], []
    def filed_order(item):
        accession, (_, filing) = item
        return filing["filed"], filing["form"], filing["items"], accession

    filings = sorted(F.load_index(t).items(), key=filed_order, reverse=True)
    for accession, (line, filing) in filings:
        manifest_ref = f"corpus/{t}/exhibits/{accession}.json"
        manifest = jload(p(manifest_ref))
        accepted = F.archived_filing_acceptance(filing, manifest)
        if filing_cutoff is not None and (accepted is None or accepted > filing_cutoff):
            continue
        filing_path = f"corpus/{t}/filings/{accession}.txt"
        idx.append((filing["filed"], filing["form"], filing["items"], filing_path))
        index_ref = f"corpus/{t}/index.jsonl:L{line}"
        acceptance_ref = None
        if accepted:
            acceptance_ref = index_ref if acceptance_timestamp(filing.get("accepted_at")) else manifest_ref
        filing_evidence.append({"path": filing_path, "acceptance_at": accepted.isoformat() if accepted else None,
                                "index_ref": index_ref, "acceptance_ref": acceptance_ref})
        if manifest:
            exhibits.append(manifest)
        if len(idx) == 12:
            break
    receipts = []
    for path in Path(p("corpus", t, "transcript-receipts")).glob("*.json"):
        raw = path.read_bytes()
        if sha(raw) != path.stem:
            continue
        try:
            item = json.loads(raw)
            if item["schema"] != 1 or item["ticker"] != t:
                continue
            available = dt.datetime.fromisoformat(item["receipt"]["available_at"].replace("Z", "+00:00"))
            if available.utcoffset() is None or (transcript_cutoff and available > transcript_cutoff):
                continue
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        receipts.append((available, path.name, {**item, "path": path.relative_to(p()).as_posix()}))
    receipts.sort(reverse=True)
    insiders = sorted(I.load_index(t).items(), key=lambda item: (item[1][1]["filed"], item[1][1]["buy_usd"], item[0]),
                      reverse=True)
    ins, insider_evidence = [], []
    for accession, (line, row) in insiders:
        accepted = acceptance_timestamp(row.get("accepted_at"))
        if packet_cutoff and (accepted is None or accepted > packet_cutoff):
            continue
        path = f"corpus/{t}/insider/{accession}.txt"
        ins.append((row["filed"], row["buy_usd"], path))
        insider_evidence.append({"path": path, "acceptance_at": accepted.isoformat() if accepted else None,
                                 "index_ref": f"corpus/{t}/insider/index.jsonl:L{line}"})
        if len(ins) == 10:
            break
    dossier = None
    claims = []
    if packet_cutoff is None:
        dossier = Path(nb).read_text(encoding="utf-8") if os.path.exists(nb) else None
        claims = [c for _, c in jl_read(p("briefs", "claims.jsonl")) if c["ticker"] == t][-15:]
    return {"ok": True, "ticker": t, "name": wl[t]["name"], "dossier": dossier,
            "as_of": packet_cutoff.isoformat() if packet_cutoff else None,
            "eps_as_of": cutoff.isoformat() if cutoff else None,
            "transcripts_as_of": transcript_cutoff.isoformat() if transcript_cutoff else None,
            "transcript_index": latest_transcript_index(t, transcript_cutoff),
            "filings_as_of": filing_cutoff.isoformat() if filing_cutoff else None,
            "consensus_trail": snaps, "consensus_evidence": consensus_evidence, "surprise_history": hist[-8:], "provider_eps_versions": versions[-8:], "recent_filings": idx, "filing_evidence": filing_evidence, "earnings_exhibits": exhibits, "transcript_receipts": [item for _, _, item in receipts[:20]], "insider_filings": ins, "insider_evidence": insider_evidence,
            "archived_claims": [{"id": c["id"], "kind": c["kind"], "text": c["text"], "evidence": [f"{e['path']}:L{e['line']}" for e in c["evidence"]]} for c in claims],
            "how_to_cite": "Cite file:line from this disk. Re-verify a claim with `nightdesk verify`. Distinguish what the files say from your inference."}


def verify_run_coverage():
    verified, legacy, errors = 0, 0, []
    snapshots = {}
    for line, run in jl_read(p("runs.jsonl")):
        digest = run.get("coverage_sha256")
        if digest is None:
            legacy += 1
            continue
        try:
            if not isinstance(digest, str):
                raise ValueError("Invalid coverage snapshot ID")
            if digest not in snapshots:
                snapshots[digest] = load_run_coverage(digest)
            snapshot = snapshots[digest]
            if (run.get("failed") != sorted(snapshot["failed"])
                    or run.get("skipped_sources") != snapshot["skipped_sources"]
                    or run.get("by_source") != snapshot.get("by_source")
                    or run.get("ambiguous_eps", {}) != snapshot.get("ambiguous_eps", {})):
                raise ValueError("Run coverage disagrees with the pinned snapshot")
            if "result_sha256" in run:
                attempt = run.get("attempt_id")
                if not isinstance(attempt, str) or not re.fullmatch(r"[0-9a-f]{32}", attempt):
                    raise ValueError("Invalid attempt ID for archived result")
                raw_result = Path(p("attempts", "completed", attempt + ".json")).read_bytes()
                if sha(raw_result) != run["result_sha256"]:
                    raise ValueError("Archived result hash disagrees with the committed run")
            verified += 1
        except (ValueError, OSError) as exc:
            errors.append({"run_line": line, "reason": str(exc)})
    return {"verified_runs": verified, "legacy_runs": legacy, "errors": errors}


def verify_fact_conflicts(verifier):
    verified, errors = 0, []
    for line, run in jl_read(p("runs.jsonl")):
        for conflict in run.get("fact_conflicts", []):
            try:
                evidence = conflict["evidence"]
                if len({item["path"] for item in evidence}) != 1:
                    raise ValueError("Conflicting facts must belong to the same issuer archive")
                facts = []
                for item in evidence:
                    if problem := verifier.check_evidence(item):
                        raise ValueError(problem)
                    facts.append(json.loads(verifier.line(item["path"], item["line"])))
                identity = ("c", "u", "s", "e", "filed")
                if len({tuple(row[key] for key in identity) for row in facts}) != 1:
                    raise ValueError("Conflicting facts have different periods, units, concepts or filing dates")
                if len({row["v"] for row in facts}) < 2:
                    raise ValueError("Archived rows do not contain conflicting values")
                verified += 1
            except (ValueError, KeyError, TypeError, OSError) as exc:
                errors.append({"run_line": line, "reason": str(exc)})
    return {"verified": verified, "errors": errors}


def verify_all():
    """Re-verify EVERY claim ever archived against the disk as it is now (the tamper test)."""
    V = Verifier()
    rows = [c for _, c in jl_read(p("briefs", "claims.jsonl"))]
    ok, dropped = V.verify(rows)
    exhibits = F.verify_earnings_exhibits()
    coverage = verify_run_coverage()
    conflicts = verify_fact_conflicts(V)
    return {"ok": not any((dropped, exhibits["errors"], coverage["errors"], conflicts["errors"])), "claims": len(rows),
            "verified": len(ok), "dropped": dropped, "earnings_exhibits": exhibits,
            "run_coverage": coverage, "fact_conflicts": conflicts}
