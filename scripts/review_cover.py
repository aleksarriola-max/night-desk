"""Render the illustrated cover and its evidence-backed run terminal."""

from datetime import date, datetime
from html import escape
from zoneinfo import ZoneInfo


STYLE = """
.nd-living-cover{position:relative;isolation:isolate;container-type:inline-size}
.nd-living-cover>img,.nd-living-cover>picture>img{position:relative;z-index:0}
.nd-review .nd-living-cover nav a{display:inline-flex;align-items:center;min-height:44px;box-sizing:border-box}
@media(min-width:761px){
.nd-living-cover>img,.nd-living-cover>picture>img{mask-image:linear-gradient(#000 88%,transparent 89.6%)}
}
.nd-lamp-link{position:absolute;z-index:2;left:45.7%;top:34.7cqi;width:max(44px,4.8%);height:max(44px,8.6cqi);border-radius:.5rem}
.nd-lamp-link span{position:absolute;inset:auto auto 100% 50%;transform:translateX(-50%);padding:.25rem .55rem;border-radius:.35rem;background:var(--ink);color:var(--paper);font-size:.8rem;white-space:nowrap;opacity:0}
.nd-lamp-link:is(:hover,:focus-visible){outline:2px solid var(--gold);outline-offset:2px}
.nd-lamp-link:is(:hover,:focus-visible) span{opacity:1}
.nd-scene{position:absolute;inset:0;overflow:hidden;pointer-events:none}
.nd-cat-tail{position:absolute;left:35.35%;top:75.8%;width:2.44%;height:2%;transform-origin:9% 65%;transform:rotate(-9deg)}
.nd-cat-ear{position:absolute;left:33.68%;top:74.08%;width:.72%;height:1.3%;background:#403835;clip-path:polygon(2% 0,100% 76%,0 100%);transform-origin:25% 98%}
.nd-cat-dream{position:absolute;left:34.1%;top:73%;color:#ecd9b8;font:italic 700 1.1cqi Georgia,serif;opacity:0}
.nd-mouse{position:absolute;left:73.4%;top:86%;width:2.5%;height:2.65%;transform-origin:center bottom}
.nd-moth{position:absolute;left:51%;top:50.4%;width:1%;height:1%;transform-origin:center;opacity:.7}
.nd-flake-layer{position:absolute;inset:-20% -4%;background-repeat:repeat;opacity:.47}
.nd-flake-layer:first-child{background-image:radial-gradient(circle at 10px 16px,#fff9e9 0 1px,transparent 1.8px),radial-gradient(circle at 109px 81px,#fff9e9 0 .8px,transparent 1.6px);background-size:171px 139px;--fall:139px}
.nd-flake-layer:nth-child(2){background-image:radial-gradient(circle at 42px 50px,#fff9e9 0 1.7px,transparent 2.5px);background-size:258px 189px;--fall:189px}
.nd-review .nd-terminal{position:absolute;z-index:2;box-sizing:border-box;left:55%;top:44.7%;width:16.45%;height:17.4%;background:#101d1c;color:#c6e1d3;border-radius:.3cqi;padding:.55cqi .6cqi;box-shadow:inset 0 0 0 1px #27453b;font:500 .64cqi/1.42 ui-monospace,monospace;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden}
.nd-terminal header{color:#a9ddbc;display:flex;justify-content:space-between;gap:.3em;align-items:center;background:#1b302e;padding:.12em .35em;text-transform:uppercase}
.nd-terminal header small{font:inherit;color:#a9c3b7;white-space:nowrap}
.nd-terminal ol{list-style:none;padding:0;margin:.3em 0;display:grid;gap:.15em}
.nd-terminal li{white-space:nowrap;width:max-content;max-width:100%;overflow:hidden}
.nd-terminal li b{display:inline-block;width:8ch;color:#f4ce7d}
.nd-terminal footer{background:none;padding:0;margin:0;color:#aacabc}
.nd-review .nd-terminal a{color:#a9ddbc}
.nd-terminal-cursor{display:inline-block;width:.55em;height:.85em;vertical-align:-.08em;background:#a9ddbc}
.nd-scene-tools{display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:.8rem;padding:.75rem}
.nd-review .nd-scene-tools button{border:1px solid var(--line);border-radius:1rem;padding:.35rem .8rem;cursor:pointer;font:inherit}
.nd-scene-tools :is(a,button):not([hidden]){display:inline-flex;align-items:center;min-height:44px;box-sizing:border-box}
.nd-scene-tools .nd-landing-back{padding:.35rem}
@media(prefers-reduced-motion:no-preference){
.nd-living-cover .nd-cat-tail{animation:nd-tail 6s ease-in-out infinite}
.nd-living-cover .nd-cat-ear{animation:nd-ear 7s ease-in-out infinite}
.nd-living-cover .nd-cat-dream{animation:nd-dream 4.8s ease-out infinite}
.nd-living-cover .nd-mouse{animation:nd-mouse 12s ease-in-out infinite}
.nd-living-cover .nd-moth{animation:nd-moth 8s ease-in-out infinite}
.nd-living-cover .nd-flake-layer{animation:nd-flurry 9s linear infinite}
.nd-living-cover .nd-flake-layer:nth-child(2){animation-duration:14s;animation-delay:-5s}
.nd-living-cover .nd-terminal-cursor{animation:nd-cursor 1.2s step-end 5}
.nd-living-cover[data-typing] .nd-terminal li{animation:nd-type .62s steps(26,end) both;animation-delay:calc(var(--row) * .46s)}
.nd-living-cover[data-paused] :is(.nd-cat-tail,.nd-cat-ear,.nd-cat-dream,.nd-mouse,.nd-moth,.nd-flake-layer,.nd-terminal-cursor),
.nd-living-cover[data-paused][data-typing] .nd-terminal li{animation-play-state:paused}
@keyframes nd-tail{0%,42%,75%,100%{transform:rotate(-9deg)}52%,64%{transform:rotate(-29deg)}58%{transform:rotate(4deg)}}
@keyframes nd-ear{0%,54%,70%,100%{transform:none}58%,66%{transform:rotate(-22deg)}}
@keyframes nd-dream{0%,20%,100%{opacity:0;transform:translate(0,0)}36%{opacity:.6}72%{opacity:0;transform:translate(55%,-190%)}}
@keyframes nd-mouse{0%,14%,100%{opacity:0;transform:translateX(100%) scaleX(-1)}22%{opacity:1;transform:translateX(30%) scaleX(-1)}45%,61%{opacity:1;transform:translateX(-135%) scaleX(-1)}64%{transform:translateX(-135%) scaleX(1)}82%{opacity:1;transform:translateX(10%) scaleX(1)}94%{opacity:0;transform:translateX(100%) scaleX(1)}}
@keyframes nd-moth{0%,100%{transform:translate(0,0) rotate(-12deg)}31%{transform:translate(130%,-150%) rotate(21deg)}68%{transform:translate(-90%,75%) rotate(-23deg)}}
@keyframes nd-flurry{to{background-position:0 var(--fall),0 var(--fall)}}
@keyframes nd-type{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0)}}
@keyframes nd-cursor{50%{opacity:0}}
}
@media(prefers-reduced-motion:reduce){.nd-flake-layer,.nd-mouse,.nd-moth,.nd-scene-tools button{display:none}}
@media(max-width:760px){
.nd-living-cover::before{content:'';position:absolute;left:55%;top:27.94cqi;width:16.45%;height:10.85cqi;background:#101d1c;z-index:1;border-radius:.3cqi}
.nd-review .nd-terminal{position:relative;inset:auto;width:auto;height:auto;margin:.55rem .85rem 0;padding:.65rem .8rem;font-size:clamp(.74rem,2.4vw,.93rem);min-height:9.1rem}
.nd-living-cover>img,.nd-living-cover>picture>img{clip-path:inset(0 0 10%);margin-bottom:-6.25cqi}
.nd-terminal ol{margin:.45rem 0;gap:.22rem}
.nd-terminal li{display:grid;grid-template-columns:8ch minmax(0,1fr);width:100%;white-space:normal}
.nd-terminal li span{overflow-wrap:anywhere}
.nd-scene{inset:0 0 auto;aspect-ratio:8/5}
}
@media(max-width:360px){.nd-terminal{font-size:.69rem}}
"""

SCENE = """
<div class="nd-scene" aria-hidden="true">
  <div class="nd-flake-layer"></div><div class="nd-flake-layer"></div>
  <svg class="nd-cat-tail" viewBox="0 0 36 19"><path d="M4 13c9 1 19-2 24-8 5-5 8 2 4 6-7 7-19 8-28 7z" fill="#4a403c"/></svg>
  <div class="nd-cat-ear"></div><span class="nd-cat-dream">z</span>
  <svg class="nd-mouse" viewBox="0 0 42 26"><path d="M15 19C6 26 2 19 1 16" fill="none" stroke="#aa8770" stroke-width="2" stroke-linecap="round"/><ellipse cx="23" cy="16" rx="12" ry="8" fill="#8f7467"/><path d="M26 12q12-3 15 6l-13 4" fill="#ab8b7d"/><circle cx="27" cy="9" r="5" fill="#b58e81"/><circle cx="27" cy="9" r="2.4" fill="#d9a39c"/><circle cx="35" cy="15" r="1.2" fill="#211916"/></svg>
  <svg class="nd-moth" viewBox="0 0 20 16"><path d="M10 9Q0-1 1 7q1 8 9 3 7 6 9-2 1-8-9 1" fill="#ead294"/><path d="m10 6 0 7" stroke="#6e5241" stroke-width="1.5"/></svg>
</div>
"""

SCRIPT = """
<script>
const cover = document.querySelector('.nd-living-cover');
const motion = document.querySelector('[data-cover-motion]');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const skip = document.querySelector('[data-cover-skip]');
const primary = document.querySelector('[data-cover-primary]');
let userPaused = false;
let skipped = false;

function syncCoverMotion() {
  const paused = userPaused || document.hidden || reduced.matches;
  cover.toggleAttribute('data-paused', paused);
  cover.toggleAttribute('data-typing', !reduced.matches && !skipped);
  motion.hidden = reduced.matches;
  skip.hidden = reduced.matches || skipped;
  motion.textContent = userPaused ? 'Resume animation' : 'Pause animation';
}
motion.addEventListener('click', () => {
  userPaused = !userPaused;
  if (userPaused) skipped = true;
  syncCoverMotion();
});
skip.addEventListener('click', () => {
  skipped = true;
  syncCoverMotion();
  cover.querySelector('.nd-terminal a').focus();
});
function syncPrimaryAction() {
  let saved;
  try {
    const temporary = JSON.parse(sessionStorage.getItem('night-desk.watchlist.v2') || 'null');
    if (temporary?.version === 2 && Array.isArray(temporary.tickers)) saved = temporary.tickers;
  } catch {}
  try {
    const current = JSON.parse(localStorage.getItem('night-desk.watchlist.v2') || 'null');
    saved ??= current?.version === 2 && Array.isArray(current.tickers)
      ? current.tickers : JSON.parse(localStorage.getItem('night-desk.watchlist.v1') || '[]');
  } catch {}
  const following = Array.isArray(saved) && saved.some(ticker =>
    typeof ticker === 'string' && /^[A-Z][A-Z0-9.-]{0,11}$/.test(ticker));
  primary.textContent = following ? 'Open my brief' : 'Set up my desk';
  primary.href = following ? 'morning-brief.html' : 'review.html#your-desk';
}
document.addEventListener('visibilitychange', syncCoverMotion);
window.addEventListener('storage', syncPrimaryAction);
reduced.addEventListener('change', syncCoverMotion);
syncCoverMotion();
syncPrimaryAction();
</script>
"""


def cover_markup(report, night=None, *, nightly_run=None, featured_replay=True, has_recovery_demo=False, has_webp=False):
    def amount(key, noun):
        value = report[key]
        return f"{value} {noun}{'' if value == 1 else 's'}"

    if nightly_run:
        as_of = datetime.fromisoformat(nightly_run["as_of"])
        coverage = nightly_run["coverage"]
        coverage_label = {"complete": "Complete", "partial": "Partial", "unavailable": "Unavailable"}[coverage["status"]]
        context = f'<time datetime="{escape(as_of.isoformat())}">{as_of:%b} {as_of.day} UTC</time>'
        changes = nightly_run["changes"]
        diff = f'{changes["verified_count"]} verified changes' if changes["status"] != "unknown" else "Inconclusive"
        rows = (
            ("coverage", f'{coverage["confirmed_tickers"]}/{coverage["expected_tickers"]} confirmed'),
            ("status", coverage_label),
            ("diff", diff),
            ("archive", "New brief recorded" if nightly_run["brief_written"] else "No new brief recorded"),
        )
        footer = '<a href="nightly-state.json">Verified run metadata</a>'
    elif night:
        as_of = datetime.fromisoformat(night["ts"]).astimezone(ZoneInfo("America/New_York"))
        context = f'<time datetime="{escape(night["ts"])}">Replaying {as_of:%b} {as_of.day}</time>'
        refreshed = night["tickers"] - len(night["failed"])
        rows = (
            ("status", night["state"].capitalize()),
            ("fetch", f"SEC + consensus · {refreshed}/{night['tickers']}"),
            ("diff", "nothing changed · said once" if night["changes"] == 0
             else f"{night['changes']} verified change{'s' if night['changes'] != 1 else ''}"),
            ("verify", f"{night['brief_claims']} re-derived · {night['dropped']} dropped"),
        )
        footer = '<a href="latest-night.json">Archived Archil run metadata</a>'
    elif report:
        cutoff = date.fromisoformat(report["cutoff"])
        context = f'<time datetime="{cutoff.isoformat()}">Replaying {cutoff:%b} {cutoff.day}</time>'
        rows = (
            ("fetch", f'SEC · {amount("filings_added", "new filing")}'),
            ("diff", amount("changes", "verified change")),
            ("verify", f'{amount("verified_claims", "claim")} · {amount("verified_exhibits", "exhibit")}'),
            ("archive", "Published on Archil" if report["published"] else "No new publication"),
        )
        footer = '<a href="sec-night-shift-receipt.json">Verified snapshot receipt</a>'
    else:
        context = "Offline review"
        rows = (("replay", "Earnings archive loaded"), ("status", "Live run receipt unavailable"))
        footer = '<a href="proof.html">Open proof on Archil</a>'

    replay_link = ('<a href="earnings.html#call">Explore NVDA replay</a>' if featured_replay
                   else '<a href="replays.html">Browse earnings replays</a>')
    recovery_link = ('<a class="nd-landing-back" href="proof.html#reader-visibility">'
                     'See the Archil recovery demo</a>' if has_recovery_demo else "")
    lines = "".join(f'<li style="--row:{index}"><b>{command}</b><span>{escape(value)}</span></li>'
                    for index, (command, value) in enumerate(rows))
    art = ('<img src="night-desk-hero.png" width="1440" height="900" '
           'alt="Night Desk. A sleeping analyst and cat beside a lit desk and holiday tree.">')
    if has_webp:
        art = '<picture><source type="image/webp" srcset="night-desk-hero.webp">' + art + '</picture>'
    return (
        '<figure class="nd-landing nd-living-cover">' + art + SCENE
        + '<a class="nd-lamp-link" href="review.html"><span>Open Tonight</span></a>'
        + '<section class="nd-terminal" aria-label="Night shift snapshot">'
        f'<header><strong>{"Night shift" if nightly_run or night or not report else "Replay"}</strong><small>{context}</small></header>'
        f'<ol>{lines}</ol><footer>{footer} <span class="nd-terminal-cursor" aria-hidden="true"></span></footer></section>'
        '<nav aria-label="Enter Night Desk"><a href="review.html#your-desk" data-cover-primary>Set up my desk</a>'
        + replay_link + '</nav></figure>'
        '<div class="nd-scene-tools">' + recovery_link +
        '<a class="nd-landing-back" href="sealed.html">Explore sealed scenarios</a>'
        '<button type="button" data-cover-motion hidden>Pause animation</button>'
        '<button type="button" data-cover-skip hidden>Skip terminal animation</button></div>'
    )
