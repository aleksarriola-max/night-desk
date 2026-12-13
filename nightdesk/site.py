"""Static, read-only brief page (see DESIGN.md). Built only from verified claims + real series. No backend, no chat."""
import html, json, pathlib, sys

from . import archil_io as A
from .run_report import incomplete_source_rows, run_stage_rows

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "remote"))
import nd_engine as G  # noqa: E402  (single source of truth for priorities and limits)

esc = html.escape
LABEL = {"restatement": ("RESTATEMENT?", "alert"), "filing_high": ("8-K · HIGH SIGNAL", "alert"), "risk_change": ("RISK LANGUAGE", "warm"),
         "eps_basis": ("EPS BASIS CHECK", "warm"), "new_print": ("EARNINGS PRINT", "gold"), "estimate_revision": ("CONSENSUS MOVE", "gold"), "date_change": ("DATE MOVE", "gold"),
         "new_filing": ("FILING", "cool"), "filing_batch": ("ROUTINE 8-Ks", "cool"), "insider_buy": ("INSIDER BUY", "warm"), "belief_change": ("VIEW CHANGED", "warm")}
GROUP = {"restatement": "filings", "filing_high": "filings", "risk_change": "filings", "new_filing": "filings", "filing_batch": "filings", "insider_buy": "insiders", "belief_change": "earnings",
         "eps_basis": "earnings", "new_print": "earnings", "estimate_revision": "earnings", "date_change": "earnings"}


def stamp(e):
    short = e["path"].split("/")[-1]
    if "/filings/" in e["path"]:
        short = "filing …" + short.replace(".txt", "")[-9:]
    ref = f'{esc(e["path"])}:L{e["line"]}'
    digest = esc(e["line_sha256"])
    preview = esc(e.get("preview") or "Line preview unavailable")
    return (
        f'<details class="evidence"><summary class="stamp" aria-label="Evidence {ref}">'
        f'{esc(short)} · L{e["line"]}</summary><div class="evidence-source">'
        f'<p><code>{ref}</code></p><p>{preview}</p><p>SHA-256 <code>{digest}</code></p>'
        '</div></details>'
    )


def stamps(evidence, limit=6):
    seen, out = set(), []
    for e in evidence:
        k = (e["path"], e["line"])
        if k in seen:
            continue
        seen.add(k); out.append(e)
    more = len(out) - limit
    s = "".join(stamp(e) for e in out[:limit])
    return s + (f'<span class="more">+{more} more lines (see brief.md)</span>' if more > 0 else "")


def chart_data(title, headings, rows):
    header = "".join(f'<th scope="col">{esc(heading)}</th>' for heading in headings)
    body = "".join(
        f'<tr><th scope="row">{esc(label)}</th>'
        + "".join(f'<td>{esc(str(value)) if value is not None else "Unavailable"}</td>' for value in values)
        + "</tr>" for label, *values in rows
    )
    return (f'<details class="chart-data"><summary>{esc(title)}</summary>'
            f'<table aria-label="{esc(title)}"><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></details>')


def spark(snaps):
    pts = [(i, v) for i, (_, v, _) in enumerate(snaps) if v is not None]
    table = chart_data("Consensus snapshot data", ("Captured", "EPS", "Source"), snaps) if snaps else ""
    if len(pts) < 2:
        return '<div class="trail empty">A revision trend requires at least two EPS observations.</div>' + table
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    lo, hi = min(ys), max(ys)
    span = max(hi - lo, abs(hi) * 0.02, 0.02)  # never blow rounding-level noise up into a cliff
    lo = lo - (span - (hi - lo)) / 2
    W, H = 220, 48
    path = " ".join(f"{'M' if k == 0 else 'L'}{6 + (W - 12) * (x - xs[0]) / max(1, xs[-1] - xs[0]):.1f},{6 + (H - 12) * (1 - (y - lo) / span):.1f}" for k, (x, y) in enumerate(pts))
    return (f'<svg class="spark" viewBox="0 0 {W} {H}" role="img" aria-label="Consensus EPS snapshots over time"><path d="{path}" /></svg>'
            f'<div class="trail">{len(pts)} snapshots · {ys[0]:.2f} → {ys[-1]:.2f}</div>{table}')


def surprise_strip(sur):
    if not sur:
        return '<div class="trail empty">No reported quarters on disk.</div>'
    W, H, mid = 220, 54, 27
    n = len(sur)
    bw = (W - 8) / max(n, 8)
    bars = []
    for i, (d, sp, est, rep) in enumerate(sur):
        if sp is None:
            continue
        h = min(abs(sp), 30) / 30 * (mid - 4)
        x = 4 + i * bw
        y = mid - h if sp >= 0 else mid
        cls = "beat" if sp > 0 else "miss" if sp < 0 else "meet"
        bars.append(f'<rect class="{cls}" x="{x:.1f}" y="{y:.1f}" width="{bw-3:.1f}" height="{max(h,1.5):.1f}" rx="1.5"><title>{esc(d)}: {sp:+.1f}% (est {est}, reported {rep})</title></rect>')
    table = chart_data("Earnings surprise data", ("Date", "Estimate", "Reported", "Surprise"),
                       ((date, estimate, reported, f"{surprise:+g}%" if surprise is not None else None)
                        for date, surprise, estimate, reported in sur))
    return (f'<svg class="strip" viewBox="0 0 {W} {H}" role="img" aria-label="Last {n} earnings surprises">'
            f'<line x1="0" x2="{W}" y1="{mid}" y2="{mid}"/>{"".join(bars)}</svg>'
            f'<div class="trail">n={n} quarters (bars clipped at ±30%)</div>{table}')


def range_viz(history, consensus, snapshot):
    history_data = history["data"] if history else {}
    rng = history_data.get("range")
    avg = consensus["data"].get("avg") if consensus else history_data.get("avg")
    if avg is None:
        return ""
    lo_a, hi_a = (snapshot or {}).get("low"), (snapshot or {}).get("high")
    historical_low, historical_high = rng or (None, None)
    vals = [v for v in (avg, lo_a, hi_a, historical_low, historical_high) if v is not None]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.12 or 0.1
    lo, hi = lo - pad, hi + pad
    X = lambda v: 8 + (304 * (v - lo) / (hi - lo))
    parts = []
    if lo_a is not None and hi_a is not None:
        parts.append(f'<line class="analyst" x1="{X(lo_a):.1f}" x2="{X(hi_a):.1f}" y1="30" y2="30"/><text x="{X(lo_a):.1f}" y="46" class="lab">{lo_a:g}</text><text x="{X(hi_a):.1f}" y="46" class="lab end">{hi_a:g}</text>')
    if rng:
        parts.append(f'<rect class="hist" x="{X(rng[0]):.1f}" y="18" width="{max(X(rng[1])-X(rng[0]),3):.1f}" height="9" rx="4"><title>History-derived range {rng[0]} to {rng[1]} (descriptive, not a forecast)</title></rect>')
    marker = f'x1="{X(avg):.1f}" x2="{X(avg):.1f}" y1="10" y2="36"'
    parts.append(f'<line class="cons-underlay" {marker}/><line class="cons" {marker}/>'
                 f'<text x="{X(avg):.1f}" y="8" class="lab cons-lab">consensus {avg:.2f}</text>')
    cap = "Gold bar: historical EPS range." if rng else "Historical EPS range unavailable. See Evidence and rules."
    if lo_a is not None and hi_a is not None:
        cap += " Thin line: analyst low to high."
    table = chart_data("EPS range data", ("Measure", "EPS (USD/share)"), (
        ("Consensus", avg),
        ("Analyst low", lo_a), ("Analyst high", hi_a),
        ("Historical low", historical_low), ("Historical high", historical_high),
    ))
    return (f'<svg class="rng" viewBox="0 0 320 54" role="img" aria-label="Consensus and expectation range">'
            f'{"".join(parts)}</svg><div class="trail">{cap}</div>{table}')


def transcript_evidence(report):
    from urllib.parse import urlsplit

    from .transcript import publisher_target, transcript_timing_label

    rows = []
    failures = {"publisher_pdf_changed": "Publisher PDF changed",
                "publisher_locator_changed": "Verified page or excerpt changed",
                "unlisted": "Publisher PDF was not listed",
                "index_unavailable": "Publisher index unavailable"}
    results = report.get("transcript_results") or []
    for result in results:
        title = esc(f'{result["ticker"]} {result["fiscal_quarter"]} · page {result["page"]}')
        if result["status"] == "verified" and result.get("page_url"):
            parts = urlsplit(result["page_url"])
            try:
                publisher_target(result["ticker"], parts._replace(fragment="").geturl())
                if parts.fragment != f'page={result["page"]}':
                    raise ValueError("Publisher page does not match the receipt")
            except ValueError:
                rows.append(f'<li><strong>{title}</strong> · Page link unavailable</li>')
                continue
            label = esc(result["evidence_kind"])
            timing = esc(transcript_timing_label(result))
            available = esc(result["available_at"])
            rows.append(f'<li><strong>{title}</strong> · <a href="{esc(result["page_url"])}">{label}</a>'
                        f' · {timing} <time datetime="{available}">{available}</time></li>')
        elif result["status"] == "failed":
            stage = esc(result["stage"])
            reason = failures.get(result.get("error"), "Evidence could not be verified")
            rows.append(f'<li><strong>{title}</strong> · {reason} ({stage})</li>')
    verified = ('<details class="coverage"><summary>Publisher call evidence checked in this run</summary>'
                '<ul>' + "".join(rows) + '</ul></details>') if rows else ""
    examined = {(result["ticker"], result.get("source")) for result in results}
    pending = []
    for key in ("transcript_discovery", "nvidia_transcript_discovery"):
        discovery = report.get(key) or {}
        if discovery.get("status") != "completed":
            continue
        ticker = discovery["ticker"]
        links = []
        for document in discovery.get("documents", []):
            url = document.get("source")
            if not url or document.get("status") != "listed" or (ticker, url) in examined:
                continue
            try:
                publisher_target(ticker, url)
            except ValueError:
                continue
            title = esc(f'{ticker} {document["fiscal_quarter"]}')
            links.append(f'<li><a href="{esc(url)}">{title} publisher transcript</a></li>')
        pending.extend(links[:6])
    if pending:
        verified += ('<details class="coverage"><summary>Publisher transcripts awaiting excerpt review</summary>'
                     '<p>The issuer listed these PDFs. Their excerpts are pending verification.</p>'
                     '<ul>' + "".join(pending) + '</ul></details>')
    return verified


def run_diagnostics(report):
    if report["publication_withheld"]:
        publication = "Publication withheld because coverage was incomplete."
    elif report["dry_run"]:
        publication = "Preview run."
    elif report["published"] is None:
        publication = "Publication unconfirmed."
    elif report["published"]:
        publication = "A new brief was published."
    else:
        publication = "No new brief was published."
    failures = incomplete_source_rows(report)
    incomplete = chart_data("Incomplete refreshes by source", ("Source", "Companies"), failures) if failures else ""
    return (f'<p class="coverage">{publication} <a href="../run-report.json">Run report (JSON)</a></p>'
            + chart_data("Run stages and timing", ("Stage", "Status", "Time"), run_stage_rows(report))
            + incomplete
            + transcript_evidence(report))


def build_html(res, last_brief=None, last_brief_href=None, run_report=None):
    claims = res["claims"]
    changes = [c for c in claims if not c["kind"].startswith("setup")]
    setups = [c for c in claims if c["kind"].startswith("setup")]
    names, series, dropped = res.get("names", {}), res.get("series", {}), res.get("dropped", [])
    n = len(changes)
    day = res["date"]
    notes = res.get("notes") or {}
    failed = notes.get("failed")
    skipped = notes.get("skipped_sources") or []
    stale = sorted(failed or [])
    withheld = res.get("publication_withheld", False)
    coverage = ('<p class="coverage"><strong>Preview.</strong> Publication held because the coverage failure budget was exceeded.</p>'
                if withheld else "")
    if stale:
        coverage += (f'<p class="coverage"><strong>Partial data refresh.</strong> '
                    f'{len(stale)} of {res["tickers"]} companies could not be fully refreshed. '
                    f'Last available data may be shown for {esc(", ".join(stale))}.</p>')
    elif failed is None:
        coverage += '<p class="coverage">Refresh coverage unavailable for this brief.</p>'
    if skipped:
        coverage += f'<p class="coverage"><strong>Sources skipped:</strong> {esc(", ".join(skipped))}.</p>'
    if sources := notes.get("by_source"):
        source_labels = {"filings": "SEC filings", "earnings": "Earnings data", "insiders": "Insider filings"}
        rows = []
        for key, label in source_labels.items():
            if key not in sources:
                continue
            source = sources[key]
            attempted, confirmed = int(source["attempted"]), int(source["confirmed"])
            status = "Skipped" if source["skipped"] else f"{confirmed} of {attempted} companies confirmed"
            rows.append(f"<li><strong>{label}</strong> · {status}</li>")
        if rows:
            coverage += '<details class="coverage"><summary>Coverage by source</summary><ul>' + "".join(rows) + "</ul></details>"
    if ambiguous := notes.get("ambiguous_eps"):
        rows = "".join(f'<li>{esc(ticker)} · {esc(", ".join(dates))}</li>'
                       for ticker, dates in sorted(ambiguous.items()))
        coverage += ('<details class="coverage"><summary>Conflicting provider EPS rows</summary>'
                     '<p>Any displayed EPS for these dates comes from the prior archive.</p>'
                     f'<ul>{rows}</ul></details>')
    if conflicts := notes.get("fact_conflicts"):
        rows = "".join(
            f'<li><p>{esc(item["label"])}</p><div class="stamps">{stamps(item["evidence"])}</div></li>'
            for item in conflicts
        )
        coverage += ('<details class="coverage"><summary>Unresolved SEC fact conflicts</summary>'
                     '<p>Same-day filings contain conflicting values. Filing dates leave their order unresolved.</p>'
                     f'<ul>{rows}</ul></details>')
    if run_report is not None:
        coverage += run_diagnostics(run_report)
    if n:
        head = f'{n} thing{"s" if n != 1 else ""} <em>changed</em> overnight.'
        sub = "Every line below is a verified claim: re-derived from files on an Archil disk, with source details available in every evidence stamp."
    elif stale or skipped or dropped or failed is None:
        head = "No verified changes."
        sub = "Check the data refresh and verification status before drawing conclusions."
    else:
        head = "<em>Nothing</em> changed."
        sub = "No new filings, no estimate revisions, no reported prints. The verifier re-checked the disk, and silence is a result."
    by = {}
    for c in sorted(changes, key=lambda c: (G.PRIORITY[c["kind"]], c["ticker"], c["data"].get("filed", ""))):
        by.setdefault(c["ticker"], []).append(c)
    order = sorted(by, key=lambda t: (min(G.PRIORITY[c["kind"]] for c in by[t]), t))
    chg_html = []
    for t in order:
        items = "".join(f'<li data-group="{GROUP[c["kind"]]}"><span class="kind {LABEL[c["kind"]][1]}">{LABEL[c["kind"]][0]}</span><p>{esc(c["text"])}</p><div class="stamps">{stamps(c["evidence"])}</div></li>' for c in by[t])
        chg_html.append(f'<article class="tk"><header><span class="sym">{esc(t)}</span><span class="nm">{esc(names.get(t, ""))}</span></header><ul>{items}</ul></article>')
    if (not chg_html or withheld) and last_brief:
        label = f'Last brief with changes ({esc(last_brief)})'
        if last_brief_href:
            label = f'<a href="{esc(last_brief_href)}">{label}</a>'
        chg_html.append(f'<p class="muted">{label}.</p>')
    # setups
    sb = {}
    for c in setups:
        sb.setdefault(c["ticker"], {})[c["kind"]] = c
    set_html = []
    for t in sorted(sb, key=lambda t: (sb[t].get("setup_consensus", {}).get("data", {}).get("days", 99), t)):
        k = sb[t]
        cons, hist, rev, ver = k.get("setup_consensus"), k.get("setup_history"), k.get("setup_revisions"), k.get("setup_verdict")
        sr = series.get(t, {})
        days = cons["data"]["days"] if cons else "?"
        vclass = ver["data"]["verdict"] if ver else "unavailable"
        vlabel = {"conservative": "bar looks conservative", "high": "bar still looks high", "mixed": "no clear tilt", "unreliable": "history not informative", "unavailable": "verdict unavailable"}[vclass]
        bullets = "".join(f'<li><p>{esc(c["text"])}</p><div class="stamps">{stamps(c["evidence"], 5)}</div></li>' for c in (cons, hist, rev, ver) if c)
        charts = (f'<div class="viz"><div>{range_viz(hist, cons, sr.get("consensus"))}</div>'
                  f'<div>{surprise_strip(sr.get("surprises", []))}</div><div>{spark(sr.get("snaps", []))}</div></div>') if sr else ""
        set_html.append(
            f'<article class="setup {vclass}"><header><span class="sym">{esc(t)}</span><span class="nm">{esc(names.get(t, ""))}</span>'
            f'<span class="when">reports {esc(cons["data"]["next"]) if cons else "?"} · in {days} day{"s" if days != 1 else ""}</span></header>'
            f'{charts}'
            f'<div class="verdict {vclass}"><b>Setup:</b> {esc(vlabel)}</div>'
            f'<details><summary>Evidence and rules</summary><ul>{bullets}</ul></details></article>')
    drop_html = "".join(f'<li><b>{esc(d["ticker"])}</b> {esc(d["kind"])}: {esc(d["reason"])}</li>' for d in dropped)
    if "dropped" not in res:
        verification = '<p class="muted">Details of dropped claims are unavailable in this archived view.</p>'
    elif dropped:
        verification = f'<ul class="drops">{drop_html}</ul>'
    else:
        verification = '<p class="muted">Nothing was dropped.</p>'
    nver = len(claims)
    limits = "".join(f"<li>{esc(x)}</li>" for x in G.LIMITS)
    return TEMPLATE.format(
        title=f"Night Desk — {esc(day)}", day=esc(day), head=head, sub=esc(sub), run=esc(res["run_ts"]), tickers=res["tickers"], nver=nver, ndrop=len(dropped) if "dropped" in res else "—", dropcls=('bad' if dropped else ''),
        coverage=coverage, changes="".join(chg_html), setups="".join(set_html) or '<p class="muted">No company reports within 30 days.</p>',
        drops=verification, limits=limits,
        chips="" if not n else '<div class="chips" role="group" aria-label="Filter"><button class="chip on" aria-pressed="true" data-f="all">All</button><button class="chip" aria-pressed="false" data-f="filings">Filings</button><button class="chip" aria-pressed="false" data-f="earnings">Earnings</button><button class="chip" aria-pressed="false" data-f="insiders">Insiders</button></div>')


def brief_ledger(disk):
    raw = A.read(disk, "briefs/claims.jsonl") or ""
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def latest_brief(ledger, keys):
    return next((claim["brief"] for claim in reversed(ledger) if claim.get("brief") in keys), None)


def build(d, outdir, res=None, brief_file=None, run_report=None, *, include_last_change=True):
    """brief_file: render an ARCHIVED brief ('latest' or e.g. 2026-12-11.md) from the append-only claims ledger."""
    outdir = pathlib.Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    keys = [o.key for o in d.list_objects("briefs/").objects if o.key.endswith(".md")]
    last_brief = last_brief_href = None
    if brief_file:
        ledger = brief_ledger(d)
        if brief_file == "latest":
            want = latest_brief(ledger, keys)
            if want is None:
                raise SystemExit("no archived briefs")
        else:
            want = "briefs/" + brief_file.split("/")[-1]
        sel = [c for c in ledger if c["brief"] == want]
        brief = A.read(d, want)
        if not sel or not brief:
            raise SystemExit(f"no archived brief with verified claims for {want}")
        run_ts = sel[0].get("run")
        runs = [json.loads(line) for line in (A.read(d, "runs.jsonl") or "").splitlines() if line.strip()]
        run = next((r for r in reversed(runs) if r.get("brief") == want), None)
        if run is None:
            legacy = [r for r in runs if "brief" not in r and r.get("ts") == run_ts
                      and r.get("wrote", True)]
            run = legacy[0] if len(legacy) == 1 else {}
        res = {"claims": sel, "notes": {"failed": run.get("failed"), "skipped_sources": run.get("skipped_sources"),
                                           "by_source": run.get("by_source"),
                                           "fact_conflicts": run.get("fact_conflicts"),
                                           "ambiguous_eps": run.get("ambiguous_eps")},
               "tickers": run.get("tickers", "—"), "date": want[7:-3],
               "run_ts": run_ts or "—", "brief": brief}
    elif res is None:
        A.deploy(d)
        res = A.run_remote(d, "night --no-write")
    if (include_last_change and not brief_file and keys
            and (res.get("publication_withheld")
                 or not any(not claim["kind"].startswith("setup") for claim in res["claims"]))):
        if previous := latest_brief(brief_ledger(d), keys):
            last_brief = previous.rsplit("/", 1)[-1]
            try:
                build(d, outdir / "last-change", brief_file=last_brief)
            except SystemExit:
                # A missing older archive should not prevent rendering today's brief.
                pass
            else:
                last_brief_href = "last-change/index.html"
    (outdir / "index.html").write_text(build_html(res, last_brief, last_brief_href, run_report), encoding="utf-8")
    (outdir / "brief.md").write_text(res["brief"], encoding="utf-8")
    return str(outdir / "index.html")


TEMPLATE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Caveat:wght@500&family=Instrument+Serif:ital@0;1&display=swap" rel="stylesheet">
<style>
:root{{--ink:#14110f;--ink2:#1e1918;--line:#2e2725;--paper:#f6f0e4;--pi:#1f1b1a;--pl:#e3d9c6;--gold:#e8b85a;--gold2:#f7dc9a;--coral:#ca5551;--ok:#5f8f6a;--bad:#a24441;--muted:#8a817e;--paper-alert:#a13834;--paper-green:#356744;
--serif:"Instrument Serif",Georgia,"Times New Roman",serif;--sans:"Helvetica Neue",Helvetica,Arial,system-ui,sans-serif;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}}
*{{box-sizing:border-box}}html{{background:var(--ink)}}
body{{margin:0;color:#f4f3f1;font-family:var(--sans);line-height:1.5;-webkit-font-smoothing:antialiased;
background:radial-gradient(900px 520px at 82% -8%,rgba(232,184,90,.20),transparent 62%),radial-gradient(700px 500px at 8% 4%,rgba(202,85,81,.08),transparent 60%),var(--ink);min-height:100vh}}
.wrap{{max-width:1040px;margin:0 auto;padding:28px 20px 80px}}
.top{{display:flex;flex-wrap:wrap;gap:6px 18px;justify-content:space-between;align-items:center;font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--gold2);opacity:.9}}
.top .lamp{{display:inline-block;width:9px;height:9px;border-radius:50%;background:var(--gold);box-shadow:0 0 14px 4px rgba(232,184,90,.65);margin-right:10px;vertical-align:1px}}
.top .meta{{color:#c4b8ae;letter-spacing:.06em;text-transform:none;font-size:12.5px}}
h1{{font-family:var(--serif);font-weight:400;font-size:clamp(46px,8.4vw,104px);line-height:1.08;padding-bottom:.06em;letter-spacing:-.03em;margin:40px 0 10px;
background:linear-gradient(180deg,var(--gold2),var(--gold) 62%,#b88a36);-webkit-background-clip:text;background-clip:text;color:transparent}}
h1 em{{font-style:italic}}
.lead{{font-size:19px;color:#d9d3cf;max-width:640px;margin:0 0 6px}}
.hand{{font-family:"Caveat",cursive;color:var(--gold);font-size:21px;margin:4px 0 26px;transform:rotate(-1deg);display:inline-block}}
.stats{{display:flex;flex-wrap:wrap;gap:10px;margin:8px 0 34px}}
.pill{{border:1px solid var(--line);background:rgba(30,25,24,.7);border-radius:999px;padding:7px 15px;font-size:13px;color:#cfc8c4}}.pill b{{color:#fff;font-weight:600;font-variant-numeric:tabular-nums}}
.pill.ok b{{color:#9cc7a6}}.pill.bad b{{color:#e68b87}}
.paper{{background:var(--paper);color:var(--pi);border-radius:6px;padding:34px clamp(18px,4vw,46px) 40px;box-shadow:0 30px 80px -20px rgba(0,0,0,.7),0 0 0 1px rgba(0,0,0,.25),0 0 120px -30px rgba(232,184,90,.35);
background-image:repeating-linear-gradient(0deg,rgba(80,60,30,.025) 0 1px,transparent 1px 3px);animation:rise .7s ease-out both}}
@keyframes rise{{from{{opacity:0;transform:translateY(14px)}}to{{opacity:1;transform:none}}}}
.paper a{{color:#71331d}}.paper a:focus-visible{{outline:2px solid var(--paper-alert);outline-offset:2px}}
.paper h2{{font-family:var(--serif);font-weight:400;font-size:34px;letter-spacing:-.01em;margin:0 0 4px}}
.paper h2 + .sub{{color:#6f655f;font-size:13.5px;margin:0 0 20px}}
.coverage{{border-left:3px solid #8a5b18;padding:10px 14px;background:#f3e6ca;margin:0 0 20px}}
.sec{{margin-top:40px;padding-top:6px;border-top:1px solid var(--pl)}}
.chips{{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 22px}}.chip{{font:inherit;font-size:13px;border:1px solid var(--pl);background:transparent;color:#5b514c;border-radius:999px;padding:5px 14px;cursor:pointer}}
.chip.on{{background:var(--pi);color:var(--paper);border-color:var(--pi)}}.chip:focus-visible,.stamp:focus-visible,summary:focus-visible{{outline:2px solid var(--coral);outline-offset:2px}}
.tk{{padding:16px 0 6px;border-top:1px solid var(--pl)}}.tk:first-of-type{{border-top:0}}
.tk header,.setup header{{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}}
.sym{{font-family:var(--mono);font-weight:700;font-size:15px;background:var(--pi);color:var(--paper);padding:2px 9px;border-radius:4px;letter-spacing:.04em}}
.nm{{color:#6f655f;font-size:14px}}.when{{margin-left:auto;font-family:var(--mono);font-size:12.5px;color:var(--paper-alert)}}
ul{{list-style:none;margin:10px 0 0;padding:0}}li{{padding:10px 0;border-bottom:1px dashed var(--pl)}}li:last-child{{border-bottom:0}}
li p{{margin:6px 0 8px;font-size:15.5px}}
.kind{{font-size:10.5px;letter-spacing:.11em;font-weight:700;padding:2px 8px;border-radius:3px;border:1px solid currentColor}}
.kind.alert{{color:var(--paper-alert)}}.kind.warm{{color:#83551d}}.kind.gold{{color:#7a6a1e}}.kind.cool{{color:#5b6b78}}
.stamps{{display:flex;flex-wrap:wrap;gap:6px}}
.stamp{{font:11.5px var(--mono);color:var(--paper-alert);background:#fbefe7;border:1px dashed var(--paper-alert);border-radius:3px;padding:2px 7px;cursor:pointer;transform:rotate(-.4deg)}}
.stamp:hover{{background:#f8e0d2}}.more{{font-size:11.5px;color:#6f655f;align-self:center}}
.silence{{padding:34px 0 10px}}.silence .big{{font-family:var(--serif);font-size:56px;font-style:italic;letter-spacing:-.02em}}.silence p{{color:#6f655f;max-width:560px}}
.setup{{border:1px solid var(--pl);border-left:4px solid var(--muted);border-radius:4px;padding:16px 18px 10px;margin:16px 0;background:rgba(255,255,255,.35)}}
.setup.conservative{{border-left-color:var(--ok)}}.setup.high{{border-left-color:var(--coral)}}.setup.mixed{{border-left-color:var(--gold)}}
.viz{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:18px;margin:14px 0 8px}}
.chart-data table{{width:100%;table-layout:fixed;border-collapse:collapse;font-size:.82rem;overflow-wrap:anywhere}}
.chart-data th,.chart-data td{{text-align:left;vertical-align:top;padding:.3rem .2rem;border-bottom:1px solid var(--pl)}}
svg{{width:100%;height:auto;overflow:visible}}.rng .analyst{{stroke:#76685a;stroke-width:2}}.rng .hist{{fill:#a27222}}
.rng .cons-underlay{{stroke:var(--paper);stroke-width:5}}.rng .cons{{stroke:var(--paper-alert);stroke-width:2.4}}
.lab{{font:10px var(--mono);fill:#6f655f}}.lab.end{{text-anchor:end}}.cons-lab{{fill:var(--paper-alert);text-anchor:middle}}
.strip line{{stroke:#846b50}}.strip .beat{{fill:#a27222}}.strip .miss{{fill:var(--paper-alert)}}.strip .meet{{fill:#76685a}}
.spark path{{fill:none;stroke:var(--pi);stroke-width:2;stroke-linejoin:round}}.trail{{font-size:12px;color:#6f655f;margin-top:4px}}.trail.empty{{font-style:italic}}
.verdict{{font-size:14.5px;padding:6px 0 4px}}.verdict.conservative b{{color:var(--paper-green)}}.verdict.high b{{color:var(--paper-alert)}}
details{{margin:6px 0 4px}}summary{{cursor:pointer;font-size:13px;color:#6f655f}}
.ver{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:20px}}.drops li{{color:var(--bad)}}.muted{{color:#6f655f}}
.foot{{margin-top:44px;color:#b9b1ad;font-size:14px}}.foot h3{{font-family:var(--serif);font-weight:400;font-size:26px;color:var(--gold2);margin:0 0 8px}}
.foot li{{border:0;padding:3px 0;color:#a79f9b}}.foot .breaks{{border-left:3px solid var(--gold);padding-left:14px;color:#e7e1dd;margin:0 0 22px}}
.evidence{{min-width:0;margin:0}}
.evidence[open]{{flex-basis:100%;margin:.25rem 0}}
.evidence-source{{padding:.5rem .8rem;border-left:3px solid var(--coral);overflow-wrap:anywhere}}
.evidence-source p{{font-size:.86rem}}
.evidence-source code{{font-size:.78rem}}
@media (prefers-reduced-motion:reduce){{.paper{{animation:none}}}}
@media print{{body{{background:#fff}}.top,.stats,.foot,.chips{{display:none}}.paper{{box-shadow:none}}}}
</style></head><body><div class="wrap">
<div class="top"><span><i class="lamp"></i>Night Desk</span><span class="meta">built on Archil · run {run} UTC</span></div>
<h1>{head}</h1>
<p class="lead">{sub}</p>
<span class="hand">the lamp stays on, the disk remembers</span>
<div class="stats"><span class="pill"><b>{tickers}</b> companies watched</span><span class="pill ok"><b>{nver}</b> claims verified</span><span class="pill {dropcls}"><b>{ndrop}</b> dropped by the verifier</span><span class="pill">brief date <b>{day}</b></span></div>
<main class="paper">
<h2>Morning brief</h2><p class="sub">{day} · what changed, then the earnings setups. Every bullet ends in stamps that point to the exact line on the disk.</p>
{coverage}{chips}<section id="changes">{changes}</section>
<section class="sec"><h2>Earnings setups</h2><p class="sub">Companies reporting within 30 days. Ranges and rules are descriptive statistics, never a forecast and never advice.</p>{setups}</section>
<section class="sec"><h2>Verification</h2><div class="ver"><div><p>The verifier re-opened every pointed line, checked its hash, and <b>re-derived</b> each number from the files. A claim that fails is dropped, never softened.</p></div><div>{drops}</div></div></section>
</main>
<footer class="foot"><div class="breaks"><h3>What breaks without the disk</h3>No disk, no corpus: nothing to diff against. No snapshots, no revision trail. No immutable filings, no evidence to verify. The agent forgets every night, and the disk does not.</div>
<h3>Honest limits</h3><ul>{limits}</ul></footer></div>
<script>
document.querySelectorAll('.chip').forEach(button => button.addEventListener('click', () => {{
  document.querySelectorAll('.chip').forEach(chip => {{
    chip.classList.toggle('on', chip === button);
    chip.setAttribute('aria-pressed', String(chip === button));
  }});
  document.querySelectorAll('#changes .tk').forEach(card => {{
    const rows = [...card.querySelectorAll('li[data-group]')];
    rows.forEach(row => {{
      row.hidden = button.dataset.f !== 'all' && row.dataset.group !== button.dataset.f;
    }});
    card.hidden = rows.every(row => row.hidden);
  }});
}}));
</script></body></html>'''
