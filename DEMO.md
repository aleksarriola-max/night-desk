# Demo kit: video script, recording recipe, X post

## Proof-first recording

The 75-second English recording shows which brief remained visible during an interrupted Archil publication and which brief appeared after the retry. It follows Micron through the watchlist, calendar, lab and historical comparison. The recording uses source revision `66c65fc` and its local review has 370 verified files. The downloadable source for this recording is pinned to that revision.

- [Exact source ZIP for the recording](https://codeload.github.com/aleksarriola-max/night-desk/zip/66c65fce25241dcdd4a9c1b9788ecc54cee28918)
- [GitHub Actions verification for the recorded revision](https://github.com/aleksarriola-max/night-desk/actions/runs/49220674918)
- [Archil reader-recovery receipt](https://github.com/aleksarriola-max/night-desk/actions/runs/49218427533)
- [Current source and build instructions](https://github.com/aleksarriola-max/night-desk/tree/main)
- [Live production recovery and its receipt](https://aleksarriola-max.github.io/night-desk/review/proof.html#production-brief-recovery)

The local H.264 video with AAC narration is `out/night-desk-proof-first-75s-narrated.mp4`. Its SHA-256 is `b05cd37d885ae73e8b1976e09a6424b0e05ee6e2675a8be1dc37aed9bd3aa747`. The caption track and prepared YouTube and X copy are in `out/night-desk-hackathon-review-66c65fc.zip`. That ZIP has SHA-256 `e51a8293a343c03f636a726785d7a324088cda79b3f5556231f2359c6b5bb98c`. Upload and public playback are pending authorization.


## Recorded hackathon submission

The 62-second English demo shows NVIDIA Q3 FY2027, a review bundle with 21
earnings cases, and two Micron scenarios whose receipts were restored from
Archil. The local upload file is
`out/night-desk-hackathon-demo-21-cases-captioned.mp4`.
Its SHA-256 is `230654717147209410877bce8ee2819c4467fdb99e5f3aca20af4b3ad0757b17`.

- [Exact code shown in the recording](https://github.com/aleksarriola-max/night-desk/tree/e1a0e23e116ad773d1626bb0bc5f04c3280eaab9)
- [Verified bundle shown in the recording](https://github.com/aleksarriola-max/night-desk/actions/runs/48995767447/artifacts/16625489718)
- [Current 53-case research branch](https://github.com/aleksarriola-max/night-desk/tree/codex/nvidia-earnings-replay)

The upload description is in `out/hackathon-youtube-21-cases.md` and the
entry copy is in `out/hackathon-x-21-cases.txt`. Both point to the exact
recorded revision. The current research branch adds case evidence after
the recording. GitHub Actions asks reviewers to sign in to download the
verified bundle.

### Reproduce the recorded case without an account

[Download the exact source ZIP](https://codeload.github.com/aleksarriola-max/night-desk/zip/e1a0e23e116ad773d1626bb0bc5f04c3280eaab9)
and extract it, or clone the pinned revision with the commands below.
For the ZIP, open a terminal in the extracted directory and start with
`python -m pip install -r requirements.txt`.

```bash
git clone https://github.com/aleksarriola-max/night-desk.git
cd night-desk
git checkout --detach e1a0e23e116ad773d1626bb0bc5f04c3280eaab9
python -m pip install -r requirements.txt
python scripts/build_replays.py out/judge-replay --local
```

Open `out/judge-replay/index.html` for the NVIDIA timeline and
`out/judge-replay/compare.html` for the 21-case comparison. The build uses the
committed case inputs. The README inside the pinned checkout still links to
an earlier review. Use the exact revision and artifact above for this recording.
The two archived Micron seals and independent source
receipts are available in the GitHub Actions ZIP above.

The original ZIP has SHA-256
`377fe31ad49f00d28fc4b5d80563ab79ffe6237d07f70d5a19b09b9794bc85eb`.
From the pinned checkout, verify an extracted copy with:

```bash
python scripts/replay_bundle.py verify path/to/extracted-zip --seal-registry examples/upcoming/verified-seals.json
```

The expected inventory is 150 files, including both registered seals. Open
`review.html` in the verified directory to browse the recorded package.
A fresh, unauthenticated download of the pinned source on December 13
reproduced the case registry, walk-forward scores, threshold results and
research checkpoints as JSON values. The pinned verifier checked all 150
files and both Micron receipts in the submission bundle. The rebuild can
use different line endings. The manifest verifies the submitted files
byte for byte.

### Reproduce the current review without an account

In the [current source on main](https://github.com/aleksarriola-max/night-desk/tree/main),
run `python scripts/build_replays.py out/judge-current --local --with-pinned-seals` after
installing the requirements. Open `out/judge-current/review.html` for 53 cases and
both pinned Micron seal receipts. This source build verifies the seals against
the registry and matches the stock and Nasdaq Composite closing rows, dates,
and returns for every case to the retained market receipt. The Actions workflow also compares the public copies with the
receipts recovered from Archil.

[Browse the pinned seal receipts in the public repository](https://github.com/aleksarriola-max/night-desk/tree/89e06656eb0b890cdb1e814651a8a087470ca313/examples/upcoming).
The [53-case verification run](https://github.com/aleksarriola-max/night-desk/actions/runs/49088539496)
includes the receipt restoration and the independent source checks.
The [scheduled run on main](https://github.com/aleksarriola-max/night-desk/actions/runs/49055041236)
records an unattended refresh of all 20 tracked tickers.

### Submission status

The YouTube upload and X entry are pending approval. Once the upload is
authorized, set it to Unlisted and verify playback from a signed-out
session. The entry draft needs the resulting YouTube URL. Archive the
published X link once posting is authorized and verified.

The X post is the contest entry and is due December 14 at 11:59 p.m. Pacific
(December 15 at 2:59 a.m. Eastern). The Proof-first entry uses the pinned public
repository revision linked in its recording section. Keep that code link when replacing
`<YOUTUBE_URL>` in the draft. Check that the published post contains both links,
`@archildata`, `#ArchilHolidayHack` and `#Archil`. Contest signup in the Archil console is
still unconfirmed. [Official rules](https://archil.com/holiday-hackathon)

### Keyboard review of the current bundle

An automated Edge comparison used the same 24 cases and two archived Micron
seals before and after adding review shortcuts. It counted Tab presses from
`review.html` through each task. Links were opened with Enter, and the source
task ended with the cited publisher page link focused.

| Task | Before | With shortcuts |
| --- | ---: | ---: |
| Open the earnings comparison | 1 | 1 |
| Reach NVIDIA Q3’s publisher citation for the growth outlook | 35 | 4 |
| Open the first Micron seal and confirm its $38.15 reference | 19 | 5 |

The counts matched at 320 and 1440 pixels. The 81 HTML pages in each build
fit both widths without horizontal page overflow. These are automated
navigation measurements. The recording still points to its pinned 21-case revision.

## Optional live demonstration

### Before recording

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

Seed a fresh demo disk before filming so the recorded run starts from the intended cutoff.

**Recommended showcase seed (tested Dec 12 on real data).** Seeding before Nov 24 and watching eight names makes the live run catch a real
$122M open-market purchase by a Palantir director, a 10-Q risk-language rewrite at NVIDIA, officer-change 8-Ks, and four earnings prints with consensus moves
(25 verified changes, 0 dropped). Use a fresh disk name for the filmed take, because a live run consumes the news:

```bash
W=PLTR,NVDA,LULU,COST,CIEN,RH,MSTR,ACN
python -m nightdesk.cli --disk nightdesk-film run --watchlist $W --as-of 2026-11-23 --seed-estimates 7 --shards 4   # seed, do NOT film
python -m nightdesk.cli --disk nightdesk-film run --shards 4 --site                                              # the filmed run (about 35 s)
python -m nightdesk.cli --disk nightdesk-film packet PLTR                                                         # then show the research packet
```

### Alternate 90-second live script

| Time | On screen | Say |
|---|---|---|
| 0:00 | Title card: *Night Desk*, "the lamp stays on, the disk remembers" | "Night Desk is an overnight analyst agent. The agent forgets everything every night. Its memory is an Archil disk." |
| 0:08 | GitHub Actions: verified integration and the manual night shift | "A fresh VM runs the shift. Its research state lives on Archil." |
| 0:15 | Terminal: `nightdesk run --site` (speed ramp the 15 s wait) | "Twenty companies, sharded across parallel Archil microVMs, each with the same disk mounted. EDGAR filings and earnings estimates in, diff out." |
| 0:30 | Brief in the browser: hero "N things changed", scroll the paper | "Only what changed: a new 5.02 officer departure, 98 rewritten paragraphs of NVIDIA's risk factors, an estimate revision." |
| 0:42 | Open an evidence stamp → source and line are visible | "Every claim links to the exact line on the disk. No claim without evidence." |
| 0:50 | Earnings setup card: range bar, surprise strip, revision trail | "Earnings setup from the company's own surprise history. n shown, never a forecast. And a revision trail that only a persistent disk can keep." |
| 1:05 | Terminal: `nightdesk run` again → "No changes." | "Run it again: the research archive stays the same, and the run log records the check." |
| 1:12 | Terminal: edit one char in a stored filing via `disk.exec`, `nightdesk verify` → FAILED, claim named | "And the verifier re-derives every claim. Change one character in the corpus and it catches it." |
| 1:22 | README section "What breaks without Archil" | "Without the disk there is no corpus, no revision trail, no diff, no proof. That is the product." |
| 1:30 | End card: repo link, `@archildata` `#ArchilHolidayHack` | |

Tips: record at 1080p; terminal font 18pt+; keep the brief page zoomed to ~110%; show the workflow event alongside the verified result.

## What the page shows (design notes)

`DESIGN.md`: dark lamp-lit stage, cream paper brief, coral evidence stamps, serif display type. Read-only static HTML generated from the verified claims; no backend.

## Alternate X copy for the live demonstration

Draft (fits 280 chars with two links):

> Night Desk uses @archildata to verify earnings research overnight. Watch Archil keep the last committed brief visible during a failed publication, then publish the new brief on retry.
> Repo: <GITHUB_URL>
> Demo: <YOUTUBE_URL>
> #ArchilHolidayHack #Archil

Attach a screenshot of the brief page. Post **hours** before the deadline, not minutes. Tag teammates if any.

## Alternate live video metadata

- Title: `Night Desk: an overnight analyst agent whose memory is an Archil disk (#ArchilHolidayHack)`
- Visibility: Public or Unlisted (anyone with the link can watch).
- Description: open with the pitch and the repository link. Mention the Archil disk, fresh exec microVMs, recovery demo, and both tags, `#ArchilHolidayHack` and `#Archil`.

## Submission checklist

- [ ] Joined at archil.com/holiday-hackathon (GitHub/Google sign-in) so credits land
- [ ] Public GitHub repo with README (Archil use explained)
- [ ] `.env` is NOT committed (it is gitignored; rotate the Archil key after Dec 22)
- [ ] Public/unlisted YouTube demo
- [ ] X post with repo + video links, `@archildata`, `#ArchilHolidayHack`, `#Archil`, live before 11:59 PM PT Dec 14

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
