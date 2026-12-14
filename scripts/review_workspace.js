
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
let initialBriefAnnouncement;
function renderBriefVisit() {
  if (!visitPanel?.dataset.briefRun) return;
  const status = visitPanel.querySelector('[data-brief-visit-summary]');
  if (seenNewerBrief(lastSeenBrief())) {
    clearTimeout(initialBriefAnnouncement);
    initialBriefAnnouncement = null;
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
  const summary = previousBrief
    ? label + scope + (count === 1 ? ' is' : ' are') + ' new in the latest complete brief compared with your previous visit.'
    : label + scope + ' in the latest complete brief. This device has no earlier visit to compare.';
  // Let assistive technology register the initially empty status before the first update.
  if (initialBriefAnnouncement === undefined && previousBrief && count > 0 && !location.hash) {
    initialBriefAnnouncement = setTimeout(() => {
      status.textContent = summary;
    }, 750);
  } else {
    clearTimeout(initialBriefAnnouncement);
    initialBriefAnnouncement = null;
    if (status.textContent !== summary) status.textContent = summary;
  }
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
    agenda.hidden = Boolean(saved.size);
    const list = agenda.querySelector('ul');
    list.replaceChildren();
    if (!agenda.hidden) {
      const selected = calls.slice(0, 3);
      agenda.querySelector('[data-upcoming-status]').textContent = selected.length
        ? 'Next calls in the feed.' : 'No upcoming calls in this feed.';
      for (const call of selected) {
        const entry = document.createElement('li');
        entry.append(call.dataset.ticker, call.content.cloneNode(true));
        const link = entry.querySelector('a');
        const url = new URL(link.href);
        url.searchParams.delete('watch');
        link.href = url;
        list.append(entry);
      }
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
  const archivedEps = new Map([...desk.querySelectorAll('template[data-desk-eps]')].map(row => [row.dataset.ticker, row]));
  const results = new Map([...desk.querySelectorAll('template[data-desk-result]')].map(row => [row.dataset.ticker, row]));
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
      filing.href = 'morning-brief.html?watch=1&research=filing&unread=1#filing-' + changes[0].dataset.deskFiling;
      filing.textContent = changes.length + (changes.length === 1 ? ' unread SEC filing' : ' unread SEC filings');
      filing.setAttribute('aria-label', changes.length === 1 ? 'Open unread SEC filing for ' + ticker
        : 'Open first of ' + changes.length + ' unread SEC filings for ' + ticker);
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
      const replay = archivedEps.get(ticker);
      if (replay) item.append(' ', replay.content.cloneNode(true));
    }
    const result = results.get(ticker);
    if (result) item.append(' · ', result.content.cloneNode(true));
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
      const block = invite.match(/\r\n(BEGIN:VEVENT\r\n[\s\S]*?\r\nEND:VEVENT)\r\nEND:VCALENDAR\r\n$/);
      if (!block) throw new Error('Incomplete calendar event');
      return block[1];
    }));
    const calendar = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Night Desk//Earnings Calendar//EN',
      ...entries, 'END:VCALENDAR', ''].join('\r\n');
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
  let tentativeVisible = 0;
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
    if (!row.hidden) {
      visible++;
      if (agendaDay && row.hasAttribute('data-call-tentative')) tentativeVisible++;
    }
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
    const scope = !hasWeek ? 'No calls listed for this week' : (watchOnly || releaseWindow?.value)
      ? visible + ' of ' + callsInWeek + ' listed calls match your filters'
      : callsInWeek + (callsInWeek === 1 ? ' listed call in this feed' : ' listed calls in this feed');
    weekStatus.textContent = 'Week of ' + week + ' · ' + (usingDeviceDays ? deviceZone : 'Eastern time') + ' · ' + scope
      + (tentativeVisible ? ' · ' + tentativeVisible + ' tentative' : '');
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
window.addEventListener('pageshow', event => {
  if (!event.persisted) return;
  loadPreferences();
  loadReadObservations();
  watchOnly = readFilters();
  render();
});
if (briefFilters) briefFilters.hidden = false;
panel.hidden = false;
for (const button of workspace.querySelectorAll('[data-watch-toggle]')) button.hidden = false;
render();
