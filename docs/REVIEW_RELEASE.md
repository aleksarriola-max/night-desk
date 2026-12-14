# Night Desk review and release verification

## Review bundle

Pull request CI builds the account-free review from the pinned examples and uploads the verified directory as `night-desk-account-free-review-<attempt>`. It also saves desktop and mobile screenshots of that build as `night-desk-review-screens-<attempt>`. Serve the directory over HTTP and open `hero.html` to preserve same-origin storage across routes.

```sh
python scripts/build_replays.py out/judge-current --local --with-pinned-seals
python scripts/replay_bundle.py verify out/judge-current --seal-registry examples/upcoming/verified-seals.json --require-training
python scripts/check_replay_accessibility.py out/judge-current
python scripts/check_review_journey.py out/judge-current --visual-output out/review-screens
python -m http.server 8000 --directory out/judge-current
```

The browser journey serves the bundle locally under the Pages path `/night-desk/review/` and checks ten routes for links that escape that prefix, script errors, and failed document or asset requests. It also exercises tab-only favorites, Tokyo calendar grouping, the Micron calendar download and Proof link, local-only scenario controls, Replay Practice and shared Compare selections. A browser context with JavaScript disabled checks the archived agenda and links to the static replay evidence. The layout pass checks eight routes at 320, 390, 768, 1280 and 1440 CSS pixels and reports per-route gzip sizes for inline scripts. The optional visual output captures mobile and desktop with a fixed clock and reduced motion. PR CI exercises true browser zoom and retains captures from the festive presentation used in the public review. Add `--browser-zoom` to check Chrome's actual 200% page zoom in a temporary profile. This optional pass requires full Chromium or an explicit `--chromium` executable with English browser settings. Archived Archil receipts verify without rerunning the experiments.

## Five-person usability review

Participants are independent test readers who try the product. A single-person project team can conduct these sessions.

Pin the commit and serve its verified review bundle over HTTP. Use a fresh browser profile per participant so prior watchlists, scenario practice and read history do not affect the session. Include phone and desktop sessions, and record the device and input method. Start at the landing page.

Give each participant these tasks without specifying where to click.

1. Follow Micron. Find its next scheduled call in the calendar and identify the issuer source and time zone.
2. Open Morning Brief. Find an EPS change and show the source that supports it.
3. Open the Micron scenario lab. Explain what was sealed, what is practice, and which result is still pending.
4. Compare two historical earnings events and explain what each axis measures.
5. Find the Proof evidence showing which brief remained available during the failed publication.

For each task record the participant code, commit, device, elapsed time, whether they completed it independently or with help, the action where they first got stuck, and their own explanation of the result. Record consent before any screen or audio recording. Keep participant notes out of the public repository. Capture reproducible steps for failures and rerun affected tasks after fixing them. Report the independent completion count for each task out of five, with any participant or task still missing stated explicitly. Automated browser runs supply functional evidence separately from these sessions.

## Nightly staging and publication

For a code-only rehearsal, dispatch CI on the review branch with **Rehearse carrying the public brief into the PR review without deploying** enabled. CI renders the Pages entry point, copies the currently served nightly state into the candidate, and reruns bundle and browser verification. The artifact is `night-desk-pages-preflight-<attempt>`. This rehearsal uses the account-free review and verifies the code upgrade path. The live Archil-backed release and public deployment retain their existing workflow gates.

To inspect the candidate locally, unzip the artifact and serve the extracted
directory under a parent directory as `night-desk`. Open `/night-desk/` in the
browser. The entry opens the cover for a new visitor and Tonight for a browser
with a saved watchlist. The manifest and seal checks apply to the `review/` subtree.

Use the CI step **Build and verify the Pages preflight from the account-free
review** to check which nightly state was carried forward. If it reports a
legacy brief, the rehearsal demonstrates that the existing public brief survives
the upgrade. A separate scheduled run with a structured report is required to
verify the production pairing of the promoted brief and its run report.
[Passing rehearsal with the Pages entry check](https://github.com/aleksarriola-max/night-desk/actions/runs/49293023774)

When both copies have structured state, the upgrade carries the newest verified
run and the newest complete brief independently. A staging candidate can
contain a newer partial run built from an older baseline. The public brief
survives that upgrade if it is newer than the complete brief in the candidate.
If those copies assign different snapshots to the same workflow run and
attempt, the upgrade fails before it rewrites the candidate.
The rehearsal checks the structured state and the archived brief against the
same public manifest. Morning Brief keeps the archived research available in
its own disclosure when structured reports are present.
After an authorized deployment, the Pages check compares both data files with
the staged bytes. Its error names the last file it could not verify so the
operator can identify a stale response.

The isolated EDGAR staging smoke covers the structured-state path. Its
December 14 receipt verified one filing change and marked the batch partial
because earnings and insider collection were skipped. The staged state records
that attempt in `latest_run` and leaves `latest_brief_run` empty. Chromium
opened Morning Brief from the Pages entry and checked that it reported the
absence of a complete nightly brief.
[Staging smoke and downloadable receipt](https://github.com/aleksarriola-max/night-desk/actions/runs/49294265365)

Pull requests run the offline review checks. All workflow installations use the Python 3.12 Linux constraints in `requirements-ci.txt`. The offline CI job checks the resolved dependency graph before running the repository gate. The live replay and CLI checks can be selected explicitly when dispatching CI on `main`. A push to `main` builds and verifies the Archil-backed release artifact. After publication is authorized, dispatch CI on `main` with **Publish this verified main revision to GitHub Pages** enabled. That dispatch reruns verification and the deployment consumes the artifact from that same execution. The publication input defaults to off. Nightly publication follows its separate promotion gate.

1. Find the successful Night Shift run ID and attempt and copy its public manifest SHA-256 from the run summary.
2. Select a successful CI run on main containing the verified Archil review. Run **Stage the nightly review** with its baseline ID and the Night Shift identifiers. The workflow uploads a staged bundle without deploying it.
3. Inspect Morning Brief and Tonight. The newest run can be partial while the last complete brief remains available. Check the rendered date, published state JSON and bundle manifest.
4. Approve publication only after staging passes. Nightly Pages promotion requires `NIGHTDESK_PUBLISH_NIGHTLY=true` and a successful verified CI bundle for the same commit. Code and nightly deployments use the same Pages concurrency group.
5. The production smoke check reads the deployed manifest before and after comparing the nightly state, HTML views and public feeds byte for byte. The workflow summary reports time from verification start and from the deployment request to the first successful probe. If a deployed release must be reversed, use the prior release’s source revision and make a copy of its verified code artifact. Run `python -m scripts.carry_pages_nightly_state <copy> --seal-registry examples/upcoming/verified-seals.json` at that revision and verify the candidate again before requesting deployment. This carries the current valid nightly state into the copy. Reverting the review leaves the Archil research archive intact.

For an operator check, open the **Public Morning Brief** section of the Night Shift summary. If promotion was skipped, it reports the gate that prevented it. If promotion failed, check whether the Pages deployment step or the subsequent public verification step failed before identifying the visible edition. After a verified promotion, open Morning Brief and compare the displayed edition with `latest_brief_run` in `nightly-state.json`. `latest_run` can advance during a quiet or partial turn while the reader continues to see the earlier brief. Record both run IDs and use the workflow's elapsed time as the time to the first verified Pages response.

The test suite stages complete review bundles with pinned seals and exercises the exact Pages reader over local HTTP. It checks the visible GitHub run ID and verifies that the previous brief remains available after a truncated artifact, a valid retry replaces it, and a late older artifact is rejected. The HTTP test also stages a prior code artifact with the current brief and checks that every original seal remains byte-for-byte unchanged. A separate case covers partial source coverage. CDN visibility and actual nightly timings still require an authorized run.

When Pages still serves the older nightly format, the code deployment carries forward a newer archived run after matching it to the Pages manifest and projecting it to the same public fields used in the review. The candidate is rebuilt and verified with the original pinned seals. A rehearsal on December 14 retained the archived December 12 brief and its six source-linked claims while preserving the newer December 13 run timestamp served by Pages.

## Micron release and market follow-up

Check the public announcement and planned regular-close window with `python scripts/advance_micron_review.py status --public --check-market`. The public status check neither opens the Archil disk nor certifies the seals. If both Nasdaq URL variants are unavailable, save the official Nasdaq HTML and supply it with `--calendar-document <path>`.

After EDGAR has published the qualifying exhibit and it is available in the verified archive, build the release review with `python scripts/advance_micron_review.py release out/micron-release --check-edgar`. With the correct closing rows available, use a different destination with `python scripts/advance_micron_review.py market out/micron-market --check-edgar`. Recheck each bundle with `python scripts/replay_bundle.py verify <destination> --seal-registry examples/upcoming/verified-seals.json --require-training`.

The release view shows the verified EPS and an explicit pending market window. The scored view retains the release receipt as well as the market receipt. These commands produce review artifacts. Publication requires its own authorization.

## Calendar and Archil experiments

The source integration workflow saves a calendar candidate with per-event diagnostics and lists confirmed, revised and retained calls in the run summary. It also retains NVIDIA’s transcript discovery output independently. Compare its revisions with the archived feed before including it with `--earnings-calendar`. A failed check retains the last known time. The importer refreshes known announcements and optionally searches bounded issuer indexes for new calls. An index with no usable announcements is recorded as such.

GitHub Actions refreshed the calendar on December 14 at 12:31 UTC. A subsequent Chrome source check reconfirmed all four announcements at the same times. The Accenture and Nike indexes yielded announcement links and no new events. Chrome could not retrieve usable index pages for Oracle or Micron, so the review reports those indexes as unavailable. [Earlier verified calendar candidate](https://github.com/aleksarriola-max/night-desk/actions/runs/49286723656/artifacts/16751098041)

The source integration workflow also checks the pinned AMD locators in the nightly transcript plan. The December 14 run verified all 14 locators against the official publisher PDFs in GitHub Actions. These results come from the source check and its local receipt store. [AMD source report](https://github.com/aleksarriola-max/night-desk/actions/runs/49286723656/artifacts/16748924774)

The manual Archil experiment workflow accepts one named experiment at a time. The fan-out and incremental benchmarks require the configured scratch disk. Experiments emit separate receipts. Fan-out checks removal of its generated scratch prefix even if staging or a worker fails, and writes a separate diagnostic on failure. Checkpoint and Micron forks record cleanup per scratch sandbox and require confirmed removal for a new passed receipt. The workflow retains available diagnostics, and Proof incorporates a receipt after verification and deliberate selection.

### Incremental workload pilot

The optional `incremental-sweep` checks a 53-case corpus with 0, 1, 8 and 53 synthetic closing-price edits and an explicitly cold cache. Each configuration compares one and four workers, verifies complete output hashes against a full replay, and records worker input and output byte counts alongside phase timings. The single-pass workflow is a pilot. Its measurements should be reported as individual observations, not as stable latency estimates. The scratch prefix is removed before the remote receipt is accepted.
