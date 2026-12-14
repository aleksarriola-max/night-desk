"""Render the public Archil experiment from included measurements."""
from decimal import Decimal
from hashlib import sha256
from html import escape
from statistics import median


ARCHIL_RECEIPT_RUNS = {
    "7ffaadc1dd630c56ac589863f65c4be5bf02d1a1608fe6c97d9a4475bdb7b602": 49196172877,
    "b74b7c73c48b11b4fff7f68aed137fb5d5687dd235751c081bf1bf73aaf780b9": 49284560718,
    "9b0103c343e68f308edca97c0b275b62eb33837a189b9def8f985d6a8b77226e": 49218427533,
    "913f1855b58ceb01808b0f48ff7e50718347d2d8bb18aeb83744760421715185": 49174360864,
    "29e6c627ffbaa2988dd3afcec147755ad455516acf40a99b3112a671ada96c4b": 49173989526,
}


def receipt_run(document):
    run = ARCHIL_RECEIPT_RUNS.get(sha256(document).hexdigest())
    return f"https://github.com/aleksarriola-max/night-desk/actions/runs/{run}" if run else ""


def scheduled_night_evidence(receipt, run_url):
    workflow = receipt["workflow"]
    timestamp = escape(receipt["report_timestamp"])
    sources = receipt["source_coverage"]
    transcripts = receipt["transcripts"]
    coverage = " · ".join(
        f'{label} {sources[source]["confirmed"]}/{sources[source]["attempted"]}'
        for source, label in (("filings", "SEC filings"), ("earnings", "earnings"), ("insiders", "insider filings"))
    )
    artifact_url = f'{run_url}/artifacts/{receipt["artifact_id"]}'
    return (
        '<section class="nd-card nd-proof" id="scheduled-night-evidence" tabindex="-1">'
        '<h2>What did a scheduled night shift do?</h2>'
        f'<p>Archil report <time datetime="{timestamp}">{timestamp}</time>. '
        f'<strong>{receipt["ticker_count"]} tracked companies</strong> · {coverage}.</p>'
        f'<p>{receipt["verified_changes"]} verified changes and no new brief with changes. '
        f'The separate call-evidence check verified {transcripts["verified"]} of {transcripts["planned"]} planned locators.</p>'
        f'<p>GitHub reports a scheduled event with cron <code>{escape(workflow["schedule_cron"])}</code> (UTC). '
        'The timestamp above records the result from Archil.</p>'
        f'<p><a href="{escape(artifact_url)}">Open the archived Actions report</a> · '
        '<a href="scheduled-night-archil.json" download>Download this summary and its source hashes</a></p></section>'
    )


def reader_visibility_repeat(repeat, run_url, original=None):
    mounted = repeat["readers"]["mounted"]
    api = repeat["readers"]["api"]
    run_link = f' · <a href="{escape(run_url)}">Open the repeat workflow run</a>' if run_url else ""
    comparison = ""
    if original:
        rows = "".join(
            f'<tr><th scope="row">{label}</th><td>{original["readers"][key]["first_new_ms"] / 1000:.3f} s</td>'
            f'<td>{repeat["readers"][key]["first_new_ms"] / 1000:.3f} s</td></tr>'
            for key, label in (("mounted", "Fresh microVM"), ("api", "Archil S3 API"))
        )
        comparison = (
            '<div class="nd-table"><table><caption>First observed new brief after recovery dispatch</caption>'
            '<thead><tr><th scope="col">Reader</th><th scope="col">First trial</th>'
            '<th scope="col">Repeat trial</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>'
            '<p>Each cell is one observed read. The samples include client polling and transport time.</p>'
            '<p><a href="#reader-visibility">Return to the first trial and its briefs</a></p>'
        )
    return (
        '<section class="nd-card nd-proof" id="reader-visibility-repeat" tabindex="-1"><h2>Repeat on a temporary Archil disk</h2>'
        f'<p>During the interruption both readers returned <code>{escape(mounted["during_failure"]["brief"]["path"])}</code>. '
        f'The first reads of <code>{escape(mounted["after_retry"]["brief"]["path"])}</code> after recovery dispatch were '
        f'<strong>{mounted["first_new_ms"] / 1000:.3f} s</strong> on a fresh microVM and '
        f'<strong>{api["first_new_ms"] / 1000:.3f} s</strong> through the S3 API.</p>' + comparison +
        '<p>Archil confirmed removal of the temporary disk after the trial. '
        f'<a href="brief-reader-visibility-repeat.json" download>Download the repeat receipt</a>{run_link}</p></section>'
    )


def reader_visibility(receipt, *, first_receipt_url="", has_repeat=False):
    rows = []
    observations = []
    for key, label in (("mounted", "Mounted disk · fresh microVM"), ("api", "Archil S3 API")):
        reader = receipt["readers"][key]
        old = reader["during_failure"]["brief"]
        new = reader["after_retry"]["brief"]
        rows.append(
            f'<tr><th scope="row">{label}</th><td>Previous brief <code>{escape(old["sha256"][:10])}</code></td>'
            f'<td>{reader["first_new_ms"] / 1000:.3f} s <code>{escape(new["sha256"][:10])}</code></td>'
            f'<td>{(receipt["fault_hold_ms"] + reader["first_new_ms"]) / 1000:.3f} s</td>'
            f'<td>{len(reader["polls"])} recovery probes</td></tr>'
        )
        for number, probe in enumerate(reader["polls"], 1):
            digest = probe["brief"]["sha256"]
            state = "Recovered brief" if digest == new["sha256"] else "Previous brief"
            observations.append(
                f'<tr><th scope="row">{label} · {number}</th>'
                f'<td>{probe["start_ms"] / 1000:.3f}</td><td>{probe["result_ms"] / 1000:.3f}</td>'
                f'<td>{state} <code>{escape(digest[:10])}</code></td></tr>'
            )
    mounted = receipt["readers"]["mounted"]
    api = receipt["readers"]["api"]
    previous = escape(mounted["during_failure"]["brief"]["path"])
    recovered = escape(mounted["after_retry"]["brief"]["path"])
    staged = escape(receipt["staged_sha256"][:10])
    links = ['<a class="nd-stamp" href="brief-reader-visibility.json" download>Download reader timeline and full hashes</a>']
    if first_receipt_url:
        links.append(f'<a href="{escape(first_receipt_url)}">Open the pinned first receipt</a>')
    if has_repeat:
        links.append('<a href="#reader-visibility-repeat">Compare with the repeat trial</a>')
    demo = (
        '<div class="nd-grid nd-two" aria-label="Recorded publication walkthrough">'
        '<details class="nd-card" open><summary>1 · Interrupt publication</summary>'
        '<p>The publisher stopped after writing the run log, with the publication journal still open. '
        'Both readers still opened the previous committed brief.</p>'
        f'<p>Interrupted draft <code>{staged}</code> did not appear in the recorded reads.</p>'
        f'<p><code>{previous}</code></p>'
        '<details><summary>Open the brief readers saw during the fault</summary>'
        f'<pre>{escape(receipt["briefs"]["previous"])}</pre></details></details>'
        '<details class="nd-card"><summary>2 · Retry and recover</summary>'
        '<p>First reads of the new brief, measured from recovery dispatch.</p>'
        f'<ul><li>Fresh microVM · <strong>{mounted["first_new_ms"] / 1000:.3f} s</strong></li>'
        f'<li>Archil S3 API · <strong>{api["first_new_ms"] / 1000:.3f} s</strong></li></ul>'
        f'<p><code>{recovered}</code></p>'
        '<details><summary>Open the recovered brief</summary>'
        f'<pre>{escape(receipt["briefs"]["recovered"])}</pre></details></details></div>'
    )
    return (
        '<section class="nd-card nd-proof" id="reader-visibility" tabindex="-1" aria-labelledby="reader-visibility-heading"><div class="nd-label">Publication visibility · controlled experiment</div>'
        '<h2 id="reader-visibility-heading">What did the reader see?</h2>'
        '<p>Both readers showed the previous committed brief while the interrupted version was staged. '
        'They each saw one new complete brief after recovery, and it stayed unchanged after a repeat.</p>'
        + demo +
        '<div class="nd-table nd-reader-table" tabindex="0" role="region" aria-labelledby="reader-recovery-summary">'
        '<table><caption id="reader-recovery-summary">Publication recovery by reader</caption>'
        '<thead><tr><th scope="col">Reader</th><th scope="col">During the fault</th>'
        '<th scope="col">First new result after recovery dispatch</th><th scope="col">Since fault observed</th>'
        '<th scope="col">Samples</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
        '<details><summary>Inspect each recovery probe</summary>'
        f'<p>Configured delay between probes: {receipt["poll_interval_seconds"]:g} s. '
        'Each row gives elapsed seconds on the client clock since recovery dispatch.</p>'
        '<div class="nd-table nd-reader-table" tabindex="0" role="region" aria-labelledby="reader-recovery-probes">'
        '<table><caption id="reader-recovery-probes">Observed reader results during recovery</caption>'
        '<thead><tr><th scope="col">Reader · probe</th><th scope="col">Started (s)</th>'
        '<th scope="col">Returned (s)</th><th scope="col">Committed brief read</th></tr></thead>'
        f'<tbody>{"".join(observations)}</tbody></table></div></details>'
        '<p>Times use the same client clock. They include the probe and transport latency, and the mounted reader '
        'also includes fresh microVM startup. They are observations at sampled times, not the exact instant the '
        'server committed or a browser refreshed. The test uses a synthetic filing.</p>'
        f'<p>{" · ".join(links)}</p>'
        '</section>'
    )


def incremental_replay(receipt):
    rows = []
    partial_totals = {}
    case_count = len(receipt["inputs"]["unchanged"])
    for scenario, label in (("unchanged", "No changes"), ("partial", "Partial update")):
        for workers in (1, 4):
            samples = [row for row in receipt["samples"]
                       if row["scenario"] == scenario and row["configured_workers"] == workers]
            first = samples[0]
            if scenario == "partial":
                partial_totals[workers] = median(row["total_seconds"] for row in samples)
                reused = first["reused"]
                reprocessed = first["reprocessed"]
            timings = "".join(f'<td>{median(row[key] for row in samples):.3f} s</td>'
                              for key in ("detect_seconds", "replay_seconds", "verify_seconds", "total_seconds"))
            rows.append(f'<tr><th scope="row">{label} · {workers}</th><td>{first["active_workers"]}</td>'
                        f'<td>{first["reused"]}</td><td>{first["reprocessed"]}</td>{timings}</tr>')
    gain = (
        "Four workers did not reduce median total time in this sample."
        if partial_totals[4] >= partial_totals[1] else
        "Four workers reduced median total time in this sample."
    )
    return (
        '<section class="nd-card nd-proof" id="incremental-replay" tabindex="-1"><div class="nd-label">Incremental Night Desk replay · Archil</div>'
        '<h2>What work did Night Desk skip?</h2>'
        f'<p><strong>{reused} reused · {reprocessed} reprocessed</strong> in the partial update.</p>'
        f'<meter min="0" max="{case_count}" value="{reused}" aria-label="Cases reused in partial update">'
        f'{reused} of {case_count}</meter>'
        f'<p>{gain} Median totals were {partial_totals[1]:.3f} s with one worker '
        f'and {partial_totals[4]:.3f} s with four.</p>'
        f'<p>{case_count} cases on a prewarmed cache. For the partial update, '
        f'{len(receipt["changed_cases"])} closing-price inputs change by a synthetic $0.01 in the test corpus.</p>'
        '<details><summary>Compare all worker configurations and phases</summary>'
        '<div class="nd-table"><table><caption>Median wall time by phase, including fresh exec overhead</caption>'
        '<thead><tr><th scope="col">Scenario · configured workers</th><th scope="col">Started</th>'
        '<th scope="col">Reused</th><th scope="col">Reprocessed</th><th scope="col">Detect</th>'
        '<th scope="col">Replay + write</th><th scope="col">Verify + commit</th><th scope="col">Total</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        '<p>Detection rehashes all inputs. Reused results are reread and checked without running their replay again. '
        'Every complete result matches a separate full recomputation. Corpus upload and cache seeding are outside '
        'the timed phases. Phase medians are measured separately.</p></details>'
        '<p><a class="nd-stamp" href="archil-incremental-replay.json" download>Download trials and hashes</a></p></section>'
    )


def workload_phase_chart(samples):
    phases = (
        ("detect", "Detect", "detect_seconds"),
        ("replay", "Replay + write", "replay_seconds"),
        ("verify", "Verify + commit", "verify_seconds"),
    )
    selected = {}
    for sample in samples:
        if sample["scenario"] in {"partial", "full"}:
            selected.setdefault((sample["scenario"], sample["configured_workers"]), sample)
    if not selected:
        return ""
    scale = max(max(sample["total_seconds"], sum(sample[key] for _, _, key in phases))
                for sample in selected.values())
    if scale <= 0:
        return ""
    legend = "".join(f'<li><span class="nd-phase-{token}" aria-hidden="true"></span>{label}</li>'
                     for token, label, _ in phases)
    bars = []
    for scenario, label in (("partial", "Eight edits"), ("full", "53 edits")):
        for workers in (1, 4):
            sample = selected.get((scenario, workers))
            if not sample:
                continue
            breakdown = ", ".join(f'{label} {sample[key]:.3f} seconds' for _, label, key in phases)
            segments = "".join(f'<span class="nd-phase-{token}" style="width:{sample[key] * 100 / scale:.3f}%"></span>'
                               for token, _, key in phases)
            bars.append(
                f'<li><span>{label} · {workers} {"worker" if workers == 1 else "workers"}</span>'
                f'<div class="nd-phase-track" role="img" aria-label="{breakdown}">{segments}</div>'
                f'<strong>{sample["total_seconds"]:.3f} s</strong></li>'
            )
    return (
        '<figure class="nd-phase-chart"><figcaption>Wall time by phase</figcaption>'
        '<p>First recorded sample for each shown configuration. Scale shared across bars.</p>'
        f'<ul class="nd-phase-key">{legend}</ul><ol class="nd-phase-bars">{"".join(bars)}</ol></figure>'
    )


def incremental_sweep(receipt, run_url=""):
    provenance = f'<p><a href="{escape(run_url)}">Open the original Archil run</a></p>' if run_url else ""
    labels = {"unchanged": "Warm · unchanged", "single": "Warm · one edit",
              "partial": "Warm · eight edits", "full": "Warm · full update", "cold": "Cold · unchanged input"}
    rows = []
    for sample in receipt["samples"]:
        read = sum(worker["input_bytes"] for worker in sample["workers"])
        written = sum(worker["output_bytes"] for worker in sample["workers"])
        timings = "".join(f'<td>{sample[key]:.3f}</td>' for key in
                          ("detect_seconds", "replay_seconds", "verify_seconds", "total_seconds"))
        rows.append(
            f'<tr><th scope="row">{labels[sample["scenario"]]} · {sample["configured_workers"]}</th>'
            f'<td>{sample["reused"]}</td><td>{sample["reprocessed"]}</td>{timings}'
            f'<td>{read:,}</td><td>{written:,}</td></tr>'
        )
    totals = {(case, count): median(row["total_seconds"] for row in receipt["samples"]
                                    if row["scenario"] == case and row["configured_workers"] == count)
              for case in ("unchanged", "partial", "full") for count in (1, 4)}
    unchanged = next(row for row in receipt["samples"] if row["scenario"] == "unchanged")
    partial = next(row for row in receipt["samples"] if row["scenario"] == "partial")
    return (
        '<section class="nd-card nd-proof" id="incremental-workload-sweep">'
        '<h2>How does incremental replay behave as the workload changes?</h2>'
        '<p>We used the same 53 cases and compared one and four configured workers. '
        'The warm runs started with a verified cache. The cold runs started without reusable results. '
        'Every output matched an independent full replay.</p>'
        '<p>These are individual observations from a one-pass pilot. Byte counts cover replay workers only. '
        'They exclude corpus staging, planning and verification reads.</p>'
        f'<p>With no changes, both configurations reused {unchanged["reused"]} cases and launched no replay workers. '
        f'Total: <strong>{totals["unchanged", 1]:.3f} s</strong> with one configured worker and '
        f'<strong>{totals["unchanged", 4]:.3f} s</strong> with four.</p>'
        f'<p>With eight edits, both configurations reused {partial["reused"]} cases and replayed {partial["reprocessed"]}. '
        f'The total was <strong>{totals["partial", 1]:.3f} s</strong> with one worker '
        f'and <strong>{totals["partial", 4]:.3f} s</strong> with four. Replaying all 53 changed cases took '
        f'<strong>{totals["full", 1]:.3f} s</strong> with one worker and '
        f'<strong>{totals["full", 4]:.3f} s</strong> with four.</p>'
        + workload_phase_chart(receipt["samples"])
        + '<details><summary>Compare every workload and phase</summary>'
        '<p class="nd-proof-scroll-hint">Scroll across the table to see all phases and byte counts.</p>'
        '<div class="nd-table nd-workload-table" tabindex="0" role="region" aria-label="Incremental workload measurements">'
        '<table>'
        '<caption>One-pass timings in seconds and worker I/O in bytes</caption><thead><tr>'
        '<th scope="col">Workload · workers configured</th><th scope="col">Reused</th><th scope="col">Reprocessed</th>'
        '<th scope="col">Detect</th><th scope="col">Replay + write</th><th scope="col">Verify + commit</th>'
        '<th scope="col">Total</th><th scope="col">Input bytes</th><th scope="col">Output bytes</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>'
        '<p><a href="archil-incremental-sweep.json" download>Download the workload receipt</a></p>'
        + provenance + '</section>'
    )


def incremental_sweep_repeat(receipt, run_url):
    samples = {(row["scenario"], row["configured_workers"]): row for row in receipt["samples"]}
    lines = []
    for scenario, label in (("unchanged", "Unchanged"), ("partial", "Eight edits"), ("full", "All 53 changed")):
        one, four = samples[scenario, 1], samples[scenario, 4]
        lines.append(
            f'<li><strong>{label}</strong> · {one["reused"]} reused, {one["reprocessed"]} replayed. '
            f'{one["total_seconds"]:.3f} s with one configured worker and '
            f'{four["total_seconds"]:.3f} s with four.</li>'
        )
    labels = {"unchanged": "Warm · unchanged", "single": "Warm · one edit",
              "partial": "Warm · eight edits", "full": "Warm · full update", "cold": "Cold · unchanged input"}
    rows = []
    for sample in receipt["samples"]:
        timings = "".join(f'<td>{sample[key]:.3f}</td>' for key in
                          ("detect_seconds", "replay_seconds", "verify_seconds", "total_seconds"))
        rows.append(
            f'<tr><th scope="row">{labels[sample["scenario"]]} · {sample["configured_workers"]}</th>'
            f'<td>{sample["active_workers"]}</td><td>{sample["reused"]}</td><td>{sample["reprocessed"]}</td>'
            f'{timings}</tr>'
        )
    return (
        '<section class="nd-card nd-proof" id="incremental-workload-repeat" tabindex="-1">'
        '<h2>Incremental replay on a second Archil disk</h2>'
        '<p>The input and output hashes matched the first pilot. Each configuration was measured once on this disk. '
        'Archil confirmed the temporary disk was removed.</p>'
        f'<ul>{"".join(lines)}</ul>'
        '<details><summary>Inspect repeat phases and active workers</summary>'
        '<div class="nd-table nd-workload-table" tabindex="0" role="region" aria-label="Repeat workload measurements">'
        '<table><caption>Second Archil disk · measured wall time</caption><thead><tr>'
        '<th scope="col">Workload · configured workers</th><th scope="col">Active workers</th>'
        '<th scope="col">Reused</th><th scope="col">Replayed</th><th scope="col">Detect (s)</th>'
        '<th scope="col">Replay and write (s)</th><th scope="col">Verify and commit (s)</th><th scope="col">Total (s)</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>'
        '<p><a href="archil-incremental-sweep-repeat.json" download>Download the repeat workload receipt</a>'
        + (f' · <a href="{escape(run_url)}">Open the repeat Archil run</a>' if run_url else "")
        + '</p></section>'
    )


def micron_fork_comparison(receipt):
    reference = receipt["eps_reference"]
    rows = []
    details = []
    for fork in receipt["forks"]:
        result = fork["result"]
        name = "Above reference" if result["branch"] == "above" else "Below reference"
        stock = result["historical_stock_range_pct"]
        relative = result["historical_relative_range_pp"]
        stock_label = "Insufficient history"
        if stock:
            low, high = map(Decimal, stock)
            stock_label = f"{low:+.2f}% to {high:+.2f}%"
        relative_label = "Insufficient history"
        if relative:
            low, high = map(Decimal, relative)
            relative_label = f"{low:+.2f} to {high:+.2f} pp"
        rows.append(
            f'<tr><th scope="row">{name}</th><td>${escape(result["hypothetical_eps"])}</td>'
            f'<td>{Decimal(result["surprise_pct"]):+.2f}%</td><td>{result["historical_observations"]}</td>'
            f'<td>{stock_label}</td><td>{relative_label}</td></tr>'
        )
        directions = result["historical_stock_directions"]
        context = (f'{directions["up"]} rose and {directions["down"]} fell at the next regular close.'
                   if result["historical_observations"] else
                   'The exact sealed cohort has no comparable meet-or-miss cases. No range is estimated.')
        details.append(
            f'<details><summary>{name} · evidence</summary><p>{context}</p>'
            f'<p>Fork boot <strong>{fork["boot_wall_seconds"]:.3f} s</strong> · '
            f'Scenario evaluation <strong>{fork["analysis_wall_seconds"]:.3f} s</strong> · '
            f'Output SHA-256 <code>{escape(fork["output_sha256"][:12])}…</code></p></details>'
        )
    return (
        '<section class="nd-card nd-proof" id="micron-checkpoint-forks" tabindex="-1" aria-labelledby="micron-checkpoint-heading"><div class="nd-label">Micron · Q1 FY2027 · Two hypothetical EPS inputs</div>'
        '<h2 id="micron-checkpoint-heading">One Micron checkpoint, two scenarios</h2>'
        f'<p>Both forks use the sealed <strong>${escape(reference["value"])} adjusted diluted EPS</strong> '
        f'guidance midpoint. <a href="{escape(reference["url"], quote=True)}">Micron guidance</a></p>'
        '<p class="nd-proof-scroll-hint">Scroll across the table to compare returns.</p>'
        '<div class="nd-table nd-fork-table" tabindex="0" role="region" aria-label="Micron fork comparison">'
        '<table><caption>Historical middle 50% of next-close returns</caption>'
        '<thead><tr><th scope="col">Fork</th><th scope="col">Hypothetical EPS</th><th scope="col">Vs. midpoint</th>'
        '<th scope="col">Comparable cases</th><th scope="col">Stock return (%)</th>'
        '<th scope="col">Excess return vs. Nasdaq (pp)</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>{"".join(details)}'
        f'<p>Checkpoint fingerprint <code>{escape(receipt["checkpoint_sha256"][:12])}…</code>. '
        'Both forks read the identical seal. Each kept its own output after the sibling ran. '
        'The parent still had the original seal and no scenario output.</p>'
        '<p><a class="nd-stamp" href="micron-scenario-forks.json" download>Download the fork receipt and full hashes</a> '
        '<a class="nd-stamp" href="sealed.html">Open the pre-release seal</a></p></section>'
    )


def micron_recovery(receipt, run_url=""):
    provenance = f'<p><a href="{escape(run_url)}">Open the original Archil run</a></p>' if run_url else ""
    result = receipt["recovery"]
    output = escape(result["restored_output_sha256"][:12])
    sibling = escape(result["sibling_after_sha256"][:12])
    return (
        '<section class="nd-card nd-proof" id="micron-fork-recovery">'
        '<h2>Can one Micron fork recover independently?</h2>'
        '<p>We stopped the above-guidance fork, read the below-guidance result while its sibling was stopped, '
        'and started a replacement from the same paused checkpoint. The replacement reproduced the original '
        'output bytes. The below-guidance result kept its hash throughout, and the parent seal stayed intact.</p>'
        '<dl>'
        f'<dt>Stop acknowledged</dt><dd>{result["stop_wall_seconds"]:.3f} s</dd>'
        f'<dt>Replacement fork started</dt><dd>{result["restored_boot_wall_seconds"]:.3f} s</dd>'
        f'<dt>Replacement evaluation</dt><dd>{result["restored_analysis_wall_seconds"]:.3f} s</dd>'
        f'<dt>Reproduced output</dt><dd><code>{output}…</code></dd>'
        f'<dt>Surviving sibling output</dt><dd><code>{sibling}…</code></dd>'
        '</dl><p>One controlled stop in a scratch sandbox. Times include client calls.</p>'
        '<a class="nd-stamp" href="micron-fork-recovery.json" download>Download the recovery receipt</a>'
        + provenance + '</section>'
    )


def first_reader_receipt_source(document):
    if sha256(document).hexdigest() != "760d1506cf5461b82109cb7f1b7cf272383f9a9695c7b7cc71c3513b0f0fb7c1":
        return ""
    return ("https://github.com/aleksarriola-max/night-desk/blob/12946278dffead38fca092eca99f9cbfaa556403/"
            "docs/evidence/brief-reader-visibility.json")


def experiment(recovery, benchmark, checkpoint, visibility=None, incremental=None, *, first_receipt_url="", has_repeat=False):
    sections = [reader_visibility(visibility, first_receipt_url=first_receipt_url, has_repeat=has_repeat)] if (
        visibility and visibility.get("status") == "passed"
    ) else []
    if incremental and incremental.get("backend") == "archil":
        sections.append(incremental_replay(incremental))
    if recovery.get("confirmed_from_archil"):
        steps = [
            ("Interrupt", "The test exits while the publication journal is still pending.",
             recovery.get("interrupt_wall_seconds")),
            ("Read", "Night Desk rejects the interrupted attempt as uncommitted.", None),
            ("Recover", "Another mounted execution confirms a new committed run.",
             recovery.get("recovery_wall_seconds")),
            ("Retry", "The repeat publishes nothing new. A competing publisher is rejected.", None),
        ]
        stages = "".join(
            f'<details{" open" if index == 0 else ""}><summary>{title}</summary><p>{description}'
            + (f' Observed wall time <strong>{seconds:.3f} s</strong>.' if seconds is not None else "")
            + '</p></details>' for index, (title, description, seconds) in enumerate(steps)
        )
        digest = recovery.get("confirmed_brief_sha256")
        checksum = (f'<p>Confirmed brief SHA-256 <code>{escape(digest[:8])}…{escape(digest[-4:])}</code>. '
                    'Open the receipt for the complete hash.</p>') if digest else ""
        sections.append('<section class="nd-card nd-proof"><h2>Replay a recovery</h2>' + stages + checksum
                        + '<p><a class="nd-stamp" href="publication-recovery-receipt.json">Recovery receipt</a></p></section>')
    if benchmark.get("backend") == "archil":
        samples = benchmark["samples"]
        series = {workers: [row["wall_seconds"] for row in samples if row["workers"] == workers] for workers in (1, 4)}
        rows = "".join(
            f'<tr><th scope="row">{workers}</th><td>{len(times)}</td><td>{median(times):.3f} s</td>'
            f'<td>{min(times):.3f}–{max(times):.3f} s</td></tr>'
            for workers, times in series.items()
        )
        estimate = Decimal(benchmark["default_exec_calls"]) * Decimal("0.00005")
        sections.append(
            '<section class="nd-card nd-proof"><h2>One worker vs. four</h2>'
            f'<p>{len(benchmark["inputs"])} pinned earnings cases per run · {escape(benchmark["region"])} · '
            f'{benchmark["default_exec_calls"]} default-size exec calls for the matrix.</p>'
            '<p>Wall time includes worker dispatch, writing results and confirmation in a new mounted execution. '
            'It excludes staging the corpus. Both configurations matched the independently calculated result hash.</p>'
            f'<p>List-price estimate for these calls: ${estimate:.5f}. '
            'Storage, other jobs and account minimums are excluded. <a href="https://archil.com/pricing">Archil pricing</a></p>'
            '<div class="nd-table"><table><thead><tr><th>Workers</th><th>Samples</th><th>Median</th><th>Range</th>'
            f'</tr></thead><tbody>{rows}</tbody></table></div>'
            '<p><a class="nd-stamp" href="archil-replay-benchmark.json" download>Download all samples and hashes</a></p></section>'
        )
    if checkpoint.get("status") == "passed":
        fork_rows = "".join(
            f'<tr><th scope="row">{fork["workers"]}</th><td>{fork["boot_wall_seconds"]:.3f} s</td>'
            f'<td>{fork["replay_wall_seconds"]:.3f} s</td></tr>'
            for fork in checkpoint["forks"]
        )
        sections.append(
            '<section class="nd-card nd-proof"><h2>Two forks from one checkpoint</h2>'
            f'<p>Both scratch sandboxes started from the same checkpoint and matched the independent hash across '
            f'{checkpoint["input_count"]} cases. Each fork kept its own writes and the source remained unchanged.</p>'
            '<div class="nd-table"><table><thead><tr><th>Workers</th><th>Fork and boot</th><th>Replay and verify</th>'
            f'</tr></thead><tbody>{fork_rows}</tbody></table></div>'
            '<p>One trial per fork. These timings include sandbox startup and cannot be compared directly with the serverless table.</p>'
            '<p><a class="nd-stamp" href="archil-checkpoint-forks.json" download>Checkpoint experiment receipt</a></p></section>'
        )
    return "".join(sections)
