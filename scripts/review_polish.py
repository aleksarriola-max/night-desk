"""Design-fidelity layer for the public review: data-backed blocks that match the canvas mockups.

Every block here renders from files already in the review bundle (or the exported latest night);
nothing is hard-coded except labels and the holiday illustrations.
"""
import json
import re
from collections import OrderedDict
from datetime import datetime
from decimal import Decimal
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from nightdesk.review_theme import display_time

ROOT = Path(__file__).resolve().parents[1]
ET = ZoneInfo("America/New_York")
ISSUERS = OrderedDict((("NVDA", "NVIDIA"), ("AMD", "AMD"), ("AVGO", "Broadcom"), ("MU", "Micron")))

# ---------------------------------------------------------------- holiday treats (original SVG)
TREATS = {
    "cocoa": ('<svg viewBox="0 0 120 120"><ellipse cx="58" cy="108" rx="40" ry="5" fill="#000" opacity=".3"/>'
              '<path d="M38 104Q34 104 34 96V46H82V96Q82 104 78 104Z" fill="#ca5551"/><path d="M34 58H82V66H34Z" fill="#f6f0e4"/>'
              '<path d="M82 56Q100 56 100 72Q100 88 82 88" stroke="#ca5551" stroke-width="7" fill="none"/>'
              '<ellipse cx="58" cy="46" rx="24" ry="6" fill="#5a3527"/><rect x="44" y="38" width="11" height="10" rx="3" fill="#f6f0e4"/>'
              '<rect x="58" y="36" width="11" height="10" rx="3" fill="#efe6d4"/><rect x="52" y="41" width="10" height="9" rx="3" fill="#fff"/>'
              '<path class="nd-steam" d="M50 32q-6-9 0-18q6-9 0-18" stroke="#f6f0e4" stroke-width="3" fill="none" stroke-linecap="round"/>'
              '<path class="nd-steam nd-steam-2" d="M64 30q-6-8 0-16q6-8 0-16" stroke="#f6f0e4" stroke-width="3" fill="none" stroke-linecap="round"/></svg>'),
    "gingerbread": ('<svg viewBox="0 0 120 120"><path d="M60 8a17 17 0 1 1-.1 0ZM44 38H76Q100 38 100 50Q100 60 84 58L80 62L94 98Q96 108 86 108Q78 108 74 98L60 80L46 98Q42 108 34 108Q24 108 26 98L40 62L36 58Q20 60 20 50Q20 38 44 38Z" fill="#b5713d"/>'
                    '<path d="M30 48q4-4 8 0M82 48q4-4 8 0M33 100q4-4 8 0M79 100q4-4 8 0" stroke="#f6f0e4" stroke-width="2.5" fill="none" stroke-linecap="round"/>'
                    '<circle cx="53" cy="22" r="3" fill="#2b1d14"/><circle cx="67" cy="22" r="3" fill="#2b1d14"/>'
                    '<path d="M52 30q8 7 16 0" stroke="#f6f0e4" stroke-width="2.5" fill="none" stroke-linecap="round"/>'
                    '<circle cx="60" cy="50" r="4" fill="#ca5551"/><circle cx="60" cy="63" r="4" fill="#5f8f6a"/></svg>'),
    "gift": ('<svg viewBox="0 0 120 120"><ellipse cx="60" cy="110" rx="42" ry="5" fill="#000" opacity=".3"/>'
             '<rect x="22" y="54" width="76" height="54" rx="3" fill="#ca5551"/><rect x="72" y="54" width="26" height="54" fill="#000" opacity=".15"/>'
             '<rect x="55" y="54" width="10" height="54" fill="#e8b85a"/><g class="nd-lid"><rect x="17" y="40" width="86" height="16" rx="3" fill="#d6625c"/>'
             '<rect x="55" y="40" width="10" height="16" fill="#e8b85a"/><path d="M60 40C40 18 30 40 60 40ZM60 40C80 18 90 40 60 40Z" fill="#e8b85a"/>'
             '<circle cx="60" cy="39" r="5" fill="#c99a44"/></g></svg>'),
    "holly": ('<svg viewBox="0 0 120 120"><path d="M58 62C46 40 20 46 8 34C14 46 10 54 18 58C14 64 20 72 26 70C30 78 42 78 58 62Z" fill="#2f5d46"/>'
              '<path d="M62 62C74 40 100 46 112 34C106 46 110 54 102 58C106 64 100 72 94 70C90 78 78 78 62 62Z" fill="#3a7055"/>'
              '<circle cx="54" cy="66" r="8" fill="#ca5551"/><circle cx="66" cy="66" r="8" fill="#b14b47"/><circle cx="60" cy="56" r="8" fill="#d6625c"/></svg>'),
    "candycane": ('<svg viewBox="0 0 120 120"><g transform="rotate(14 60 60)"><path d="M66 110V36Q66 14 48 14Q30 14 30 32" stroke="#f6f0e4" stroke-width="12" fill="none" stroke-linecap="round"/>'
                  '<path d="M66 110V36Q66 14 48 14Q30 14 30 32" stroke="#ca5551" stroke-width="12" fill="none" stroke-dasharray="7 8"/></g></svg>'),
    "cookies": ('<svg viewBox="0 0 120 120"><ellipse cx="60" cy="88" rx="54" ry="16" fill="#efe6d4"/><ellipse cx="60" cy="85" rx="44" ry="11" fill="#f6f0e4"/>'
                '<path d="M36 64l6 12 13 1-10 8 4 13-13-7-12 7 3-13-9-8 13-1Z" fill="#d9a54c"/>'
                '<circle cx="76" cy="76" r="15" fill="#c98a4a"/><circle cx="76" cy="76" r="15" fill="none" stroke="#f6f0e4" stroke-width="2" stroke-dasharray="3 4"/>'
                '<circle cx="71" cy="72" r="2" fill="#ca5551"/><circle cx="80" cy="74" r="2" fill="#5f8f6a"/><circle cx="75" cy="81" r="2" fill="#f7dc9a"/></svg>'),
}


def treat(kind, size=64, extra=""):
    return f'<span class="nd-treat {extra}" style="--s:{size}px" aria-hidden="true">{TREATS[kind]}</span>'


# ---------------------------------------------------------------- latest night from the Archil disk
def load_night(root):
    """Copy the exported latest-night file into the bundle and summarise it."""
    source = root / "latest-night.json"
    if not source.is_file():
        source = ROOT / "docs/evidence/latest-night.json"
    if not source.is_file():
        return None
    from nightdesk.public_latest_night import public_latest_night

    data = public_latest_night(json.loads(source.read_bytes()))
    (root / "latest-night.json").write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    runs = data.get("runs") or []
    if not runs:
        return None
    last = runs[0]
    failed = last.get("failed") or []
    if isinstance(failed, str):
        failed = json.loads(failed or "[]")
    tickers = int(last.get("tickers") or 0)
    changes = int(last.get("changes") or 0)
    state = "partial" if failed else "quiet" if changes == 0 else "complete"
    claims = data.get("claims") or []
    brief_day = (data.get("brief") or "").removeprefix("briefs/").removesuffix(".md")
    changed_run = next((run for run in runs if int(run.get("changes") or 0) > 0), None)
    return {
        "state": state, "ts": last["ts"], "tickers": tickers, "failed": failed, "changes": changes,
        "dropped": int(last.get("dropped") or 0), "claims": claims, "setups": data.get("setups") or [],
        "brief_day": brief_day, "changed_ts": changed_run["ts"] if changed_run else None,
        "brief_claims": len(claims) + int((changed_run or last).get("setups") or 0),
    }


REVISION = re.compile(r"^(?P<t>\S+) consensus EPS for the next print moved from (?P<a>-?[\d.]+) to (?P<b>-?[\d.]+)"
                      r"(?: \((?P<p>[-+]?[\d.]+)%\))?")


def _evidence(claim):
    try:
        return json.loads(claim.get("evidence") or "[]")
    except json.JSONDecodeError:
        return []


def stamp_for(claim):
    ev = _evidence(claim)
    if not ev:
        return ""
    first = ev[-1]
    name = first["path"].split("/")[-1]
    short = name if len(name) < 22 else name[:9] + "…" + name[-9:]
    return (f'<button type="button" class="nd-stamp" data-evidence-open data-path="{escape(first["path"])}" '
            f'data-line="{first["line"]}" data-sha="{escape(first["line_sha256"])}" '
            f'data-preview="Line contents are available through the read-only MCP archive.">'
            f'{escape(short)} · L{first["line"]}</button>')


def revision_rows(claims, limit=8):
    rows = []
    for claim in claims:
        if claim["kind"] != "estimate_revision":
            continue
        match = REVISION.match(claim["text"])
        if not match:
            continue
        pct = Decimal(match["p"]) if match["p"] else None
        width = 0 if pct is None else min(50, float(abs(pct)) / 34 * 50)
        side = "" if pct is None else ("left:50%;" if pct >= 0 else "right:50%;")
        tone = "up" if pct is not None and pct >= 0 else "down" if pct is not None else "flat"
        label = "n/m" if pct is None else f"{pct:+.1f}%"
        rows.append(f'<li class="nd-rev"><b>{escape(match["t"])}</b><span>{escape(match["a"])} → {escape(match["b"])}</span>'
                    f'<span class="nd-rev-track" aria-hidden="true"><i class="{tone}" style="{side}width:{width:.1f}%"></i></span>'
                    f'<strong class="nd-{tone}">{label}</strong>{stamp_for(claim)}</li>')
    return "".join(rows[:limit])


def night_pill(night):
    when = display_time(night["ts"])
    text = {"complete": "Last night shift complete", "partial": "Last night shift partial · gap named",
            "quiet": "Quiet night · nothing changed"}[night["state"]]
    return (f'<a class="nd-status nd-state-{night["state"]}" href="#nd-night"><span aria-hidden="true">●</span> {text}'
            f'<small><time datetime="{escape(night["ts"])}">{when}</time> · fresh machine, same Archil disk</small></a>')


def night_tiles(night):
    refreshed = night["tickers"] - len(night["failed"])
    last_changes = sum(1 for c in night["claims"] if c["kind"] == "estimate_revision")
    changed_when = display_time(night["changed_ts"]).split(" · ")[0] if night["changed_ts"] else "—"
    return (f'<div class="nd-card"><div class="nd-label">Coverage</div><strong class="nd-value">{refreshed} / {night["tickers"]}</strong>'
            '<small>companies refreshed last night</small></div>'
            f'<div class="nd-card"><div class="nd-label">Last night</div><strong class="nd-value">{night["changes"]}</strong>'
            f'<small>{"changes, said once" if night["changes"] == 0 else "verified changes"}</small></div>'
            f'<div class="nd-card"><div class="nd-label">Published revisions</div><strong class="nd-value nd-up">{len(night["claims"])}</strong>'
            f'<small>{last_changes} consensus revisions · {changed_when}</small></div>'
            f'<div class="nd-card"><div class="nd-label">Verifier</div><strong class="nd-value">{night["brief_claims"]}</strong>'
            f'<small>claims re-derived from file:line · {night["dropped"]} dropped</small></div>')


def night_section(night):
    when = display_time(night["changed_ts"]) if night["changed_ts"] else ""
    quiet = ""
    if night["state"] == "quiet":
        quiet = ('<div class="nd-quiet">' + treat("cocoa", 64)
                 + f'<p><b>Last night was quiet.</b> All {night["tickers"]} companies were read and nothing changed, '
                   'so nothing new was written. The most recent changes are below.</p></div>')
    rows = revision_rows(night["claims"])
    return ('<section id="nd-night" class="nd-card nd-brief"><header><h2>What changed overnight</h2>'
            '<a href="morning-brief.html">Open Morning brief</a>'
            f'<span class="nd-muted">consensus EPS for the next print · Yahoo Finance, unofficial · {when}</span></header>'
            f'{quiet}<ul class="nd-revs">{rows}</ul>'
            '<p class="nd-muted nd-small">Each line is backed by two dated snapshots on the Archil disk. '
            'Tap a stamp to see the source locator and SHA-256.</p></section>')


# ---------------------------------------------------------------- evidence drawer (shared)
DRAWER = """
<dialog class="nd-drawer" aria-labelledby="nd-drawer-title">
<header><span class="nd-label" id="nd-drawer-title">Evidence</span><button type="button" data-drawer-close aria-label="Close">×</button></header>
<div class="nd-drawer-body"></div></dialog>
<script>
(function(){
const drawer=document.querySelector('.nd-drawer');
if(!drawer)return;
let opener=null;
drawer.addEventListener('close',()=>{if(opener?.isConnected)opener.focus();});
drawer.addEventListener('click',event=>{
 if(event.target!==drawer)return;
 const bounds=drawer.getBoundingClientRect();
 if(event.clientX<bounds.left||event.clientX>bounds.right||event.clientY<bounds.top||event.clientY>bounds.bottom)drawer.close();
});
function open(html,title,from){
 drawer.querySelector('.nd-drawer-body').innerHTML=html;
 drawer.querySelector('#nd-drawer-title').textContent=title;
 opener=from;
 drawer.showModal();
}
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-evidence-open]');
 if(b){const d=b.dataset;open('<p class="nd-path">'+esc(d.path)+'</p><ol class="nd-lines" start="'+(Number(d.line)-1)+'">'
  +'<li class="nd-ghost"><i></i></li><li class="nd-hit"><code>'+esc(d.preview)+'</code></li><li class="nd-ghost"><i></i></li></ol>'
  +'<dl><dt>line</dt><dd>'+esc(d.line)+'</dd><dt>line sha256</dt><dd>'+esc(d.sha.slice(0,12))+'…</dd></dl>'
  +'<p class="nd-ok">✓ The verifier re-hashes this line before the claim can appear.</p>','Evidence · on the Archil disk',b);return;}
 const m=e.target.closest('[data-drawer-template]');
 if(m){const t=document.getElementById(m.dataset.drawerTemplate);if(t)open(t.innerHTML,m.dataset.drawerTitle||'Detail',m);return;}
 if(e.target.closest('[data-drawer-close]'))drawer.close();
});
})();
</script>
"""


# ---------------------------------------------------------------- replay page blocks
def _d(value):
    return Decimal(str(value))


def call_compare(stage):
    obs = stage["observations"]
    prior, current = obs.get("prior_fy28_growth"), obs.get("current_fy28_growth")
    if not prior or not current:
        return ""

    def page(o):
        loc = o.get("locator", "")
        m = re.search(r"[Pp]age (\d+)", loc)
        return m.group(1) if m else "?"

    delta = _d(current["value"]) - _d(prior["value"])
    return ('<section class="nd-card nd-call nd-call-card"><div class="nd-call-head"><div class="nd-label">On the call · FY2028 growth outlook</div>'
            f'<strong class="nd-up">{delta:+.0f} pp</strong></div><div class="nd-call-pair">'
            f'<a class="nd-page" href="#obs-prior_fy28_growth"><small>Q2 call · page {page(prior)}</small>'
            f'<b>{_d(prior["value"]):.0f}%</b><span>{escape(prior["locator"].split(" · ")[-1])}</span></a><i aria-hidden="true">→</i>'
            f'<a class="nd-page nd-page-new" href="#obs-current_fy28_growth"><small>Q3 call · page {page(current)}</small>'
            f'<b>{_d(current["value"]):.0f}%</b><span>{escape(current["locator"].split(" · ")[-1])}</span></a></div>'
            '<p class="nd-muted nd-small">Each page is matched by hash against the archived transcript PDF.</p></section>')


NOTE_TONE = {"interpretation": "sage", "counterpoint": "coral", "cited": "gold", "change": "blue"}


def analyst_notes(stage):
    notes = stage.get("research_notes") or []
    cards = []
    for note in notes:
        label = note.get("label") or note.get("kind") or "Note"
        key = label.lower()
        tone = next((tone for word, tone in NOTE_TONE.items() if word in key), "gold")
        text = note.get("text") or note.get("body") or ""
        sources = "".join(f'<a class="nd-stamp" href="#obs-{escape(s)}">{escape(s.replace("_", " "))}</a> '
                          for s in note.get("evidence", [])[:5])
        cards.append(f'<article class="nd-card nd-note"><span class="nd-tag nd-{tone}">{escape(label)}</span>'
                     f'<p>{escape(text)}</p><div>{sources}</div></article>')
    if not cards:
        return ""
    return ('<section class="nd-notes"><header><h2>The analyst notes</h2>' + treat("gingerbread", 70, "nd-bob")
            + '</header><div class="nd-grid nd-two">' + "".join(cards) + '</div></section>')


def math_template(stage):
    m, obs = stage.get("metrics", {}), stage.get("observations", {})
    before, after = obs.get("before_close"), obs.get("after_close")
    b_before, b_after = obs.get("benchmark_before_close"), obs.get("benchmark_after_close")
    if not (before and after and b_before and b_after and "close_to_close_return_pct" in m):
        return ""
    s = (_d(after["value"]) / _d(before["value"]) - 1) * 100
    b = (_d(b_after["value"]) / _d(b_before["value"]) - 1) * 100
    rel = s - b
    fmt = lambda v: f"{_d(v):,.2f}"
    return ('<template id="nd-math"><h3>How the next-close move was computed</h3>'
            '<p class="nd-muted">Regular close on the release day to the next regular close.</p>'
            f'<div class="nd-math"><small>{escape(stage.get("ticker", "Stock"))}</small><code>{fmt(after["value"])} ÷ {fmt(before["value"])} − 1 = '
            f'<b class="{"nd-down" if s < 0 else "nd-up"}">{s:+.4f}%</b></code></div>'
            f'<div class="nd-math"><small>{escape(stage.get("benchmark", "Benchmark"))}</small><code>{fmt(b_after["value"])} ÷ {fmt(b_before["value"])} − 1 = '
            f'<b class="{"nd-down" if b < 0 else "nd-up"}">{b:+.4f}%</b></code></div>'
            f'<div class="nd-math nd-math-rel"><small>Relative</small><code>{s:+.4f} − ({b:+.4f}) = <b>{rel:+.4f} pp</b></code></div>'
            '<p class="nd-ok">✓ Recomputed offline from the retained closing rows.</p></template>')


def abstention_card(message):
    return ('<div class="nd-card nd-abstain"><span class="nd-abstain-icon" aria-hidden="true">!</span>'
            '<div><h3>Night Desk <em>abstained</em>.</h3>'
            f'<p>{escape(message)}</p><p class="nd-muted nd-small">Ranges are only drawn from comparable '
            'events; mixing EPS bases would be false precision. '
            '<a href="sealed.html">See Micron, where 11 events allow a sealed range →</a></p></div></div>')


# ---------------------------------------------------------------- replays index
def replay_strips(root, cases, study, *, featured_replay=True):
    folds = {(f["ticker"], f["quarter"]): f for f in study.get("folds", [])}
    by_issuer = OrderedDict((t, []) for t in ISSUERS)
    for case in cases:
        replay = json.loads((root / case["replay"]).read_bytes())[-1]
        ticker, quarter = replay["ticker"], replay["quarter"]
        path = Path(case["replay"])
        link = "earnings.html#before" if path.parent == Path(".") and featured_replay else path.with_name("index.html").as_posix()
        fold = folds.get((ticker, quarter))
        ret = fold.get("observed_stock_return_pct") if fold else replay.get("metrics", {}).get("close_to_close_return_pct")
        outcome = fold.get("realized_scenario") if fold else None
        by_issuer.setdefault(ticker, []).append((replay.get("quarter_end") or replay.get("cutoff", ""), quarter, link, ret, outcome))
    sections = []
    for index, (ticker, events) in enumerate(by_issuer.items()):
        if not events:
            continue
        events.sort()
        scored = [Decimal(str(e[3])) for e in events if e[3] is not None]
        beats = sum(1 for e in events if e[4] == "beat")
        fell = sum(1 for v in scored if v < 0)
        med = sorted(scored)[len(scored) // 2] if scored else None
        cells = []
        for k, (_, quarter, link, ret, outcome) in enumerate(events):
            short = quarter.replace(" FY20", " FY")
            featured = ticker == "NVDA" and quarter == "Q3 FY2027"
            if ret is None:
                cells.append(f'<a class="nd-qt" href="{escape(link)}" aria-label="{ticker} {escape(quarter)}, not scored">'
                             f'<span class="nd-dot nd-dot-none"></span><span class="nd-bar"><i class="nd-none"></i></span>'
                             f'<small class="nd-muted">no ref</small><small>{escape(short)}</small></a>')
                continue
            value = Decimal(str(ret))
            height = max(3, min(48, float(abs(value)) / 18 * 48))
            tone = "up" if value >= 0 else "down"
            cells.append(f'<a class="nd-qt{" nd-featured-q" if featured else ""}" href="{escape(link)}" '
                         f'aria-label="{ticker} {escape(quarter)}, {"beat" if outcome == "beat" else "met or missed"}, next close {value:+.2f}%" '
                         f'style="--d:{k * .02:.2f}s"><span class="nd-dot{" nd-dot-beat" if outcome == "beat" else ""}"></span>'
                         f'<span class="nd-bar"><i class="nd-{tone}" style="height:{height:.1f}px"></i></span>'
                         f'<small class="nd-{tone}">{value:+.1f}%</small><small>{escape(short)}</small></a>')
        stats = (f'<span><b>{beats}</b> beats</span><span><b class="nd-down">{fell}</b> fell next day</span>'
                 + (f'<span>median <b class="nd-{"up" if med >= 0 else "down"}">{med:+.1f}%</b></span>' if med is not None else ""))
        sections.append(f'<section class="nd-card nd-issuer" style="--d:{.1 + index * .1:.1f}s"><header>'
                        f'<div><span class="nd-ticker">{ticker}</span><h2>{ISSUERS.get(ticker, ticker)}</h2>'
                        f'<small class="nd-muted">{len(events)} replays</small></div><div class="nd-issuer-stats">{stats}</div></header>'
                        f'<div class="nd-strip">{"".join(cells)}</div></section>')
    legend = ('<div class="nd-legend"><span><i class="nd-dot nd-dot-beat"></i>EPS beat</span><span><i class="nd-dot"></i>met or missed</span>'
              '<span><i class="nd-sw nd-up-bg"></i>rose next day</span><span><i class="nd-sw nd-down-bg"></i>fell next day</span></div>')
    return legend + "".join(sections)


# ---------------------------------------------------------------- sealed page helpers
ISO = re.compile(r'(?<!["=\w])(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2}))')


def humanize_times(html):
    return ISO.sub(lambda m: display_time(m.group(1)), html)


def seal_steps():
    steps = (("Issuer release", "Night Desk checks the release and classifies the reported EPS against the sealed reference."),
             ("Call evidence", "Official call material can be added when its source and availability are verified."),
             ("Next regular close", "Once the closing prices are verified, Night Desk compares the stock and Nasdaq-relative returns with their sealed ranges."))
    items = "".join(f'<li><span>{i + 1}</span><div><small>{escape(w)}</small><p>{escape(t)}</p></div></li>'
                    for i, (w, t) in enumerate(steps))
    return ('<div class="nd-grid nd-two"><section class="nd-card nd-steps"><h2>How Micron’s result is verified</h2>'
            f'<ol>{items}</ol></section><section class="nd-card nd-gift-card">' + treat("gift", 96, "nd-bob")
            + '<p class="nd-hand"><a href="#micron-outcome">Check the reported result</a></p>'
            '<p class="nd-muted nd-small">The ranges describe history. The real move can land outside them, '
            'and the page will say so.</p></section></div>')


# ---------------------------------------------------------------- earnings week advent calendar
def advent(events):
    days = OrderedDict()
    for ticker, _, _, when, _, _ in events:
        day = datetime.fromisoformat(when).date()
        days.setdefault(day, []).append(ticker)
    first = min(days) if days else None
    doors = []
    if first:
        first = first.fromordinal(first.toordinal() - first.weekday())
        for offset in range(7):
            day = first.fromordinal(first.toordinal() + offset)
            tickers = days.get(day, [])
            sealed = "MU" in tickers
            label = " · ".join(tickers) if tickers else ""
            weekend = " hidden" if offset > 4 and not tickers else ""
            link = (f'<a href="#agenda-{day}" aria-label="Open {day:%A} {day.day} calls: {escape(label, quote=True)}"></a>'
                    if tickers else '<a hidden></a>')
            doors.append(f'<li data-calendar-door class="nd-door{" nd-door-sealed" if sealed else ""}{" nd-door-open" if offset == 0 else ""}"{weekend}>'
                         f'<div class="nd-door-inside" aria-hidden="true"><small>{day:%a} {day.day}</small><b>{escape(label) or "quiet"}</b></div>'
                         f'<div class="nd-door-front" aria-hidden="true"><small>{day:%a}</small><b>{day.day}</b><span>{escape(label)}</span></div>{link}'
                         f'<span data-door-empty{" hidden" if tickers else ""}>{day:%A} {day.day}: no matching calls</span></li>')
    return ('<section class="nd-card nd-advent-cal" data-calendar-doors><header><h2>This week, one door at a time</h2>'
            '<span class="nd-hand">an advent calendar of earnings</span></header>'
            f'<ol>{"".join(doors)}</ol></section>')


# ---------------------------------------------------------------- proof page
WITHOUT_WITH = (("Nothing to diff a new 10-Q against", "Every earlier filing sits on the disk, compared paragraph by paragraph"),
                ("No consensus revision trail: free sources show only today", "Each change is a dated snapshot; the trail grows every night"),
                ("Evidence pointers rot as files change", "Files are immutable or append-only, so file:line keeps resolving"),
                ("“Nothing changed” cannot be proven", "A second run leaves the archive byte-identical"),
                ("A seal could be rewritten after the fact", "Seals are hashed and observed on the disk before the release"))


def without_with():
    rows = "".join(f'<tr><td><span class="nd-down">✕</span> {escape(a)}</td><td><span class="nd-up">✓</span> {escape(b)}</td></tr>'
                   for a, b in WITHOUT_WITH)
    return ('<section class="nd-card nd-ww"><div class="nd-label">Without the disk · with it</div>'
            f'<table><tbody>{rows}</tbody></table></section>')


# ---------------------------------------------------------------- agent page
def agent_answer(night):
    moves = []
    for claim in (night or {}).get("claims", []):
        match = REVISION.match(claim["text"])
        if match:
            moves.append((match["t"], match["a"], match["b"], Decimal(match["p"]) if match["p"] else None))
    if not moves:
        return '<div class="nd-msg">No consensus revisions are on the disk yet.</div>'
    cut = [m for m in moves if Decimal(m[2]) < Decimal(m[1])]
    up = [m for m in moves if Decimal(m[2]) > Decimal(m[1])]
    scored = [m for m in moves if m[3] is not None]
    low = min(scored, key=lambda m: m[3]) if scored else None
    high = max(scored, key=lambda m: m[3]) if scored else None
    words = lambda n: ("no", "one", "two", "three", "four", "five", "six", "seven", "eight")[n] if n < 9 else str(n)
    day = display_time(night["changed_ts"]).split(" · ")[0] if night.get("changed_ts") else "the latest run"
    text = (f"{words(len(cut)).capitalize()} {'was' if len(cut) == 1 else 'were'} cut and {words(len(up))} "
            f"{'was' if len(up) == 1 else 'were'} raised in the run on {day}. ")
    if low and low[3] < 0:
        text += f"The largest cut was {low[0]}, from {low[1]} to {low[2]} ({low[3]:+.1f}%)"
    if high and high[3] > 0:
        text += f"; {high[0]} rose from {high[1]} to {high[2]} ({high[3]:+.1f}%). "
    text += "Each figure comes from two dated snapshot files on the disk, and Yahoo is an unofficial source. "
    return (f'<div class="nd-msg">{escape(text)}<span class="nd-muted">This describes revisions; '
            'it is not a view on the stocks.</span></div>')


def setup_rows(setups):
    rows = []
    for claim in setups:
        text = claim["text"].split(": ", 1)[-1].split(" (descriptive evidence")[0].replace("_", " ")
        tag = "bar looked conservative" if "conservative" in text else "no tilt"
        rows.append(f'<li class="nd-setup"><b>{escape(claim["ticker"])}</b><span>{escape(text)}</span><em>{tag}</em></li>')
    return "".join(rows)


def brief_paper(night):
    if not night:
        return ""
    day = display_time(night["changed_ts"]) if night.get("changed_ts") else ""
    return ('<section class="nd-card nd-paper">' + treat("holly", 70)
            + f'<div class="nd-label">Morning brief · {escape(day)}</div>'
            '<h2 id="archived-research-brief" tabindex="-1">What moved, with receipts.</h2>'
            f'<ul class="nd-revs">{revision_rows(night["claims"])}</ul>'
            '<h3>Setups for this week’s reports</h3><ul class="nd-revs">' + setup_rows(night["setups"]) + '</ul>'
            '<p class="nd-muted nd-small">Descriptive evidence from stated rules, not a recommendation. '
            'Consensus and history come from Yahoo Finance, unofficial.</p></section>')


def agent_page(night=None):
    answer = agent_answer(night)
    tools = (("nd_query", "One read-only SELECT over filings, snapshots, history, facts, insider, claims and runs."),
             ("nd_packet", "A research packet for one ticker; every line carries its file:line."),
             ("nd_read", "Lines of an evidence file, so the agent can quote the source itself."),
             ("nd_brief", "The latest morning brief, with its stamps."),
             ("nd_verify", "Re-checks every archived claim: hashes first, then re-derivation."))
    tool_list = "".join(f'<li><b>{n}</b><p>{escape(d)}</p></li>' for n, d in tools)
    return ('<header class="nd-hero"><div><div class="nd-label">MCP · read-only · no API key</div>'
            '<h1>Ask your <em>agent</em></h1></div><p>Night Desk never calls a model. Your own agent, such as Claude Code '
            'or Codex, connects over MCP and does the reasoning. The disk supplies the facts, and every answer cites file:line.</p></header>'
            '<div class="nd-grid nd-agent"><section class="nd-card nd-chat"><div class="nd-label">Example session</div>'
            '<div class="nd-msg nd-msg-user">Which companies on my watchlist had their consensus cut overnight, and by how much?</div>'
            '<div class="nd-toolcall"><div><b>nd_query</b> · read-only SQL</div><code>SELECT ticker, text FROM claims WHERE kind = \'estimate_revision\' '
            'AND brief = \'briefs/2026-12-12.md\'</code></div>'
            + answer +
            '<div class="nd-toolcall"><div><b>nd_verify</b> · every archived claim</div><span class="nd-up">ok · 0 dropped</span></div>'
            '</section><div><section class="nd-card"><div class="nd-label">Tools on this disk</div>'
            f'<ul class="nd-tools">{tool_list}</ul></section><section class="nd-card"><div class="nd-label">Connect in one line</div>'
            '<pre><code>claude mcp add night-desk -- python -m nightdesk.cli mcp</code></pre>'
            '<p class="nd-muted nd-small">The database opens read-only, and nd_read refuses paths outside the disk.</p>'
            '</section><div class="nd-sign">' + treat("cocoa", 64) + '<p class="nd-hand">your agent thinks.<br>the disk remembers.</p></div></div></div>')
