"""Build the sourced earnings calendar and browser-local watchlist views."""

import json
from base64 import b64encode
from hashlib import sha256
from datetime import UTC, date, datetime, timedelta
from html import escape
from itertools import groupby
from pathlib import Path
from re import fullmatch
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from nightdesk.review_theme import display_time, document
from scripts.refresh_earnings_calendar import DISCOVERY_INDEXES, ISSUER_HOSTS
from scripts.review_nightly import FRESHNESS_SCRIPT, coverage_gaps


CALENDAR = Path(__file__).resolve().parents[1] / "examples/earnings-calendar.json"


def load_calendar(path=CALENDAR):
    feed = json.loads(path.read_bytes())
    calendar_events(feed)
    return feed


DISCOVERY_LABELS = {
    "index_checked": "Announcement links reviewed",
    "no_parseable_links": "No scheduling announcement links found",
    "index_unavailable": "Issuer index unavailable",
}


def calendar_discovery(feed):
    if "discovery" not in feed:
        return ""
    report = feed["discovery"]
    checked = report["checked_at"]
    if datetime.fromisoformat(checked).utcoffset() is None:
        raise ValueError("Calendar discovery time requires a timezone")
    issuers = {event["ticker"]: event["issuer"] for event in feed["events"]}
    seen = set()
    rows = []
    for source in report["issuers"]:
        ticker, status = source["ticker"], source["status"]
        if ticker not in issuers or ticker in seen or status not in DISCOVERY_LABELS:
            raise ValueError("Invalid or duplicate calendar discovery source")
        seen.add(ticker)
        index_url = source.get("index_url", DISCOVERY_INDEXES.get(ticker))
        link = ""
        if index_url:
            url = urlsplit(index_url)
            if url.scheme != "https" or url.netloc != ISSUER_HOSTS.get(ticker):
                raise ValueError("Invalid calendar discovery index URL")
            link = (f' · <a aria-label="Open {escape(issuers[ticker], quote=True)} announcement index" '
                    f'href="{escape(index_url, quote=True)}">Open index</a>')
        rows.append(f'<li><strong>{escape(ticker)}</strong> · {DISCOVERY_LABELS[status]}{link}</li>')
    if not rows:
        return ""
    return (
        '<details class="nd-card"><summary>Coverage of new call discovery</summary>'
        f'<p>Issuer indexes checked <time datetime="{escape(checked)}">{display_time(checked)}</time>. '
        'Known calls are confirmed separately against their announcements.</p>'
        f'<ul>{"".join(rows)}</ul></details>'
    )


def calendar_events(feed):
    if feed["schema"] != 1 or feed["timezone"] != "America/New_York":
        raise ValueError("Unsupported earnings calendar schema or timezone")
    seen = set()
    events = []
    zone = ZoneInfo(feed["timezone"])
    for row in feed["events"]:
        ticker, issuer, period, when, note, url = (
            row[key] for key in ("ticker", "issuer", "period", "call_at", "release_note", "source_url")
        )
        call = datetime.fromisoformat(when)
        source = urlsplit(url)
        identity = ticker, period
        if (not fullmatch(r"[A-Z][A-Z0-9.\-]{0,11}", ticker)
                or not fullmatch(r"Q[1-4] FY[0-9]{4}", period) or not issuer.strip()
                or call.utcoffset() is None or call.astimezone(zone).isoformat() != call.isoformat()
                or source.scheme != "https" or not source.hostname or source.username
                or identity in seen
                or row.get("release_window", "") not in {"", "before-call", "before-open", "after-close"}):
            raise ValueError(f"Invalid or duplicate earnings call for {identity}")
        for date_field in ("checked_at", "last_failed_check_at"):
            if date_field in row and datetime.fromisoformat(row[date_field]).utcoffset() is None:
                raise ValueError(f"Invalid calendar source check time for {identity}")
        seen.add(identity)
        events.append((ticker, issuer, period, when, note, url))
    return sorted(events, key=lambda event: event[3])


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
.nd-desk-start{display:flex;flex-wrap:wrap;gap:.45rem}.nd-desk-start button{min-height:44px}
.nd-workspace .nd-daily-actions{display:flex;flex-wrap:wrap;gap:.5rem;margin:.8rem 0}
.nd-workspace .nd-daily-actions a{min-height:44px;display:inline-flex;align-items:center}
.nd-watch-list{display:flex;gap:.45rem;flex-wrap:wrap;width:100%}.nd-watch-list button{border-radius:2rem}
.nd-watch-panel [data-watch-backup]{width:100%}.nd-watch-panel [data-watch-backup] input{width:min(100%,16rem)}
.nd-watch-feedback{flex-basis:100%;margin:0;font-size:.87rem;color:var(--muted)}
.nd-workspace [data-week-nav]{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,9rem),1fr));gap:.5rem;margin-bottom:.9rem}
.nd-workspace [data-week-nav] a{display:grid;align-content:center;min-height:44px;padding:.45rem .65rem;border:1px solid var(--line);border-radius:.55rem;background:var(--card);text-decoration:none;line-height:1.25}
.nd-workspace [data-week-nav] a:hover{border-color:var(--gold)}
.nd-workspace [data-week-nav] time{font-size:.82rem;color:var(--muted)}
.nd-workspace [data-week-jump]{display:flex;flex-wrap:wrap;align-items:end;gap:.65rem 1rem}
.nd-workspace [data-week-jump] label{display:grid;gap:.3rem;min-width:0;font-size:.9rem}
.nd-workspace [data-week-jump] :is(input[type=date],select,button){box-sizing:border-box;min-height:44px;max-width:100%;padding:.42rem .6rem;border:1px solid #61473e;border-radius:.55rem;background:var(--card);color:var(--paper);font:inherit;color-scheme:dark}
.nd-workspace [data-week-jump] label:has([data-device-times]){display:flex;align-items:center;min-height:44px;gap:.5rem}
.nd-workspace [data-week-jump] input[type=checkbox]{width:1rem;height:1rem;accent-color:var(--gold)}
.nd-workspace [data-week-nav] a:focus-visible,.nd-workspace [data-week-jump] :is(input,select):focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.nd-workspace .nd-week-results{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.25rem .75rem;margin:.9rem 0 1rem}
.nd-workspace .nd-week-results p{margin:0}
.nd-workspace [data-jump-calls]{display:inline-flex;align-items:center;min-height:44px}
.nd-workspace [data-export-agenda]{min-height:44px}
.nd-agenda-day{margin:1.4rem 0}.nd-agenda-day h2{font-size:2rem}
.nd-agenda-day h2[id]{scroll-margin-top:8rem}
.nd-workspace [data-evidence-heading],.nd-workspace :is(#nightly-filings,#historical-eps){scroll-margin-top:8rem}
.nd-workspace [data-visit-links] a{display:inline-flex;align-items:center;min-height:44px}
.nd-workspace .nd-agenda-event{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr) auto;align-items:center;gap:1rem;margin:.65rem 0;background:var(--card)}
.nd-agenda-event h3{margin:.25rem 0;font-size:1.75rem}
.nd-agenda-event small{display:block}.nd-agenda-actions{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem}
.nd-agenda-event details{grid-column:1/-1;border-top:1px solid var(--line);padding-top:.65rem}
.nd-agenda-event summary{cursor:pointer;color:var(--gold)}
.nd-workspace .nd-empty{border:1px dashed var(--line);border-radius:.7rem;padding:1rem}
@media(max-width:760px){.nd-workspace .nd-agenda-event{grid-template-columns:1fr}.nd-agenda-event details{grid-column:auto}}
"""

WORKSPACE_SCRIPT = """
const workspace = document.querySelector('.nd-workspace');
const storageKey = 'night-desk.watchlist.v2';
const legacyKey = 'night-desk.watchlist.v1';
const panel = workspace.querySelector('[data-watch-panel]');
const form = panel.querySelector('form');
const filter = panel.querySelector('[data-filter-watch]');
const status = panel.querySelector('[role=status]');
const list = panel.querySelector('[data-watch-list]');
const rows = [...workspace.querySelectorAll('[data-watch-row]')];
const empty = workspace.querySelector('[data-watch-empty]');
const pattern = /^[A-Z][A-Z0-9.-]{0,11}$/;
const readKey = 'night-desk.read-observations.v1';
let readObservations = new Set();
function loadReadObservations() {
  try {
    const stored = JSON.parse(localStorage.getItem(readKey) || '[]');
    if (Array.isArray(stored)) readObservations = new Set(stored);
  } catch {}
}
loadReadObservations();
let saved = new Set();
let canSave = true;
let savedForTab = false;
function loadPreferences() {
  try {
    const temporary = JSON.parse(sessionStorage.getItem(storageKey) || 'null');
    if (temporary?.version === 2 && Array.isArray(temporary.tickers)) {
      saved = new Set(temporary.tickers.filter(value => typeof value === 'string' && pattern.test(value)));
      canSave = false;
      savedForTab = true;
      return;
    }
  } catch {}
  savedForTab = false;
  try {
    const raw = localStorage.getItem(storageKey);
    const legacy = localStorage.getItem(legacyKey);
    let parsed;
    try { parsed = JSON.parse(raw || 'null'); } catch { parsed = null; }
    let tickers = parsed?.version === 2 ? parsed.tickers : undefined;
    if (!Array.isArray(tickers)) {
      try { tickers = JSON.parse(legacy || '[]'); } catch { tickers = []; }
    }
    saved = new Set(Array.isArray(tickers) ? tickers.filter(value =>
      typeof value === 'string' && pattern.test(value)) : []);
    canSave = true;
  } catch { canSave = false; }
}
loadPreferences();
const weekNav = workspace.querySelector('[data-week-nav]');
const weekStatus = workspace.querySelector('[data-week-status]');
const jumpCalls = workspace.querySelector('[data-jump-calls]');
const exportAgenda = workspace.querySelector('[data-export-agenda]');
const exportAgendaStatus = workspace.querySelector('[data-export-agenda-status]');
const dateJump = workspace.querySelector('[data-week-jump]');
const deviceTimes = workspace.querySelector('[data-device-times]');
const releaseWindow = workspace.querySelector('[data-release-window-filter]');
const calendarQuery = new URL(location.href).searchParams;
const deviceZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const deviceFormatter = new Intl.DateTimeFormat('en-US', {
  weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short'
});
const agenda = workspace.querySelector('[data-agenda]');
const easternDays = [...workspace.querySelectorAll('[data-agenda-day]')];
const easternGroups = easternDays.map(day => [day, [...day.querySelectorAll('[data-watch-row]')]]);
const localDate = new Intl.DateTimeFormat('sv-SE', {timeZone: deviceZone});
const dayHeading = new Intl.DateTimeFormat('en-US', {
  timeZone: deviceZone, weekday: 'long', month: 'short', day: 'numeric'
});
let usingDeviceDays = false;
function groupAgenda() {
  const useDevice = Boolean(deviceTimes?.checked);
  if (!agenda || useDevice === usingDeviceDays) return;
  usingDeviceDays = useDevice;
  if (!useDevice) {
    for (const [day, events] of easternGroups) day.append(...events);
    agenda.replaceChildren(...easternDays);
    return;
  }
  const groups = new Map();
  for (const row of rows) {
    const call = new Date(row.querySelector('time').dateTime);
    const key = localDate.format(call);
    let day = groups.get(key);
    if (!day) {
      day = document.createElement('div');
      day.className = 'nd-agenda-day';
      day.dataset.agendaDay = '';
      day.dataset.agendaDate = key;
      day.dataset.week = monday(key);
      const heading = document.createElement('h2');
      heading.id = 'agenda-' + key;
      heading.tabIndex = -1;
      heading.textContent = dayHeading.format(call);
      day.append(heading);
      groups.set(key, day);
    }
    day.append(row);
  }
  agenda.replaceChildren(...groups.values());
}
const dayMs = 86400000;
function monday(day) {
  const date = new Date(day + 'T00:00:00Z');
  if (!Number.isFinite(date.valueOf()) || date.toISOString().slice(0, 10) !== day) return '';
  date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7);
  return date.toISOString().slice(0, 10);
}
function shiftWeek(day, offset) {
  return new Date(Date.parse(day) + offset * 7 * dayMs).toISOString().slice(0, 10);
}
const archiveWeek = weekNav?.dataset.archiveWeek;
const easternDate = new Intl.DateTimeFormat('sv-SE', {timeZone: 'America/New_York'});
function currentWeek() {
  const formatter = deviceTimes?.checked ? localDate : easternDate;
  return monday(formatter.format(new Date()));
}
function latestArchivedWeek(useDevice) {
  return useDevice && rows.length
    ? monday(localDate.format(new Date(rows.at(-1).querySelector('time').dateTime)))
    : archiveWeek;
}
const selectedWeek = monday(calendarQuery.get('week') || '');
const startsInDeviceTime = calendarQuery.get('device-time') === '1';
if (deviceTimes) deviceTimes.checked = startsInDeviceTime;
let week = selectedWeek || latestArchivedWeek(startsInDeviceTime) || currentWeek();
if (dateJump) {
  dateJump.hidden = false;
  dateJump.elements.date.value = week;
  const savedWindow = calendarQuery.get('release');
  releaseWindow.value = [...releaseWindow.options].some(option => option.value === savedWindow) ? savedWindow : '';
  releaseWindow.addEventListener('change', () => { saveFilters(); render(); });
  dateJump.addEventListener('submit', event => {
    event.preventDefault();
    const nextWeek = monday(dateJump.elements.date.value);
    if (!nextWeek) return;
    const url = new URL(location.href);
    url.searchParams.set('week', nextWeek);
    url.hash = 'calendar-week-status';
    location.assign(url);
  });
  deviceTimes.addEventListener('change', () => {
    const url = new URL(location.href);
    if (deviceTimes.checked) url.searchParams.set('device-time', '1');
    else url.searchParams.delete('device-time');
    history.replaceState(null, '', url);
    render();
  });
}
const desk = workspace.querySelector('[data-personal-desk]');
const undo = panel.querySelector('[data-watch-undo]');
let lastRemoved;
const briefFilters = workspace.querySelector('[data-brief-filters]');
const typeChoice = briefFilters?.querySelector('[data-observation-type]');
const researchPrefKey = 'night-desk.brief-research-type.v1';
function preferredResearchType() {
  try { return localStorage.getItem(researchPrefKey); }
  catch { return null; }
}
const unreadOnly = briefFilters?.querySelector('[data-unread-only]');
const undoRead = briefFilters?.querySelector('[data-undo-read]');
let lastReadChange;
function setObservationRead(key, read) {
  if (read) readObservations.add(key); else readObservations.delete(key);
  let message = read ? 'Marked read' : 'Marked unread';
  try { localStorage.setItem(readKey, JSON.stringify([...readObservations])); }
  catch { message += ' for this page only'; }
  render(message);
}
function readFilters() {
  const query = new URL(location.href).searchParams;
  if (typeChoice) {
    const type = query.get('research') ?? preferredResearchType();
    typeChoice.value = ['filing', 'eps'].includes(type) ? type : '';
    unreadOnly.checked = query.get('unread') === '1';
  }
  return query.get('watch') === '1';
}
let watchOnly = readFilters();
function saveFilters() {
  const url = new URL(location.href);
  if (watchOnly) url.searchParams.set('watch', '1'); else url.searchParams.delete('watch');
  if (typeChoice) url.searchParams.set('research', typeChoice.value || 'all');
  if (unreadOnly?.checked) url.searchParams.set('unread', '1'); else url.searchParams.delete('unread');
  if (releaseWindow?.value) url.searchParams.set('release', releaseWindow.value);
  else url.searchParams.delete('release');
  history.replaceState(null, '', url);
}

const visitPanel = workspace.querySelector('[data-brief-visit]');
const visitKey = 'night-desk.brief-visit.v1';
const visitBaselineKey = 'night-desk.brief-visit-tab.v1';
const completeBriefTime = visitPanel?.dataset.briefAsOf;
function lastSeenBrief() {
  try { return JSON.parse(localStorage.getItem(visitKey) || 'null'); }
  catch { return null; }
}
function seenNewerBrief(seen) {
  const legacyTime = typeof seen?.id === 'string' ? seen.id.split(':').slice(2).join(':') : '';
  return Date.parse(seen?.asOf || legacyTime) > Date.parse(completeBriefTime);
}
let previousBrief = null;
if (visitPanel?.dataset.briefRun) {
  const versions = [...workspace.querySelectorAll('#nightly-filings [data-observation]')]
    .map(row => row.dataset.observation);
  const current = {id: visitPanel.dataset.briefRun, asOf: completeBriefTime, versions};
  const local = lastSeenBrief();
  if (!seenNewerBrief(local)) {
    previousBrief = local;
    try {
      const tab = JSON.parse(sessionStorage.getItem(visitBaselineKey) || 'null');
      if (tab?.current === current.id) previousBrief = tab.previous;
      sessionStorage.setItem(visitBaselineKey, JSON.stringify({current: current.id, previous: previousBrief}));
    } catch {}
    try { localStorage.setItem(visitKey, JSON.stringify(current)); } catch {}
  }
}
const epsVisit = workspace.querySelector('[data-eps-visit]');
const epsRows = rows.filter(row => row.dataset.observationKind === 'eps');
let priorEpsVersions = null;
if (epsVisit && epsRows.length) {
  const latest = epsRows.map(row => row.dataset.observation).sort();
  const key = 'night-desk.brief-eps-visit.v1';
  const signature = latest.join(':');
  try { priorEpsVersions = JSON.parse(localStorage.getItem(key) || 'null'); } catch {}
  try {
    const tab = JSON.parse(sessionStorage.getItem(key) || 'null');
    if (tab?.current === signature) priorEpsVersions = tab.previous;
    sessionStorage.setItem(key, JSON.stringify({current: signature, previous: priorEpsVersions}));
  } catch {}
  try { localStorage.setItem(key, JSON.stringify(latest)); } catch {}
}
function renderObservationLinks(panel, changes, type) {
  const list = panel.querySelector('[data-visit-links]');
  list.replaceChildren();
  list.hidden = !changes.length;
  const url = new URL(location.href);
  url.searchParams.set('research', type);
  url.searchParams.delete('unread');
  const add = (id, label) => {
    const item = document.createElement('li');
    const link = document.createElement('a');
    url.hash = id;
    link.href = url.href;
    link.textContent = label;
    item.append(link);
    list.append(item);
  };
  for (const row of changes.slice(0, 3)) {
    const heading = row.querySelector('[data-evidence-heading]');
    add(heading.id, row.querySelector('.nd-label').textContent + ' · ' + heading.textContent);
  }
  if (changes.length > 3) {
    if (type === 'eps') add('historical-eps', 'See all historical EPS observations');
    else add('nightly-filings', 'See all filings in the brief');
  }
}
function renderEpsVisit() {
  if (!epsVisit) return;
  const status = epsVisit.querySelector('[data-eps-visit-status]');
  if (!Array.isArray(priorEpsVersions)) {
    status.textContent = 'This device has no earlier EPS evidence snapshot to compare.';
    renderObservationLinks(epsVisit, [], 'eps');
    return;
  }
  const seen = new Set(priorEpsVersions);
  const changes = epsRows.filter(row => !seen.has(row.dataset.observation)
    && (!watchOnly || saved.has(row.dataset.watchRow)));
  const scope = watchOnly ? ' for followed companies' : '';
  status.textContent = changes.length
    ? changes.length + (changes.length === 1 ? ' new or updated EPS observation' : ' new or updated EPS observations')
      + scope + ' since your previous visit. ' + [...new Set(changes.map(row => row.dataset.watchRow))].join(', ') + '.'
    : 'No new or updated EPS observations' + scope + ' since your previous visit.';
  renderObservationLinks(epsVisit, changes, 'eps');
}
function renderBriefVisit() {
  if (!visitPanel?.dataset.briefRun) return;
  const status = visitPanel.querySelector('[data-brief-visit-summary]');
  if (seenNewerBrief(lastSeenBrief())) {
    status.textContent = 'You already opened a newer complete brief on this device.';
    renderObservationLinks(visitPanel, [], 'filing');
    return;
  }
  const seen = new Set(Array.isArray(previousBrief?.versions) ? previousBrief.versions : []);
  const changes = [...workspace.querySelectorAll('#nightly-filings [data-observation]')].filter(row =>
    !seen.has(row.dataset.observation) && (!watchOnly || saved.has(row.dataset.watchRow)));
  const count = changes.length;
  const label = count === 1 ? '1 filing' : count + ' filings';
  const scope = watchOnly ? ' for followed companies' : '';
  status.textContent = previousBrief
    ? label + scope + (count === 1 ? ' is' : ' are') + ' new in the latest complete brief compared with your previous visit.'
    : label + scope + ' in the latest complete brief. This device has no earlier visit to compare.';
  renderObservationLinks(visitPanel, changes, 'filing');
}
function renderDesk() {
  if (!desk) return;
  const entries = desk.querySelector('[data-desk-entries]');
  const summary = desk.querySelector('[data-desk-summary]');
  entries.replaceChildren();
  const calls = [...desk.querySelectorAll('template[data-call]')]
    .filter(call => Date.parse(call.dataset.call) >= Date.now());
  const daily = desk.querySelector('[data-daily-actions]');
  if (daily) {
    const briefLink = daily.querySelector('[data-daily-brief]');
    const calendarLink = daily.querySelector('[data-daily-calendar]');
    briefLink.href = saved.size ? 'morning-brief.html?watch=1' : 'morning-brief.html';
    briefLink.textContent = saved.size ? 'Open my Morning Brief' : 'Open Morning Brief';
    const nextCall = calls.find(call => saved.has(call.dataset.ticker));
    const query = new URLSearchParams();
    if (saved.size) query.set('watch', '1');
    if (nextCall) query.set('week', monday(easternDate.format(new Date(nextCall.dataset.call))));
    calendarLink.href = 'earnings-week.html' + (query.size ? '?' + query : '');
    calendarLink.textContent = saved.size ? 'Open my earnings calendar' : 'Open Earnings Week';
  }
  const starters = desk.querySelector('[data-desk-starters]');
  if (starters) {
    starters.replaceChildren();
    if (!saved.size) {
      const suggestions = new Map();
      for (const call of calls) {
        if (!call.hasAttribute('data-retained') && !suggestions.has(call.dataset.ticker)) {
          suggestions.set(call.dataset.ticker, call.dataset.issuer);
        }
      }
      for (const [ticker, issuer] of [...suggestions].slice(0, 4)) {
        const button = document.createElement('button');
        button.type = 'button';
        button.dataset.watchToggle = ticker;
        button.textContent = 'Follow ' + issuer;
        starters.append(button);
      }
    }
    starters.hidden = starters.childElementCount === 0;
  }
  const agenda = desk.querySelector('[data-desk-upcoming]');
  if (agenda) {
    const list = agenda.querySelector('ul');
    list.replaceChildren();
    const selected = calls.filter(call => !saved.size || saved.has(call.dataset.ticker)).slice(0, 3);
    agenda.querySelector('[data-upcoming-status]').textContent = selected.length
      ? (saved.size ? 'Upcoming calls for followed companies.' : 'Next calls in the feed.')
      : (saved.size ? 'No upcoming calls confirmed for followed companies in this feed.' : 'No upcoming calls confirmed in this feed.');
    for (const call of selected) {
      const entry = document.createElement('li');
      entry.append(call.dataset.ticker, call.content.cloneNode(true));
      if (!saved.size) {
        const link = entry.querySelector('a');
        const url = new URL(link.href);
        url.searchParams.delete('watch');
        link.href = url;
      }
      list.append(entry);
    }
  }
  if (!saved.size) {
    summary.textContent = 'Follow companies to see their verified filings and confirmed calls here.';
    return;
  }
  const upcoming = new Map();
  for (const call of calls) {
    if (saved.has(call.dataset.ticker) && !upcoming.has(call.dataset.ticker)) {
      upcoming.set(call.dataset.ticker, call);
    }
  }
  const listedCalls = new Set([...desk.querySelectorAll('template[data-call]')].map(row => row.dataset.ticker));
  const archivedEps = new Set([...desk.querySelectorAll('template[data-desk-eps]')].map(row => row.dataset.ticker));
  const briefFilings = new Set([...desk.querySelectorAll('template[data-desk-filing]')].map(row => row.dataset.ticker));
  const unread = new Map();
  for (const change of desk.querySelectorAll('template[data-desk-filing]')) {
    const ticker = change.dataset.ticker;
    if (!saved.has(ticker) || readObservations.has(change.dataset.deskFiling)) continue;
    if (!unread.has(ticker)) unread.set(ticker, []);
    unread.get(ticker).push(change);
  }
  const unreadCount = [...unread.values()].reduce((count, items) => count + items.length, 0);
  summary.textContent = saved.size + ' followed · ' + unreadCount + ' unread filings in this brief · '
    + upcoming.size + ' with an upcoming call in this feed';
  const ordered = new Set([...unread.keys(), ...upcoming.keys(), ...[...saved].sort()]);
  for (const ticker of ordered) {
    const item = document.createElement('li');
    const heading = document.createElement('strong');
    heading.textContent = ticker;
    item.append(heading);
    const reasons = [];
    const changes = unread.get(ticker);
    if (changes?.length) {
      const filing = document.createElement('a');
      filing.href = 'morning-brief.html?watch=1&research=filing&unread=1#nightly-filings';
      filing.textContent = changes.length + (changes.length === 1 ? ' unread SEC filing' : ' unread SEC filings');
      item.append(' · ', filing);
      reasons.push('New to you in the latest complete published brief.');
    }
    const call = upcoming.get(ticker);
    if (call) {
      item.append(call.content.cloneNode(true));
      reasons.push(call.hasAttribute('data-retained') ? 'The latest source check could not reconfirm the call time.'
        : 'The company confirmed an upcoming call.');
    }
    if (!reasons.length) {
      item.append(' · No unread filings or upcoming calls in the available evidence.');
      reasons.push('You follow this ticker. Other activity may be outside this review’s coverage.');
    }
    const explanation = document.createElement('details');
    const question = document.createElement('summary');
    question.textContent = 'Why this is here';
    const detail = document.createElement('p');
    detail.textContent = reasons.join(' ');
    const coverage = document.createElement('ul');
    const calendarStatus = call ? (call.hasAttribute('data-retained') ? 'Last known call time' : 'Confirmed upcoming call') : listedCalls.has(ticker)
      ? 'Archived call only' : 'No company announcement in this feed';
    const epsStatus = archivedEps.has(ticker) ? 'Verified EPS observations available' : 'No verified EPS observation in this archive';
    const filingStatus = !desk.hasAttribute('data-has-filing-brief') ? 'No promoted filing brief in this review'
      : briefFilings.has(ticker) ? 'Verified filings listed in the latest complete brief'
      : 'No individual filing listed in the latest complete brief';
    for (const status of ['Calendar · ' + calendarStatus, 'Historical research · ' + epsStatus, 'SEC filings · ' + filingStatus]) {
      const line = document.createElement('li');
      line.textContent = status;
      coverage.append(line);
    }
    explanation.append(question, detail, coverage);
    item.append(explanation);
    entries.append(item);
  }
}

const doors = [...workspace.querySelectorAll('[data-calendar-door]')];
const doorDate = new Intl.DateTimeFormat('en-US', {weekday: 'long', day: 'numeric', month: 'short', timeZone: 'UTC'});
function renderCalendarDoors(days) {
  if (!doors.length) return;
  const visibleDays = new Map(days.filter(day => !day.hidden).map(day => [day.dataset.agendaDate, day]));
  doors.forEach((door, index) => {
    const date = new Date(Date.parse(week) + index * dayMs);
    const key = date.toISOString().slice(0, 10);
    const day = visibleDays.get(key);
    const events = day?.querySelectorAll('[data-watch-row]:not([hidden])') ?? [];
    const tickers = [...new Set(Array.from(events, row => row.dataset.watchRow))];
    const detail = tickers.join(' · ');
    const weekday = date.toLocaleDateString('en-US', {weekday: 'short', timeZone: 'UTC'});
    door.hidden = index >= 5 && !tickers.length;
    door.classList.toggle('nd-door-sealed', tickers.includes('MU'));
    door.querySelector('.nd-door-front small').textContent = weekday;
    door.querySelector('.nd-door-front b').textContent = date.getUTCDate();
    door.querySelector('.nd-door-front span').textContent = detail;
    door.querySelector('.nd-door-inside small').textContent = weekday + ' ' + date.getUTCDate();
    door.querySelector('.nd-door-inside b').textContent = detail || 'quiet';
    const link = door.querySelector('a');
    link.hidden = !day;
    if (day) {
      link.href = '#agenda-' + key;
      link.setAttribute('aria-label', 'Open ' + doorDate.format(date) + ' calls: ' + detail);
    } else {
      link.removeAttribute('href');
    }
    const emptyDay = door.querySelector('[data-door-empty]');
    emptyDay.hidden = Boolean(day);
    emptyDay.textContent = doorDate.format(date) + ': no matching calls';
  });
}

function matchingCalendarFiles() {
  return [...workspace.querySelectorAll('[data-agenda] [data-watch-row]:not([hidden]) [data-calendar-file]')];
}
exportAgenda?.addEventListener('click', async () => {
  if (exportAgenda.hasAttribute('aria-busy')) return;
  const matching = matchingCalendarFiles();
  if (!matching.length) return;
  const selectedWeek = week;
  exportAgenda.setAttribute('aria-busy', 'true');
  exportAgendaStatus.textContent = 'Preparing calendar file…';
  try {
    const entries = await Promise.all(matching.map(async link => {
      const response = await fetch(link.href, {
        credentials: 'same-origin', redirect: 'error', integrity: link.dataset.calendarFile,
      });
      if (!response.ok) throw new Error('Calendar event unavailable');
      const invite = await response.text();
      const block = invite.match(/\\r\\n(BEGIN:VEVENT\\r\\n[\\s\\S]*?\\r\\nEND:VEVENT)\\r\\nEND:VCALENDAR\\r\\n$/);
      if (!block) throw new Error('Incomplete calendar event');
      return block[1];
    }));
    const calendar = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Night Desk//Earnings Calendar//EN',
      ...entries, 'END:VCALENDAR', ''].join('\\r\\n');
    const url = URL.createObjectURL(new Blob([calendar], {type: 'text/calendar;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'night-desk-earnings-' + selectedWeek + '.ics';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    exportAgendaStatus.textContent = 'Calendar file prepared with ' + entries.length +
      (entries.length === 1 ? ' call.' : ' calls.');
  } catch {
    exportAgendaStatus.textContent = 'The calendar file could not be prepared. Try again or download calls individually.';
  } finally {
    exportAgenda.removeAttribute('aria-busy');
    exportAgenda.disabled = !matchingCalendarFiles().length;
  }
});

function render(message = '') {
  groupAgenda();
  list.replaceChildren();
  renderDesk();
  renderBriefVisit();
  renderEpsVisit();
  undo.hidden = !lastRemoved;
  if (lastRemoved) undo.textContent = 'Undo unfollowing ' + lastRemoved;
  for (const ticker of [...saved].sort()) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.watchToggle = ticker;
    button.setAttribute('aria-label', 'Unfollow ' + ticker);
    button.textContent = ticker + ' ×';
    list.append(button);
  }
  filter?.setAttribute('aria-pressed', String(watchOnly));
  let visible = 0;
  let callsInWeek = 0;
  for (const row of rows) {
    const ticker = row.dataset.watchRow;
    const following = saved.has(ticker);
    const agendaDay = row.closest('[data-agenda-day]');
    if (agendaDay?.dataset.week === week) callsInWeek++;
    const deviceTime = row.querySelector('[data-device-time]');
    if (deviceTime) {
      deviceTime.hidden = !deviceTimes?.checked;
      if (!deviceTime.hidden) {
        const call = row.querySelector('time');
        deviceTime.textContent = 'Device time · ' + deviceFormatter.format(new Date(call.dateTime));
      }
    }
    const read = row.dataset.observation && readObservations.has(row.dataset.observation);
    const mark = row.querySelector('[data-read-toggle]');
    if (mark) {
      mark.hidden = false;
      mark.textContent = read ? 'Mark unread' : 'Mark read';
    }
    row.hidden = Boolean(read && unreadOnly?.checked)
      || Boolean(typeChoice?.value && row.dataset.observationKind !== typeChoice.value)
      || Boolean(releaseWindow?.value && row.dataset.releaseWindow !== releaseWindow.value)
      || Boolean(agendaDay && agendaDay.dataset.week !== week) || (watchOnly && !following);
    if (!row.hidden) visible++;
    const toggle = row.querySelector('[data-watch-toggle]');
    toggle.setAttribute('aria-pressed', String(following));
    toggle.textContent = following ? 'Following ' + ticker : 'Follow ' + ticker;
  }
  const days = [...workspace.querySelectorAll('[data-agenda-day]')];
  for (const day of days) {
    day.hidden = !day.querySelector('[data-watch-row]:not([hidden])');
  }
  renderCalendarDoors(days);
  const hasWeek = !weekNav || callsInWeek > 0;
  if (empty) empty.hidden = !hasWeek || (!watchOnly && !typeChoice?.value && !unreadOnly?.checked && !releaseWindow?.value) || visible > 0;
  if (briefFilters) {
    const count = briefFilters.querySelector('[data-brief-count]');
    count.textContent = visible + (visible === 1 ? ' matching observation' : ' matching observations');
    undoRead.hidden = !lastReadChange;
  }
  if (weekStatus) {
    const scope = !hasWeek ? 'No confirmed calls in this feed' : (watchOnly || releaseWindow?.value)
      ? visible + ' of ' + callsInWeek + ' confirmed calls match your filters'
      : callsInWeek + (callsInWeek === 1 ? ' confirmed call in this feed' : ' confirmed calls in this feed');
    weekStatus.textContent = 'Week of ' + week + ' · ' + (usingDeviceDays ? deviceZone : 'Eastern time') + ' · ' + scope;
  }
  if (jumpCalls) {
    const firstMatch = days.find(day => !day.hidden);
    jumpCalls.hidden = !firstMatch;
    if (firstMatch) jumpCalls.href = '#agenda-' + firstMatch.dataset.agendaDate;
    else jumpCalls.removeAttribute('href');
  }
  if (exportAgenda) {
    exportAgenda.hidden = false;
    const busy = exportAgenda.hasAttribute('aria-busy');
    exportAgenda.disabled = !visible;
    if (!busy) exportAgendaStatus.textContent = '';
  }
  if (weekNav) {
    weekNav.hidden = false;
    const destinations = {previous: shiftWeek(week, -1), next: shiftWeek(week, 1),
      current: currentWeek(), archive: latestArchivedWeek(usingDeviceDays)};
    for (const link of weekNav.querySelectorAll('[data-week]')) {
      const destination = destinations[link.dataset.week];
      link.querySelector('time').dateTime = destination || '';
      link.querySelector('time').textContent = destination || '';
      const url = new URL(location.href);
      url.searchParams.set('week', destination);
      url.hash = 'calendar-week-status';
      link.href = url;
      link.hidden = link.dataset.week === 'archive' && !destinations.archive;
    }
  }
  panel.querySelector('[data-watch-storage]').textContent = canSave
    ? 'Saved in this browser.'
    : savedForTab ? 'Saved for this tab only.' : 'Available on this page only.';
  status.textContent = [message, saved.size + ' followed', ...(canSave ? [] : [savedForTab ? 'Saved for this tab only' : 'Watchlist stays on this page. Export a backup before leaving.'])].filter(Boolean).join(' · ');
}

function persist(message) {
  const serialized = JSON.stringify({version: 2, tickers: [...saved]});
  try {
    localStorage.setItem(storageKey, serialized);
    canSave = true;
    savedForTab = false;
    try { sessionStorage.removeItem(storageKey); } catch {}
  } catch {
    canSave = false;
    try {
      sessionStorage.setItem(storageKey, serialized);
      savedForTab = true;
    } catch { savedForTab = false; }
  }
  render(message);
}
function change(ticker, following) {
  if (following) {
    saved.add(ticker);
    if (lastRemoved === ticker) lastRemoved = undefined;
  } else {
    saved.delete(ticker);
    lastRemoved = ticker;
  }
  persist(following ? 'Following ' + ticker : 'Unfollowed ' + ticker);
}
undo.addEventListener('click', () => {
  if (!lastRemoved) return;
  change(lastRemoved, true);
  form.querySelector('input').focus();
});
const backup = panel.querySelector('[data-watch-backup]');
const backupFile = backup.querySelector('input[type=file]');
backup.querySelector('[data-watch-export]').addEventListener('click', () => {
  const data = JSON.stringify({version: 2, tickers: [...saved].sort()}, null, 2);
  const url = URL.createObjectURL(new Blob([data], {type: 'application/json'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'night-desk-watchlist.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
backupFile.addEventListener('change', async () => {
  const [file] = backupFile.files;
  if (!file) return;
  backupFile.value = '';
  try {
    if (file.size > 65536) throw new Error('Watchlist backup exceeds 64 KB.');
    const data = JSON.parse(await file.text());
    if (data?.version !== 2 || !Array.isArray(data.tickers)
        || data.tickers.some(ticker => typeof ticker !== 'string' || !pattern.test(ticker))) {
      throw new Error('Select a valid Night Desk watchlist backup.');
    }
    const before = saved.size;
    saved = new Set([...saved, ...data.tickers]);
    persist('Imported ' + (saved.size - before) + ' new tickers');
  } catch {
    render('Could not import. Select a valid Night Desk JSON backup under 64 KB.');
  }
});
form.addEventListener('submit', event => {
  event.preventDefault();
  const input = form.querySelector('input');
  const ticker = input.value.trim().toUpperCase();
  if (!pattern.test(ticker)) { render('Enter a ticker such as MU or BRK.B'); input.focus(); return; }
  change(ticker, true);
  input.value = '';
  input.focus();
});
undoRead?.addEventListener('click', () => {
  if (!lastReadChange) return;
  const {key, wasRead, mark} = lastReadChange;
  lastReadChange = undefined;
  setObservationRead(key, wasRead);
  (mark.closest('[hidden]') ? unreadOnly : mark)?.focus();
});
workspace.addEventListener('click', event => {
  const mark = event.target.closest('[data-read-toggle]');
  if (mark) {
    const key = mark.closest('[data-observation]').dataset.observation;
    const wasRead = readObservations.has(key);
    lastReadChange = {key, wasRead, mark};
    setObservationRead(key, !wasRead);
    if (mark.closest('[hidden]')) undoRead?.focus();
    return;
  }
  const toggle = event.target.closest('[data-watch-toggle]');
  if (toggle) {
    const ticker = toggle.dataset.watchToggle;
    const fromStarter = toggle.closest('[data-desk-starters]');
    const removedFromList = list.contains(toggle);
    change(ticker, !saved.has(ticker));
    if (fromStarter) {
      (desk.querySelector('[data-desk-entries] [data-call-link]') || form.querySelector('input')).focus();
    } else if (removedFromList || toggle.closest('[hidden]')) form.querySelector('input').focus();
  }
});
filter?.addEventListener('click', () => {
  watchOnly = !watchOnly;
  saveFilters();
  render();
});
workspace.querySelector('[data-clear-filter]')?.addEventListener('click', () => {
  watchOnly = false;
  if (releaseWindow) releaseWindow.value = '';
  if (typeChoice) {
    typeChoice.value = '';
    unreadOnly.checked = false;
  }
  saveFilters();
  render();
  (typeChoice || releaseWindow || filter)?.focus();
});
window.addEventListener('storage', event => {
  if (typeChoice && event.key === researchPrefKey && !new URL(location.href).searchParams.has('research')) {
    watchOnly = readFilters();
    render();
  }
  if (event.key === readKey || event.key === null) {
    lastReadChange = undefined;
    loadReadObservations();
    render();
  }
  if (event.key === storageKey || event.key === legacyKey || event.key === null) {
    lastRemoved = undefined;
    loadPreferences();
    render();
  }
});
briefFilters?.addEventListener('change', event => {
  let message = '';
  if (event.target === typeChoice) {
    try {
      localStorage.setItem(researchPrefKey, typeChoice.value || 'all');
      message = 'Research type saved on this device';
    } catch { message = 'Research type applied to this view only'; }
  }
  saveFilters();
  render(message);
});
window.addEventListener('popstate', () => { watchOnly = readFilters(); render(); });
window.addEventListener('pageshow', event => { if (event.persisted) renderBriefVisit(); });
if (briefFilters) briefFilters.hidden = false;
panel.hidden = false;
for (const button of workspace.querySelectorAll('[data-watch-toggle]')) button.hidden = false;
render();
"""

WORKSPACE_SCRIPT_NAME = "workspace-" + sha256(WORKSPACE_SCRIPT.encode("utf-8")).hexdigest()[:16] + ".js"
WORKSPACE_SCRIPT_TAG = f'<script src="{WORKSPACE_SCRIPT_NAME}"></script>'


def watch_controls(*, filterable=True):
    return (
        '<section class="nd-card nd-watch-panel" data-watch-panel hidden><div><h2>Your watchlist</h2>'
        '<small data-watch-storage></small></div><form><label for="watch-ticker">Ticker</label>'
        '<input id="watch-ticker" name="ticker" placeholder="e.g. MU" maxlength="12" required>'
        '<button type="submit">Follow ticker</button></form>'
        + ('<button type="button" data-filter-watch aria-pressed="false">Following only</button>' if filterable else '')
        + '<button type="button" data-watch-undo hidden>Undo unfollow</button>'
        '<details data-watch-backup><summary>Move watchlist between devices</summary>'
        '<p>Import adds tickers to your current watchlist.</p>'
        '<button type="button" data-watch-export>Export watchlist</button> '
        '<label>Import watchlist <input type="file" accept=".json,application/json"></label></details>'
        + '<div class="nd-watch-list" data-watch-list></div><p class="nd-watch-feedback" role="status"></p></section>'
    )


def filing_version(row):
    return sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()


def calendar_anchor(ticker, period):
    return "event-" + ticker.lower() + "-" + period.lower().replace(" ", "-")


def personal_desk(calendar_feed, *, heading, nightly_state=None, observations_feed=None, show_upcoming=False,
                  starter_symbols=False, daily_actions=False):
    templates = []
    retained = {(row["ticker"], row["period"]) for row in calendar_feed["events"] if row.get("last_failed_check_at")}
    for ticker, issuer, period, when, _, _ in calendar_events(calendar_feed):
        date_of_call = datetime.fromisoformat(when).date()
        week = date_of_call - timedelta(days=date_of_call.weekday())
        is_retained = (ticker, period) in retained
        state = ' data-retained' if is_retained else ''
        link_label = "Review last known call" if is_retained else "Open confirmed call"
        time_label = "Last known time · " if is_retained else ""
        templates.append(
            f'<template{state} data-ticker="{escape(ticker)}" data-call="{escape(when)}" data-issuer="{escape(issuer)}">'
            f' · {time_label}<time datetime="{escape(when)}">{display_time(when)}</time> · '
            f'<a data-call-link href="earnings-week.html?week={week}&amp;watch=1#{calendar_anchor(ticker, period)}">'
            f'{link_label}</a></template>'
        )
    historical_tickers = {row["ticker"] for row in (observations_feed or {}).get("observations", [])}
    templates.extend(f'<template data-desk-eps data-ticker="{escape(ticker)}"></template>'
                     for ticker in sorted(historical_tickers))
    last_brief = (nightly_state or {}).get("latest_brief_run") or {}
    for row in last_brief.get("filing_observations", []):
        templates.append(
            f'<template data-desk-filing="{filing_version(row)}" data-ticker="{escape(row["ticker"])}"></template>'
        )
    filing_brief = ' data-has-filing-brief' if last_brief else ''
    upcoming = ('<section data-desk-upcoming><h3>Upcoming</h3>'
                '<p data-upcoming-status><a href="earnings-week.html">Open the confirmed earnings calendar</a></p>'
                '<ul></ul></section>' if show_upcoming else '')
    starter = ('<div class="nd-desk-start" data-desk-starters aria-label="Companies with confirmed upcoming calls" '
               'role="group" hidden></div>' if starter_symbols else '')
    actions = (
        '<nav class="nd-daily-actions" data-daily-actions aria-label="Daily research">'
        '<a class="nd-button" data-daily-brief href="morning-brief.html">Open Morning Brief</a>'
        '<a class="nd-outline" data-daily-calendar href="earnings-week.html">Open Earnings Week</a></nav>'
        if daily_actions else ""
    )
    return (
        f'<section class="nd-card" data-personal-desk{filing_brief}><h2>{escape(heading)}</h2>'
        + actions + upcoming + '<p data-desk-summary>Open Earnings Week to browse the calendar.</p>'
        + starter + '<ul data-desk-entries></ul>'
        '<p class="nd-muted">Following changes this view on this device. The calendar and verified filing '
        'snapshot cover different sets of companies.</p>' + "".join(templates) + '</section>'
    )


def event_card(event, micron_reference, metadata, *, micron_deadline=None, calendar_integrity=""):
    ticker, name, quarter, when, note, url = event
    day = datetime.fromisoformat(when).date()
    extra = ""
    prepare = ""
    release = "Release · " + note
    if ticker == "MU" and quarter == "Q1 FY2027" and micron_reference:
        prepare = '<a class="nd-outline" href="sealed.html#micron-lab">Prepare for Micron</a>'
        release = "Release · Exact publication time unverified"
        extra = (f'<p>Sealed adjusted EPS reference: <strong>${escape(micron_reference)}</strong> per share. '
                 '<a href="sealed.html">Open the historical return range and its evidence</a>.</p>')
        if micron_deadline:
            extra += (f'<p>Seal deadline <time datetime="{escape(micron_deadline)}">{display_time(micron_deadline)}</time>. '
                      'This cutoff fixes the scenario inputs.</p>'
                      '<p>Return evaluation uses the next regular close after the verified release.</p>')
    failed_check = metadata.get("last_failed_check_at")
    status = '<small>Latest source check could not reconfirm this time</small>' if failed_check else ""
    provenance = "Last known call time from the company announcement." if failed_check else "Publisher-confirmed earnings call."
    download_label = "Add tentative call to calendar" if failed_check else "Add to calendar"
    if checked := metadata.get("checked_at"):
        extra += f'<p>Last confirmed <time datetime="{escape(checked)}">{display_time(checked)}</time>.</p>'
    if failed_check:
        extra += (f'<p>Latest check <time datetime="{escape(failed_check)}">{display_time(failed_check)}</time>. '
                  'The calendar kept the last known time.</p>')
    if revisions := metadata.get("revisions"):
        extra += '<h4>Call time revisions</h4><ul>' + "".join(
            f'<li>{display_time(revision["previous_call_at"])} → {display_time(revision["call_at"])} '
            f'· checked {display_time(revision["checked_at"])}</li>' for revision in revisions
        ) + '</ul>'
    return (
        f'<article class="nd-card nd-agenda-event" id="{calendar_anchor(ticker, quarter)}" '
        f'data-watch-row="{ticker}" data-release-window="{escape(metadata.get("release_window", ""))}">'
        f'<div><div class="nd-label">{ticker} · {quarter}</div><h3>{escape(name)}</h3></div>'
        f'<div><strong>Earnings call</strong> <time datetime="{escape(when)}">{display_time(when)}</time>'
        f'<small data-device-time hidden></small><small>{escape(release)}</small>{status}</div>'
        f'<div class="nd-agenda-actions"><button type="button" data-watch-toggle="{ticker}" hidden>Follow {ticker}</button>'
        f'<a class="nd-stamp" data-calendar-file="{calendar_integrity}" href="{calendar_filename(ticker, day)}" download>{download_label}</a>'
        + prepare + '</div>'
        f'<details><summary>Release details</summary><p>{provenance} '
        f'<a href="{escape(url)}">Open the company announcement</a>.</p>{extra}</details></article>'
    )


def brief_visit_section(nightly_state):
    run = (nightly_state or {}).get("latest_brief_run")
    if not run:
        return (
            '<section class="nd-card" data-brief-visit><h2>Since your last visit</h2>'
            '<p>No complete nightly brief is available in this review for a visit-to-visit comparison.</p></section>'
        )
    identity = ":".join(str(run.get(key) or "") for key in ("run_id", "run_attempt", "as_of"))
    return (
        f'<section class="nd-card" data-brief-visit data-brief-run="{escape(identity)}" data-brief-as-of="{escape(run["as_of"])}">'
        '<h2>Since your last visit</h2><p data-brief-visit-summary role="status">'
        'This review contains the most recent complete brief available in the publication.</p>'
        '<ul data-visit-links aria-label="Filings to review" hidden></ul>'
        '<p>Visit history stays on this device. This comparison covers the available complete brief.</p></section>'
    )


def nightly_filing_section(state):
    run = state.get("latest_brief_run") if state else None
    if not run:
        return ""
    rows = []
    for row in run.get("filing_observations", []):
        ticker = escape(row["ticker"])
        form = escape(row["form"])
        filed = escape(row["filed"])
        version = filing_version(row)
        rows.append(
            f'<article class="nd-card nd-agenda-event" data-watch-row="{ticker}" data-observation-kind="filing" data-observation="{version}">'
            f'<div><div class="nd-label">{ticker} · SEC filing</div>'
            f'<h3 id="filing-{version}" data-evidence-heading tabindex="-1">New {form} filing</h3></div>'
            f'<div><time datetime="{filed}">{filed}</time><small>Archil verified the filing record</small></div>'
            f'<div class="nd-agenda-actions"><button type="button" data-watch-toggle="{ticker}" hidden>Follow {ticker}</button>'
            '<button type="button" data-read-toggle hidden>Mark read</button></div>'
            f'<details><summary>Sources and evidence</summary><p><a href="{escape(row["source_url"])}">'
            'Open the SEC filing</a> · <a href="nightly-state.json">Open observation metadata</a></p>'
            f'<p>Archived filing SHA-256 <code>{escape(row["filing_sha256"][:12])}…</code> '
            f'· verified text line {row["line"]}</p></details></article>'
        )
    return (
        '<section id="nightly-filings" tabindex="-1"><h2>Filings in the last complete brief</h2>'
        '<p>This list covers individual SEC filings that have publishable evidence.</p>'
        + ("".join(rows) or '<p>No individual filing observations are available for this brief.</p>')
        + '</section>'
    )


def observation_section(feed):
    rows = []
    seen = set()
    for row in feed["observations"]:
        ticker = escape(row["ticker"])
        if ticker in seen:
            continue
        seen.add(ticker)
        reference, reported = row["reference"], row["reported"]
        rows.append(
            f'<article class="nd-card nd-agenda-event" data-watch-row="{ticker}" data-observation-kind="eps" data-observation="{row["version"]}">'
            f'<div><div class="nd-label">{ticker} · {escape(row["quarter"])}</div>'
            f'<h3 id="eps-{row["version"]}" data-evidence-heading tabindex="-1">Adjusted diluted EPS</h3></div>'
            f'<div><strong>{escape(reference["value"])} → {escape(reported["value"])} USD/share</strong>'
            f'<small>{display_time(row["known_at"])} · Historical release</small></div>'
            f'<div class="nd-agenda-actions"><button type="button" data-watch-toggle="{ticker}" hidden>Follow {ticker}</button>'
            '<button type="button" data-read-toggle hidden>Mark read</button></div>'
            f'<details><summary>Sources and evidence</summary><p><a href="{escape(reference["url"])}">Pre-release reference</a>'
            f' · <a href="{escape(reported["url"])}">Reported EPS</a> · '
            f'<a href="{escape(row["replay_path"])}">Open the release replay</a></p></details></article>'
        )
    if not rows:
        return ""
    return ('<section id="historical-eps" tabindex="-1"><h2>Latest EPS observations in the replay archive</h2>'
            '<p>Historical releases from the review bundle.</p>'
            '<p><a href="replay-observations.json">Download verified replay observations</a></p>'
            + "".join(rows) + '</section>')


def ical_text(value):
    return value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n").replace(
        "\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def fold_ical_line(line):
    segments = []
    current = bytearray()
    for character in line:
        encoded = character.encode("utf-8")
        if len(current) + len(encoded) > 75:
            segments.append(bytes(current))
            current = bytearray(b" ")
        current.extend(encoded)
    segments.append(bytes(current))
    return b"\r\n".join(segments)


def calendar_filename(ticker, day):
    return f"calendar-{ticker.lower()}-{day.isoformat()}.ics"


def calendar_downloads(calendar_feed):
    events = calendar_events(calendar_feed)
    metadata = {(row["ticker"], row["period"]): row for row in calendar_feed["events"]}
    downloads = {}
    for ticker, name, period, when, _, url in events:
        start = datetime.fromisoformat(when)
        utc = start.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        filename = calendar_filename(ticker, start.date())
        event_metadata = metadata[ticker, period]
        checked = datetime.fromisoformat(event_metadata.get("checked_at", "2026-12-13T00:00:00+00:00"))
        stamp = checked.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        sequence = len(event_metadata.get("revisions", []))
        lines = [
            "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Night Desk//Earnings Calendar//EN",
            "BEGIN:VEVENT", f"UID:{ticker}-{period.replace(' ', '-')}@night-desk",
            f"DTSTAMP:{stamp}", f"DTSTART:{utc}", f"SEQUENCE:{sequence}",
            f"SUMMARY:{ical_text(name)} earnings call", f"URL:{url}",
        ]
        if event_metadata.get("last_failed_check_at"):
            lines.extend([
                "STATUS:TENTATIVE",
                "DESCRIPTION:Last known call time. The latest check did not reconfirm it. Check the company announcement.",
            ])
        lines.extend(["END:VEVENT", "END:VCALENDAR", ""])
        if filename in downloads:
            raise ValueError(f"Earnings call calendar filename collision: {filename}")
        downloads[filename] = b"\r\n".join(map(fold_ical_line, lines))
    return downloads


def calendar_agenda(feed, *, micron_reference=None, micron_deadline=None, downloads=None):
    events = calendar_events(feed)
    if downloads is None:
        downloads = calendar_downloads(feed)
    metadata = {(row["ticker"], row["period"]): row for row in feed["events"]}
    days = []
    for day, entries in groupby(events, key=lambda event: date.fromisoformat(event[3][:10])):
        monday = day - timedelta(days=day.weekday())
        cards = []
        for entry in entries:
            ticker, _, period, *_ = entry
            digest = b64encode(sha256(downloads[calendar_filename(ticker, day)]).digest()).decode("ascii")
            cards.append(event_card(entry, micron_reference, metadata[ticker, period], micron_deadline=micron_deadline,
                                    calendar_integrity="sha256-" + digest))
        days.append(f'<div class="nd-agenda-day" data-agenda-day data-agenda-date="{day}" data-week="{monday}">'
                    f'<h2 id="agenda-{day}" tabindex="-1">{day:%A %b} {day.day}</h2>'
                    + "".join(cards) + "</div>")
    return '<div data-agenda>' + ("".join(days) or '<p>No confirmed calls in this feed.</p>') + '</div>'


def write_workspaces(root, report, *, calendar_feed, micron_reference=None, micron_deadline=None, festive=False, nightly="", observations_feed=None, nightly_state=None, night=None):
    from scripts import review_polish as P

    def save_page(filename, title, label, body, *, leading=""):
        reset_label = "Show all covered companies" if filename == "morning-brief.html" else "Show all"
        empty = ('<div class="nd-empty" data-watch-empty hidden><p>No entries match your current filters.</p>'
                 f'<button type="button" data-clear-filter>{reset_label}</button></div>')
        content = (f'<header class="nd-hero"><div><div class="nd-label">{label}</div><h1>{title}</h1></div></header>'
                   f'<div class="nd-workspace">{leading}{watch_controls()}{body}{empty}</div>')
        page = document(title, content, filename, festive=festive, script=WORKSPACE_SCRIPT_TAG + P.DRAWER + FRESHNESS_SCRIPT)
        (root / filename).write_text(page.replace("</style>", STYLE + "</style>", 1), encoding="utf-8", newline="\n")

    events = calendar_events(calendar_feed)
    (root / WORKSPACE_SCRIPT_NAME).write_text(WORKSPACE_SCRIPT, encoding="utf-8", newline="\n")
    downloads = calendar_downloads(calendar_feed)
    for filename, payload in downloads.items():
        (root / filename).write_bytes(payload)
    (root / "earnings-calendar.json").write_text(json.dumps(calendar_feed, indent=2) + "\n", encoding="utf-8", newline="\n")

    archive_day = date.fromisoformat(events[-1][3][:10]) if events else None
    archive_week = archive_day - timedelta(days=archive_day.weekday()) if archive_day else ""
    navigation = (
        f'<nav aria-label="Earnings calendar weeks" data-week-nav data-archive-week="{archive_week}" hidden>'
        '<a data-week="previous">Previous week <time></time></a><a data-week="current">Current calendar week <time></time></a>'
        '<a data-week="next">Next week <time></time></a><a data-week="archive">Latest archived week <time></time></a></nav>'
        '<form data-week-jump hidden><label>Choose a date <input type="date" name="date" '
        'min="1900-01-01" max="9999-12-31" required></label> '
        '<button type="submit">Open week</button> '
        '<label>Release timing <select data-release-window-filter><option value="">Any announced timing</option>'
        '<option value="after-close">After market close</option><option value="before-open">Before market open</option>'
        '<option value="before-call">Before the call</option></select></label> '
        '<label><input type="checkbox" data-device-times>Group by device time</label></form>'
        '<div class="nd-week-results"><p id="calendar-week-status" data-week-status role="status" tabindex="-1">'
        'Showing all confirmed calls in the archive, in Eastern time.</p>'
        '<a data-jump-calls hidden>Jump to matching calls</a>'
        '<button type="button" data-export-agenda hidden>Download matching calls (.ics)</button>'
        '<span data-export-agenda-status role="status" aria-atomic="true"></span></div>'
    )
    save_page("earnings-week.html", "Earnings week", "Company-confirmed calls · Eastern time",
              '<p class="nd-muted">This calendar covers selected companies. '
              'Check the company announcement if a call could not be reconfirmed. '
              '<a href="earnings-calendar.json">Download the source feed</a>.</p>'
              + calendar_discovery(calendar_feed) + (P.advent(events) if festive else "")
              + calendar_agenda(calendar_feed, micron_reference=micron_reference, micron_deadline=micron_deadline,
                                downloads=downloads),
              leading=navigation)

    brief = '<p class="nd-muted">This bundle has no verified night shift receipt.</p>'
    if report:
        cutoff = date.fromisoformat(report["cutoff"])
        changes = report["changes"]
        exhibits = report["verified_exhibits"]
        change_label = "verified change" if changes == 1 else "verified changes"
        exhibit_label = "exhibit" if exhibits == 1 else "exhibits"
        brief = (
            '<p class="nd-muted">Verified EDGAR snapshot included in this bundle.</p>'
            '<article class="nd-card nd-agenda-event" ><div>'
            '<div class="nd-label">SEC filings</div><h3>Batch total</h3></div>'
            f'<div><time datetime="{cutoff.isoformat()}">{cutoff:%a %b} {cutoff.day}</time>'
            f'<small>{changes} {change_label} · {exhibits} {exhibit_label}</small></div>'
            '<div class="nd-agenda-actions">'
            '<a class="nd-stamp" href="earnings.html#call">Open replay</a></div>'
            '<details><summary>Evidence from the run</summary><p><a href="sec-night-shift-receipt.json">Open run receipt</a> · '
            '<a href="proof.html">Proof on Archil</a></p></details></article>'
        )
    brief_filters = (
        '<section class="nd-card" data-brief-filters hidden aria-label="Brief filters">'
        '<label>Research type <select data-observation-type><option value="">All observations</option>'
        '<option value="filing">SEC filings</option><option value="eps">Historical EPS</option></select></label> '
        '<label><input type="checkbox" data-unread-only>Unread only</label> '
        '<button type="button" data-undo-read hidden>Undo read status change</button> '
        '<span data-brief-count role="status"></span></section>'
    )
    eps_visit = ('<section class="nd-card" data-eps-visit><h2>Historical EPS updates</h2>'
                 '<p role="status" data-eps-visit-status>Open the historical evidence below.</p>'
                 '<ul data-visit-links aria-label="Updated EPS to review" hidden></ul></section>'
                 if observations_feed and observations_feed["observations"] else "")
    archived_brief = P.brief_paper(night) if night else ""
    if nightly and archived_brief:
        archived_brief = (
            '<details class="nd-card"><summary>Open the archived research brief</summary>'
            '<p>This research brief is archived separately from the structured nightly reports above.</p>'
            + archived_brief + '</details>'
        )
    save_page("morning-brief.html", "Morning brief", "Verified overnight research",
              brief_visit_section(nightly_state)
              + personal_desk(calendar_feed, heading="Your watchlist brief", nightly_state=nightly_state,
                              observations_feed=observations_feed, show_upcoming=True)
              + coverage_gaps(nightly_state) + eps_visit + nightly + brief_filters + nightly_filing_section(nightly_state)
              + (archived_brief or (brief if not nightly else ""))
              + (observation_section(observations_feed) if observations_feed else "")
              + '<p><a href="earnings-week.html?watch=1">See upcoming calls for your watchlist</a></p>')
