"""Presentation values shared by the nightly site and Actions summary."""


SOURCE_LABELS = {"filings": "SEC filings", "earnings": "Earnings data", "insiders": "Insider filings"}


def incomplete_source_rows(report):
    failures = report.get("source_failures", {})
    return [(label, ", ".join(sorted(failures[source])))
            for source, label in SOURCE_LABELS.items() if failures.get(source)]


def run_stage_rows(report):
    rows = []
    labels = {**SOURCE_LABELS,
              "transcript_discovery": "Publisher transcript discovery",
              "nvidia_transcript_discovery": "NVIDIA transcript discovery",
              "transcripts": "Publisher transcript locators", "publish": "Verification and publication"}
    for stage, label in labels.items():
        details = report.get("stages", {}).get(stage)
        if details is None:
            continue
        seconds = details.get("seconds")
        duration = "Unavailable" if seconds is None else f"{seconds:.3f} s"
        if stage == "publish":
            status = {"confirmed": "Completed", "confirmed_from_archil": "Confirmed from Archil"}.get(
                details.get("status"), "Unconfirmed")
            if details.get("status") == "confirmed":
                if report.get("publication_withheld"):
                    status = "Preview verified · publication held"
                elif report.get("dry_run"):
                    status = "Preview verified"
            if failure := {"transport": "response lost in transit",
                           "invalid_response": "invalid Archil response",
                           "remote_error": "remote execution failed"}.get(details.get("response_failure")):
                status += f" · {failure}"
            if (recovery := details.get("recovery_seconds")) is not None:
                duration += f" · {recovery:.3f} s archive lookup"
        elif stage in ("transcript_discovery", "nvidia_transcript_discovery"):
            issuer = "NVIDIA" if stage == "nvidia_transcript_discovery" else "AMD"
            status = {"completed": f"{issuer} index checked", "skipped": f"{issuer} outside watchlist",
                      "failed": "Index unavailable"}.get(details.get("status"), "Unconfirmed")
            attempts = (report.get(stage) or {}).get("http_attempts", 1)
            if attempts > 1:
                status += f" · {attempts} HTTP attempts"
            if (report.get(stage) or {}).get("archive_error"):
                status += " · Archil archive unavailable"
        elif stage == "transcripts":
            status = f'{details["confirmed"]} of {details["attempted"]} locators verified'
        elif details["skipped"]:
            status, duration = "Skipped", "—"
        else:
            failures = len(report.get("source_failures", {}).get(stage, {}))
            status = f'{failures} {"company" if failures == 1 else "companies"} incomplete' if failures else "Completed"
            if retried := details.get("retried_tickers"):
                status += f' · {details["recovered_tickers"]} of {retried} recovered on retry'
                if recovered := details.get("retry_recovered_tickers"):
                    status += f' ({", ".join(recovered)})'
            remote_failures = details.get("remote_failures", {})
            for kind, description in (("transport", "Archil transport failure"),
                                      ("invalid_response", "invalid Archil response")):
                if count := remote_failures.get(kind):
                    status += f' · {count} {description}{"s" if count != 1 else ""}'
            if deferred := details.get("deferred_ticker_attempts"):
                status += f' · {deferred} deferred ticker attempts'
        rows.append((label, status, duration))
    return rows
