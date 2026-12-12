# Demo kit: video script, recording recipe, X post

## Before recording (do this once, ~5 minutes, rehearse it first)

The demo uses **real data**: the disk is seeded as of 7 days ago (real filings up to that day, plus Yahoo's own 7-day-ago consensus, labeled as a backfill), then tonight's real run catches everything that happened since.

```bash
export ARCHIL_API_KEY=...  ARCHIL_REGION=aws-us-east-1  SEC_CONTACT=you@example.com
SEED=$(date -d '7 days ago' +%F)            # macOS: date -v-7d +%F   |  PowerShell: (Get-Date).AddDays(-7).ToString("yyyy-MM-dd")
python -m nightdesk.cli --disk nightdesk-demo run --as-of $SEED --seed-estimates 7     # the "yesterday" state (do NOT film)
```

Rehearse the filmed part on a **second** demo disk (the first live run consumes the news):

```bash
python -m nightdesk.cli --disk nightdesk-rehearsal run --as-of $SEED --seed-estimates 7
python -m nightdesk.cli --disk nightdesk-rehearsal run --site
```

Re-seed `nightdesk-demo` right before filming (delete the disk in the Archil console or use a fresh name) so the first live run is fresh.

**Recommended showcase seed (tested Dec 12 on real data).** Seeding before Nov 24 and watching eight names makes the live run catch a real
$122M open-market purchase by a Palantir director, a 10-Q risk-language rewrite at NVIDIA, officer-change 8-Ks, and four earnings prints with consensus moves
(25 verified changes, 0 dropped). Use a fresh disk name for the filmed take, because a live run consumes the news:

```bash
W=PLTR,NVDA,LULU,COST,CIEN,RH,MSTR,ACN
python -m nightdesk.cli --disk nightdesk-film run --watchlist $W --as-of 2026-11-23 --seed-estimates 7 --shards 4   # seed, do NOT film
python -m nightdesk.cli --disk nightdesk-film run --shards 4 --site                                              # the filmed run (about 35 s)
python -m nightdesk.cli --disk nightdesk-film packet PLTR                                                         # then show the research packet
```

## 90-second script

| Time | On screen | Say |
|---|---|---|
| 0:00 | Title card: *Night Desk*, "the lamp stays on, the disk remembers" | "Night Desk is an overnight analyst agent. The agent forgets everything every night. Its memory is an Archil disk." |
| 0:08 | GitHub Actions page: several green nightly runs | "It runs on a blank VM every night. Everything it knows lives on Archil." |
| 0:15 | Terminal: `nightdesk run --site` (speed ramp the 15 s wait) | "Twenty companies, sharded across parallel Archil microVMs, each with the same disk mounted. EDGAR filings and earnings estimates in, diff out." |
| 0:30 | Brief in the browser: hero "N things changed", scroll the paper | "Only what changed: a new 5.02 officer departure, 98 rewritten paragraphs of NVIDIA's risk factors, an estimate revision." |
| 0:42 | Hover an evidence stamp → tooltip shows the line | "Every claim links to the exact line on the disk. No claim without evidence." |
| 0:50 | Earnings setup card: range bar, surprise strip, revision trail | "Earnings setup from the company's own surprise history. n shown, never a forecast. And a revision trail that only a persistent disk can keep." |
| 1:05 | Terminal: `nightdesk run` again → "No changes." | "Run it again: nothing changed, nothing touched. Silence is a result." |
| 1:12 | Terminal: edit one char in a stored filing via `disk.exec`, `nightdesk verify` → FAILED, claim named | "And the verifier re-derives every claim. Change one character in the corpus and it catches it." |
| 1:22 | README section "What breaks without Archil" | "Without the disk there is no corpus, no revision trail, no diff, no proof. That is the product." |
| 1:30 | End card: repo link, `@archildata` `#ArchilHolidayHack` | |

Tips: record at 1080p; terminal font 18pt+; keep the brief page zoomed to ~110%; the Actions page needs 2–3 real nightly runs, so enable the workflow by Saturday night.

## What the page shows (design notes)

`DESIGN.md`: dark lamp-lit stage, cream paper brief, coral evidence stamps, serif display type. Read-only static HTML generated from the verified claims; no backend.

## X post (the entry; must be live by Mon Dec 14, 11:59 PM PT)

Draft (fits 280 chars with two links):

> Night Desk: an overnight analyst agent whose memory is an @archildata disk. It diffs SEC filings + EPS estimates against a corpus that compounds nightly, and every claim in the brief links to the exact file:line. No change = "no changes."
> Repo: <GITHUB_URL>
> Demo: <YOUTUBE_URL>
> #ArchilHolidayHack

Attach a screenshot of the brief page. Post **hours** before the deadline, not minutes. Tag teammates if any.

## YouTube

- Title: `Night Desk: an overnight analyst agent whose memory is an Archil disk (#ArchilHolidayHack)`
- Visibility: Public or Unlisted (anyone with the link can watch).
- Description: first line = the pitch; then repo link; then "Built on Archil: durable disk + parallel serverless exec microVMs; see README 'Why this needs Archil'."

## Submission checklist

- [ ] Joined at archil.com/holiday-hackathon (GitHub/Google sign-in) so credits land
- [ ] Public GitHub repo with README (Archil use explained)
- [ ] `.env` is NOT committed (it is gitignored; rotate the Archil key after Dec 22)
- [ ] Public/unlisted YouTube demo
- [ ] X post with repo + video links, `@archildata`, `#ArchilHolidayHack`, live before 11:59 PM PT Dec 14

## Alternate demo opening: NVIDIA earnings replay

Use this sequence to make the evidence and the role of the disk visible in the first minute.

| Time | On screen | Narration |
| --- | --- | --- |
| 0:00 | Before the release | “Night Desk starts with what the analyst knew at the cutoff: NVIDIA's own revenue guidance and a dated adjusted-EPS estimate from Argus.” |
| 0:16 | Results published | “Revenue cleared the midpoint and adjusted EPS exceeded the Argus estimate by 9.39%. Open the SEC exhibit to check the figures.” |
| 0:30 | Next session closed | “Over the same regular-session closes, NVIDIA fell 2.89% and the Nasdaq Composite gained 0.42%. The gap was 3.31 percentage points.” |
| 0:45 | Call review | “The FY2028 growth outlook moved from about 70% to 75%. The two calls show the change. In the Q&A, management pointed to demand and additional supply.” |
| 1:02 | Fresh CLI invocation with the pinned case hash | “A fresh Archil exec reads the pinned inputs on the mounted disk, verifies the case hash and regenerates the four stages.” |
| 1:18 | Repo and closing card | “The evidence, timing rules and reproduction commands are in the repo.” |

Record the Archil segment after successfully running the disk commands in the
README. The local replay works independently for rehearsal. Use the archived
November event label and leave the calculated price window on screen.
