"""Render the public Archil experiment from included measurements."""
from decimal import Decimal
from html import escape
from statistics import median


def reader_visibility(receipt):
    rows = []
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
    previews = "".join(
        f'<details><summary>{label}</summary><pre>{escape(receipt["briefs"][key])}</pre></details>'
        for key, label in (("previous", "Open the brief readers saw during the fault"),
                           ("recovered", "Open the recovered brief"))
    )
    return (
        '<section class="nd-card nd-proof"><div class="nd-label">Publication visibility · controlled experiment</div>'
        '<h2>What did the reader see?</h2>'
        '<p>Both readers showed the previous committed brief while the interrupted version was staged. '
        'They each saw one new complete brief after recovery, and it stayed unchanged after a repeat.</p>'
        '<div class="nd-table"><table><thead><tr><th scope="col">Reader</th><th scope="col">During the fault</th>'
        '<th scope="col">First new result after recovery dispatch</th><th scope="col">Since fault observed</th>'
        '<th scope="col">Samples</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>{previews}'
        '<p>Times use the same client clock. They include the probe and transport latency, and the mounted reader '
        'also includes fresh microVM startup. They are observations at sampled times, not the exact instant the '
        'server committed or a browser refreshed. The test uses a synthetic filing.</p>'
        '<p><a class="nd-stamp" href="brief-reader-visibility.json" download>Download reader timeline and full hashes</a></p>'
        '</section>'
    )


def incremental_replay(receipt):
    rows = []
    for scenario, label in (("unchanged", "No changes"), ("partial", "Partial update")):
        for workers in (1, 4):
            samples = [row for row in receipt["samples"]
                       if row["scenario"] == scenario and row["configured_workers"] == workers]
            first = samples[0]
            timings = "".join(f'<td>{median(row[key] for row in samples):.3f} s</td>'
                              for key in ("detect_seconds", "replay_seconds", "verify_seconds", "total_seconds"))
            rows.append(f'<tr><th scope="row">{label} · {workers}</th><td>{first["active_workers"]}</td>'
                        f'<td>{first["reused"]}</td><td>{first["reprocessed"]}</td>{timings}</tr>')
    return (
        '<section class="nd-card nd-proof"><div class="nd-label">Incremental Night Desk replay · Archil</div>'
        '<h2>What work did Night Desk skip?</h2>'
        f'<p>{len(receipt["inputs"]["unchanged"])} cases on a prewarmed cache. For the partial update, '
        f'{len(receipt["changed_cases"])} closing-price inputs change by a synthetic $0.01 in the test corpus.</p>'
        '<div class="nd-table"><table><caption>Median wall time by phase, including fresh exec overhead</caption>'
        '<thead><tr><th scope="col">Scenario · configured workers</th><th scope="col">Started</th>'
        '<th scope="col">Reused</th><th scope="col">Reprocessed</th><th scope="col">Detect</th>'
        '<th scope="col">Replay + write</th><th scope="col">Verify + commit</th><th scope="col">Total</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        '<p>Detection rehashes all inputs. Reused results are reread and checked without running their replay again. '
        'Every complete result matches a separate full recomputation. Corpus upload and cache seeding are outside '
        'the timed phases. Phase medians are measured separately.</p>'
        '<p><a class="nd-stamp" href="archil-incremental-replay.json" download>Download trials and hashes</a></p></section>'
    )


def experiment(recovery, benchmark, checkpoint, visibility=None, incremental=None):
    sections = [reader_visibility(visibility)] if visibility and visibility.get("status") == "passed" else []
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
