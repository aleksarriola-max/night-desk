"""Shared presentation for the static Night Desk review."""
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo


STYLE = """
@import url('https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&display=swap');
:root{color-scheme:dark;--ink:#14110f;--card:#1e1918;--line:#382d28;--paper:#f6f0e4;
--gold:#f7dc9a;--coral:#f19a93;--sage:#9fd6ae;--muted:#b6a9a0;--display:'Instrument Serif',Georgia,serif;
background:var(--ink);color:var(--paper);font:16px/1.55 system-ui,sans-serif}
body.nd-review{margin:0;background:radial-gradient(ellipse at 69% -20%,#2c2017,transparent 57%),var(--ink)}
.nd-review main{width:auto;max-width:88rem;margin:0 0 0 15.5rem;padding:3.25rem clamp(1.5rem,3vw,3.5rem) 4rem;min-width:0;box-sizing:border-box;overflow-wrap:anywhere}
.nd-sidebar{box-sizing:border-box;position:fixed;inset:0 auto 0 0;overflow:auto;width:15.5rem;background:#110e0d;border-right:1px solid var(--line);padding:1.45rem 1rem;z-index:2}
.nd-review .nd-sidebar a{display:block;padding:.55rem .7rem;text-decoration:none;color:var(--muted);border-radius:.6rem;border:0}
.nd-sidebar a:hover,.nd-sidebar a[aria-current]{background:#2d2421;color:var(--paper)}
.nd-sidebar a[aria-current]{box-shadow:inset 2px 0 #e8b85a}
.nd-sidebar .nd-brand{color:var(--paper);font:1.9rem var(--display);padding-top:0}
.nd-label,.nd-sidebar h2{font:700 .72rem/1.5 ui-monospace,monospace;letter-spacing:.14em;text-transform:uppercase;color:var(--gold)}
.nd-sidebar h2{color:var(--muted);margin:1.65rem .75rem .3rem}
.nd-skip{position:fixed;top:0;left:1rem;transform:translateY(-120%);z-index:4;background:var(--paper);color:var(--ink);padding:.5rem}
.nd-skip:focus{transform:none}
.nd-review h1,.nd-review h2,.nd-review h3{font-family:var(--display);font-weight:400}
.nd-review h1{font-size:clamp(3.4rem,7vw,5.7rem);line-height:.98;margin:.16em 0 .25em;overflow-wrap:anywhere}
.nd-review h2{font-size:clamp(2rem,4vw,3rem);line-height:1.06}
.nd-review h3{font-size:1.75rem;line-height:1.15}
.nd-review .nd-sidebar h2{font:700 .72rem/1.5 ui-monospace,monospace;letter-spacing:.14em}
.nd-review main:has(.nd-stepper) h1{font-size:clamp(2.8rem,5vw,4.7rem)}
.nd-review em{color:var(--gold)}.nd-review a{color:var(--gold)}
.nd-review a:focus-visible,.nd-review button:focus-visible,.nd-review summary:focus-visible,.nd-review select:focus-visible{outline:3px solid var(--gold);outline-offset:3px}
.nd-review .nd-sidebar a{color:var(--muted)}.nd-review .nd-sidebar .nd-brand,.nd-review .nd-sidebar a[aria-current]{color:var(--paper)}
.nd-hero{display:flex;align-items:flex-end;justify-content:space-between;gap:2rem;margin-bottom:1.65rem}.nd-hero p{max-width:32rem;margin:0;color:var(--muted)}
.nd-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr));gap:1rem;margin:1.25rem 0}
.nd-grid.nd-two{grid-template-columns:repeat(auto-fit,minmax(min(100%,24rem),1fr))}
.nd-card,.nd-review .sealed-scenarios article{padding:1.35rem;background:var(--card);border:1px solid var(--line);border-radius:1rem;min-width:0}
.nd-review .sealed-scenarios{list-style:none;padding:0}.nd-review .sealed-scenarios li+li{margin-top:1rem}
.nd-card h2,.nd-card h3{margin:.3rem 0 .65rem}.nd-card p{margin:.55rem 0}.nd-card .nd-value{font:2.55rem/1 var(--display);color:var(--paper);display:block;margin:.35rem 0}
.nd-muted,.nd-card small{color:var(--muted)}.nd-status{color:var(--sage);border:1px solid #355347;background:#17241c;border-radius:.65rem;padding:.6rem .8rem}
.nd-review .nd-button{background:#b54743;color:#fff5ec;font-weight:650;display:inline-block;padding:.56rem .9rem;border-radius:.65rem;text-decoration:none;margin:.25rem .3rem .25rem 0}
.nd-review .nd-stamp{border:1px dashed #cf827b;color:var(--coral);display:inline-block;padding:.2rem .6rem;border-radius:2rem;font:600 .78rem/1.5 ui-monospace,monospace;text-decoration:none}
.nd-review .nd-light{background:var(--paper);color:#241a16}.nd-light h2{margin:.25rem 0}.nd-review .nd-light .nd-stamp,.nd-light .nd-label{color:#963936}
.nd-review .nd-card pre{overflow:auto}.nd-review .nd-card td,.nd-review .nd-card th{border-color:var(--line)}
.nd-review time,.nd-review code{font-variant-numeric:tabular-nums}.nd-review time{white-space:normal}
.nd-review .nd-table{overflow-x:auto;max-width:100%;margin:.7rem 0}.nd-review a[aria-current=step]{background:#e8b85a;color:#201711}
.nd-review .nd-stepper{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.55rem}.nd-stepper a{border:1px solid var(--line);padding:.7rem;border-radius:.65rem;text-decoration:none;overflow-wrap:anywhere}
.nd-review .nd-stepper a[aria-current=step]{color:#201711}.nd-stepper small{display:block;line-height:1.3;font-size:.8rem}
.nd-replay-view article{background:var(--card);color:var(--paper);border:1px solid var(--line);min-width:0}.nd-replay-view td span,.nd-replay-view footer{color:var(--muted)}
.nd-replay-view tr:target{background:#403025}.nd-replay-view .note-sources a{color:var(--coral);border-bottom:1px dashed #cf827b;text-decoration:none}
.nd-review select,.nd-review button{background:#211a17;color:var(--paper);border-color:#6b5347}.nd-review .nd-proof-dot{color:var(--sage)}
.nd-review section{background:transparent;color:var(--paper)}
.nd-review section:has(#case-filters){background:var(--card);border:1px solid var(--line)}
.nd-review th,.nd-review td{border-color:var(--line)}
.nd-review .plot{background:#191412;border-color:#664d3c}.nd-review .plot-point{border-color:#191412}
.nd-review .plot-point[data-issuer=NVDA]{background:#9fd6ae;box-shadow:0 0 0 1px #9fd6ae}
.nd-review .plot-point[data-issuer=AMD]{background:#e59a94;box-shadow:0 0 0 1px #e59a94}
.nd-review .plot-point[data-issuer=AVGO]{background:#a8bbd9;box-shadow:0 0 0 1px #a8bbd9}
.nd-review .plot-point[data-issuer=MU]{background:#f7dc9a;box-shadow:0 0 0 1px #f7dc9a}
.nd-review .plot-point[data-issuer=NVDA][data-year="2026"][data-quarter="Q3"]{outline:2px solid var(--paper);outline-offset:2px}
.nd-review .nd-hero-image{display:block;width:100%;height:auto;border-radius:1rem;border:1px solid var(--line);margin:1rem 0}
.nd-review .nd-card label,.nd-review .controls label{color:var(--paper)}
.nd-range{display:block;position:relative;height:.5rem;margin:1.1rem 0;border-radius:1rem;background:#352821}
.nd-range i{position:absolute;height:100%;background:#bc954b;border-radius:1rem}.nd-range b{position:absolute;top:-.18rem;width:.86rem;height:.86rem;border:2px solid var(--sage);background:#233d2d;border-radius:50%;box-sizing:border-box}
.nd-envelope{align-self:center;margin:1rem auto;width:10rem;aspect-ratio:1.55;background:linear-gradient(35deg,transparent 49%,#d8c9ae 50%,transparent 51%),linear-gradient(-35deg,transparent 49%,#d8c9ae 50%,transparent 51%),#f0e6d2;border:1px solid #d8c9ae;border-radius:.45rem;position:relative;transform:rotate(-7deg)}
.nd-envelope::after{content:'ND';position:absolute;left:42%;top:32%;border-radius:50%;background:#bb4c48;color:#fff5ec;display:grid;place-items:center;width:2.1rem;height:2.1rem;font:1rem var(--display)}
.nd-review .nd-festive .nd-garland{height:31px;position:fixed;top:0;left:15.5rem;right:0;pointer-events:none;
background:radial-gradient(4px 5px at 28px 20px,#e8b85a 85%,transparent 100%) 0 0/144px 31px repeat-x,
radial-gradient(4px 5px at 63px 27px,#9fd6ae 85%,transparent 100%) 0 0/144px 31px repeat-x,
radial-gradient(4px 5px at 100px 27px,#f19a93 85%,transparent 100%) 0 0/144px 31px repeat-x,
radial-gradient(4px 5px at 133px 17px,#f7dc9a 85%,transparent 100%) 0 0/144px 31px repeat-x}
.nd-review .nd-festive .nd-garland::before{content:"";position:absolute;inset:0;background:radial-gradient(ellipse 72px 23px at center top,transparent 96%,#52624d 98%,transparent 100%) 0 0/144px 28px repeat-x}
@media(max-width:760px){.nd-sidebar{position:relative;width:auto;border-right:0;border-bottom:1px solid var(--line);padding:.6rem .8rem}.nd-sidebar h2{display:none}.nd-sidebar nav{display:flex;flex-wrap:wrap;gap:.1rem;margin:0}.nd-review .nd-sidebar a{padding:.35rem .45rem;font-size:.86rem}.nd-sidebar .nd-brand{font-size:1.5rem}.nd-review main{margin:0;padding:1.2rem .9rem 3rem}.nd-hero{display:block}.nd-review .nd-stepper{grid-template-columns:1fr 1fr}.nd-review .nd-festive .nd-garland{display:none}}
@media(prefers-reduced-motion:no-preference){.nd-festive .nd-garland{animation:nd-glow 1.1s ease-in-out alternate 2}@keyframes nd-glow{from{opacity:.55}to{opacity:1}}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
"""


def display_time(value):
    local = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York"))
    return f"{local:%a %b} {local.day} · {local:%I:%M %p}".replace("· 0", "· ") + " ET"


def sidebar(active="", *, sections=True):
    groups = [("Today", (("review.html", "Tonight"), ("review.html#morning-brief", "Morning brief"),
                         ("review.html#earnings-week", "Earnings week"))),
              ("Research", (("replays.html", "Earnings replays"), ("sealed.html", "Sealed before release"),
                            ("compare.html", "Compare events"))),
              ("Trust", (("proof.html", "Proof on Archil"),))] if sections else []
    links = []
    for title, pages in groups:
        links.append(f"<h2>{title}</h2>")
        for href, label in pages:
            current = ' aria-current="page"' if href == active else ""
            links.append(f'<a href="{href}"{current}>{label}</a>')
    return ('<a class="nd-skip" href="#nd-main">Skip to content</a><aside class="nd-sidebar">'
            '<a class="nd-brand" href="review.html">Night Desk</a>'
            f'<nav aria-label="Night Desk navigation">{"".join(links)}</nav></aside>')


def document(title, content, active, *, festive=False, script=""):
    decoration = '<div class="nd-garland" aria-hidden="true"></div>' if festive else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{escape(title)} · Night Desk</title>'
            f'<style>{STYLE}</style></head><body class="nd-review"><div class="{"nd-festive" if festive else ""}">'
            f'{decoration}{sidebar(active)}<main id="nd-main" tabindex="-1">{content}</main></div>{script}</body></html>')
