"""Build the sourced earnings calendar and browser-local watchlist views."""

from datetime import UTC, date, datetime
from html import escape
from itertools import groupby

from nightdesk.review_theme import display_time, document


# Times are the publisher-announced conference calls, in New York time.
EVENTS = (
    ("ORCL", "Oracle", "Q2 FY2027", "2026-12-14T17:00:00-05:00", "Results after market close",
     "https://investor.oracle.com/investor-news/news-details/2026/Oracle-Sets-the-Date-for-its-Second-Quarter-Fiscal-Year-2027-Earnings-Announcement/"),
    ("ACN", "Accenture", "Q1 FY2027", "2026-12-17T08:00:00-05:00", "Results before the call",
     "https://newsroom.accenture.com/news/2026/accenture-to-announce-first-quarter-fiscal-2027-results"),
    ("MU", "Micron Technology", "Q1 FY2027", "2026-12-17T16:30:00-05:00", "Historical EPS scenarios available",
     "https://investors.micron.com/news/press-release/2026/Micron-Technology-to-Report-Fiscal-First-Quarter-Results-on-December-17-2026/"),
    ("NKE", "Nike", "Q2 FY2027", "2026-12-17T17:00:00-05:00", "Results scheduled around 4:15 PM ET",
     "https://investors.nikeinc.com/investors/news-events-and-reports/investor-news/investor-news-details/2026/NIKE-Inc--Announces-Second-Quarter-Fiscal-2027-Earnings-and-Conference-Call/default.aspx"),
)

STYLE = """
.nd-review [hidden]{display:none!important}
.nd-workspace{margin-top:1.2rem}
.nd-workspace .nd-watch-panel{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.75rem;background:var(--card);margin-bottom:1.4rem}
.nd-watch-panel h2{font-size:1.7rem}
.nd-watch-panel form{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem}
.nd-watch-panel input{min-width:0;width:8rem;padding:.52rem;border:1px solid var(--line);border-radius:.45rem;background:#14110f;color:var(--paper);font:inherit}
.nd-workspace button{border:1px solid #61473e;border-radius:.55rem;padding:.48rem .72rem;font:inherit;cursor:pointer}
.nd-workspace button[aria-pressed=true]{background:var(--gold);color:var(--ink)}
.nd-workspace button:focus-visible,.nd-watch-panel input:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.nd-watch-list{display:flex;gap:.45rem;flex-wrap:wrap;width:100%}.nd-watch-list button{border-radius:2rem}
.nd-watch-feedback{flex-basis:100%;margin:0;font-size:.87rem;color:var(--muted)}
.nd-agenda-day{margin:1.4rem 0}.nd-agenda-day h2{font-size:2rem}
.nd-workspace .nd-agenda-event{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr) auto;align-items:center;gap:1rem;margin:.65rem 0;background:var(--card)}
.nd-agenda-event h3{margin:.25rem 0;font-size:1.75rem}
.nd-agenda-event small{display:block}.nd-agenda-actions{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem}
.nd-agenda-event details{grid-column:1/-1;border-top:1px solid var(--line);padding-top:.65rem}
.nd-agenda-event summary{cursor:pointer;color:var(--gold)}
.nd-workspace .nd-empty{border:1px dashed var(--line);border-radius:.7rem;padding:1rem}
@media(max-width:760px){.nd-workspace .nd-agenda-event{grid-template-columns:1fr}.nd-agenda-event details{grid-column:auto}}
"""

SCRIPT = """
<script>
const workspace = document.querySelector('.nd-workspace');
const storageKey = 'night-desk.watchlist.v1';
const panel = workspace.querySelector('[data-watch-panel]');
const form = panel.querySelector('form');
const filter = panel.querySelector('[data-filter-watch]');
const status = panel.querySelector('[role=status]');
const list = panel.querySelector('[data-watch-list]');
const rows = [...workspace.querySelectorAll('[data-watch-row]')];
const empty = workspace.querySelector('[data-watch-empty]');
const pattern = /^[A-Z][A-Z0-9.-]{0,11}$/;
let saved = new Set();
let canSave = true;
try {
  const parsed = JSON.parse(localStorage.getItem(storageKey) || '[]');
  if (Array.isArray(parsed)) saved = new Set(parsed.filter(value => typeof value === 'string' && pattern.test(value)));
} catch (error) { canSave = false; }
let watchOnly = new URL(location.href).searchParams.get('watch') === '1';

function render(message = '') {
  list.replaceChildren();
  for (const ticker of [...saved].sort()) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.watchToggle = ticker;
    button.setAttribute('aria-label', 'Unfollow ' + ticker);
    button.textContent = ticker + ' ×';
    list.append(button);
  }
  filter.setAttribute('aria-pressed', String(watchOnly));
  let visible = 0;
  for (const row of rows) {
    const ticker = row.dataset.watchRow;
    const following = saved.has(ticker);
    row.hidden = watchOnly && !following;
    if (!row.hidden) visible++;
    const toggle = row.querySelector('[data-watch-toggle]');
    toggle.setAttribute('aria-pressed', String(following));
    toggle.textContent = following ? 'Following ' + ticker : 'Follow ' + ticker;
  }
  for (const day of workspace.querySelectorAll('[data-agenda-day]')) {
    day.hidden = !day.querySelector('[data-watch-row]:not([hidden])');
  }
  empty.hidden = !watchOnly || visible > 0;
  status.textContent = [message, saved.size + ' followed', ...(canSave ? [] : ['Saved for this page only'])].filter(Boolean).join(' · ');
}

function change(ticker, following) {
  following ? saved.add(ticker) : saved.delete(ticker);
  try { localStorage.setItem(storageKey, JSON.stringify([...saved])); }
  catch (error) { canSave = false; }
  render(following ? 'Following ' + ticker : 'Unfollowed ' + ticker);
}
form.addEventListener('submit', event => {
  event.preventDefault();
  const input = form.querySelector('input');
  const ticker = input.value.trim().toUpperCase();
  if (!pattern.test(ticker)) { render('Enter a ticker such as MU or BRK.B'); input.focus(); return; }
  change(ticker, true);
  input.value = '';
  input.focus();
});
workspace.addEventListener('click', event => {
  const toggle = event.target.closest('[data-watch-toggle]');
  if (toggle) {
    const ticker = toggle.dataset.watchToggle;
    const removedFromList = list.contains(toggle);
    change(ticker, !saved.has(ticker));
    if (removedFromList || toggle.closest('[hidden]')) form.querySelector('input').focus();
  }
});
filter.addEventListener('click', () => {
  watchOnly = !watchOnly;
  const url = new URL(location.href);
  if (watchOnly) url.searchParams.set('watch', '1'); else url.searchParams.delete('watch');
  history.replaceState(null, '', url);
  render();
});
workspace.querySelector('[data-clear-filter]').addEventListener('click', () => { filter.click(); filter.focus(); });
panel.hidden = false;
for (const button of workspace.querySelectorAll('[data-watch-toggle]')) button.hidden = false;
render();
</script>
"""


def watch_controls():
    return (
        '<section class="nd-card nd-watch-panel" data-watch-panel hidden><div><h2>Your watchlist</h2>'
        '<small>Saved in this browser.</small></div><form><label for="watch-ticker">Ticker</label>'
        '<input id="watch-ticker" name="ticker" placeholder="e.g. MU" maxlength="12" required>'
        '<button type="submit">Follow ticker</button></form>'
        '<button type="button" data-filter-watch aria-pressed="false">Following only</button>'
        '<div class="nd-watch-list" data-watch-list></div><p class="nd-watch-feedback" role="status"></p></section>'
    )


def event_card(event, micron_reference):
    ticker, name, quarter, when, note, url = event
    day = datetime.fromisoformat(when).date()
    extra = ""
    if ticker == "MU" and micron_reference:
        extra = (f'<p>Sealed adjusted EPS reference: <strong>${escape(micron_reference)}</strong> per share. '
                 '<a href="sealed.html">Open the historical return range and its evidence</a>.</p>')
    return (
        f'<article class="nd-card nd-agenda-event" data-watch-row="{ticker}">'
        f'<div><div class="nd-label">{ticker} · {quarter}</div><h3>{name}</h3></div>'
        f'<div><time datetime="{when}">{display_time(when)}</time><small>{note}</small></div>'
        f'<div class="nd-agenda-actions"><button type="button" data-watch-toggle="{ticker}" hidden>Follow {ticker}</button>'
        f'<a class="nd-stamp" href="calendar-{ticker.lower()}-{day.isoformat()}.ics" download>Add to calendar</a></div>'
        f'<details><summary>Release details</summary><p>Publisher-confirmed earnings call. '
        f'<a href="{escape(url)}">Open the company announcement</a>.</p>{extra}</details></article>'
    )


def write_workspaces(root, report, *, micron_reference=None, festive=False, night=None):
    from scripts import review_polish as P
    def save_page(filename, title, label, body):
        empty = ('<div class="nd-empty" data-watch-empty hidden><p>No entries for your watchlist in this view.</p>'
                 '<button type="button" data-clear-filter>Show all</button></div>')
        content = (f'<header class="nd-hero"><div><div class="nd-label">{label}</div><h1>{title}</h1></div></header>'
                   f'<div class="nd-workspace">{watch_controls()}{body}{empty}</div>')
        page = document(title, content, filename, festive=festive, script=SCRIPT + P.DRAWER)
        (root / filename).write_text(page.replace("</style>", STYLE + "</style>", 1), encoding="utf-8")

    for ticker, name, _, when, _, url in EVENTS:
        start = datetime.fromisoformat(when)
        utc = start.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        filename = f"calendar-{ticker.lower()}-{start.date().isoformat()}.ics"
        lines = [
            "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Night Desk//Earnings Calendar//EN",
            "BEGIN:VEVENT", f"UID:{ticker}-{start.date()}@night-desk",
            "DTSTAMP:20261213T000000Z", f"DTSTART:{utc}",
            f"SUMMARY:{name} earnings call", f"URL:{url}", "END:VEVENT", "END:VCALENDAR", "",
        ]
        # The calendar format folds long UTF-8 content lines at 75 octets.
        folded = ["\r\n ".join([line[:75], *(line[i:i+74] for i in range(75, len(line), 74))]) for line in lines]
        (root / filename).write_bytes("\r\n".join(folded).encode("ascii"))

    days = []
    for day, entries in groupby(EVENTS, key=lambda event: date.fromisoformat(event[3][:10])):
        days.append(f'<div class="nd-agenda-day" data-agenda-day><h2>{day:%A %b} {day.day}</h2>'
                    + "".join(event_card(entry, micron_reference) for entry in entries) + "</div>")
    save_page("earnings-week.html", "Earnings week", "December 14–18, 2026 · Eastern time",
              P.advent(EVENTS)
              + '<p class="nd-muted">Selected company-confirmed earnings calls. Follow a ticker to make this your agenda.</p>'
              + "".join(days))

    brief = '<p class="nd-muted">This bundle has no verified night shift receipt.</p>'
    if report:
        cutoff = date.fromisoformat(report["cutoff"])
        changes = report["changes"]
        exhibits = report["verified_exhibits"]
        change_label = "verified change" if changes == 1 else "verified changes"
        exhibit_label = "exhibit" if exhibits == 1 else "exhibits"
        brief = (
            '<p class="nd-muted">Latest verified EDGAR run included in this bundle.</p>'
            '<article class="nd-card nd-agenda-event" data-watch-row="NVDA"><div>'
            '<div class="nd-label">NVDA · SEC filing</div><h3>NVIDIA</h3></div>'
            f'<div><time datetime="{cutoff.isoformat()}">{cutoff:%a %b} {cutoff.day}</time>'
            f'<small>{changes} {change_label} · {exhibits} {exhibit_label}</small></div>'
            '<div class="nd-agenda-actions"><button type="button" data-watch-toggle="NVDA" hidden>Follow NVDA</button>'
            '<a class="nd-stamp" href="earnings.html#call">Open replay</a></div>'
            '<details><summary>Evidence from the run</summary><p><a href="sec-night-shift-receipt.json">Open run receipt</a> · '
            '<a href="proof.html">Proof on Archil</a></p></details></article>'
        )
    save_page("morning-brief.html", "Morning brief", "Verified overnight research",
              P.brief_paper(night) + (brief if report or not night else "") + '<p><a href="earnings-week.html?watch=1">See upcoming calls for your watchlist</a></p>')
