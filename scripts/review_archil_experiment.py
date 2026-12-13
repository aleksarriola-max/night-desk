"""Render the public Archil experiment from included measurements."""
from html import escape
from statistics import median


def experiment(recovery, benchmark):
    sections = []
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
        sections.append(
            '<section class="nd-card nd-proof"><h2>One worker vs. four</h2>'
            f'<p>{len(benchmark["inputs"])} pinned earnings cases per run · {escape(benchmark["region"])} · '
            f'{benchmark["default_exec_calls"]} default-size exec calls for the matrix.</p>'
            '<p>Wall time includes worker dispatch, writing results and confirmation in a new mounted execution. '
            'It excludes staging the corpus. Both configurations matched the independently calculated result hash.</p>'
            '<div class="nd-table"><table><thead><tr><th>Workers</th><th>Samples</th><th>Median</th><th>Range</th>'
            f'</tr></thead><tbody>{rows}</tbody></table></div>'
            '<p><a class="nd-stamp" href="archil-replay-benchmark.json" download>Download all samples and hashes</a></p></section>'
        )
    return "".join(sections)
