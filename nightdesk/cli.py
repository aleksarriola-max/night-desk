"""nightdesk — one command runs the whole night shift on an Archil disk."""
import argparse, concurrent.futures as cf, datetime as dt, hashlib, json, os, pathlib, sys, time
from collections import Counter
from . import archil_io as A
from .brief_archive import read_archive

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"


def watchlist_from(arg):
    if arg and arg != "default":
        return [t.strip().upper() for t in arg.split(",") if t.strip()]
    return [l.strip() for l in (ROOT / "watchlist.default.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]


def pexec(d, tmpl, n, today=None):
    """Run n shards of a remote subcommand in parallel microVMs."""
    with cf.ThreadPoolExecutor(n) as ex:
        return list(ex.map(lambda i: A.run_remote(d, tmpl.format(i=i, n=n), today=today), range(n)))


def errs_of(outs):
    return [e for o in outs for e in o.get("errors", [])] + [{"error": o.get("error") or o.get("stderr_tail") or o.get("stdout_tail")} for o in outs if o.get("error") or (not o.get("ok", True) and not o.get("errors"))]


FAIL_BUDGET = 0.25  # more than this share of tickers failing means the brief would be misleading: fail the run loudly


def failed_tickers(outs):
    return {e["ticker"]: e["error"] for o in outs for e in o.get("errors", []) if e.get("ticker")}


def stage_coverage(expected, outcomes):
    """A ticker needs a confirmed result even when a shard dies before naming it."""
    completed = {row["ticker"]: row for result in outcomes for row in (result.get("results") or [])}
    failures = failed_tickers(outcomes)
    for ticker in sorted(expected):
        if ticker not in completed:
            failures.setdefault(ticker, "no confirmed result from this source")
            continue
        row = completed[ticker]
        status = row.get("status", "ok")
        if status != "ok":
            failures.setdefault(ticker, status)
        elif row.get("partial"):
            failures.setdefault(ticker, f"partial result ({row['partial']})")
    return failures


def pexec_retry(d, stage, extra, n, expected, today=None, rounds=12):
    """Run a stage across n parallel microVMs. A shard that runs out of its time budget defers the rest of its tickers;
    deferred tickers are re-sharded and run again (so any watchlist size finishes), then failures get one patient retry."""
    def fetch_groups(tickers):
        groups = [tickers[i::n] for i in range(min(n, len(tickers)))]

        def fetch(group):
            return A.run_remote(d, f"{stage} --shard 0/1 --tickers {','.join(group)}{extra}", today=today)

        with cf.ThreadPoolExecutor(len(groups)) as executor:
            return list(executor.map(fetch, groups))

    attempts = {"deferred_rounds": 0, "deferred_ticker_attempts": 0, "retried_tickers": 0, "recovered_tickers": 0}
    outs = pexec(d, stage + " --shard {i}/{n}" + extra, n, today)
    for _ in range(rounds):
        pending = sorted({t for o in outs for t in o.get("deferred", [])} - {t for o in outs for t in [e.get("ticker") for e in o.get("errors", [])]})
        done_now = {r["ticker"] for o in outs for r in o.get("results", [])}
        pending = [t for t in pending if t not in done_now]
        if not pending:
            break
        attempts["deferred_rounds"] += 1
        attempts["deferred_ticker_attempts"] += len(pending)
        for o in outs:
            o["deferred"] = []
        outs.extend(fetch_groups(pending))
    left = sorted({t for o in outs for t in o.get("deferred", [])})
    if left:
        outs.append({"ok": False, "errors": [{"ticker": t, "error": "out of time budget after all rounds"} for t in left]})
    bad = stage_coverage(expected, outs)
    if bad:
        retry_tickers = sorted(bad)
        attempts["retried_tickers"] = len(retry_tickers)
        attempts["retry_tickers"] = retry_tickers
        time.sleep(20)
        retries = fetch_groups(retry_tickers)
        still = stage_coverage(bad, retries)
        recovered = bad.keys() - still.keys()
        attempts["recovered_tickers"] = len(recovered)
        attempts["retry_recovered_tickers"] = sorted(recovered)
        for outcome in outs:
            outcome["errors"] = [error for error in outcome.get("errors", []) if error.get("ticker") not in recovered]
        for retry in retries:
            retry["errors"] = [error for error in retry.get("errors", []) if not error.get("ticker")]
        outs.extend(retries)
        if still:
            outs.append({"ok": False, "errors": [{"ticker": ticker, "error": reason}
                                                for ticker, reason in still.items()]})
    return outs, attempts


def prepare(d, watchlist=None, today=None):
    A.deploy(d)
    if not d.object_exists(".pylib/.ok"):
        print("installing yfinance + bs4 onto the disk (once)...", flush=True)
        print(A.ensure_deps(d))
    if watchlist or not d.object_exists("watchlist.json"):
        o = A.run_remote(d, f"init --tickers {','.join(watchlist_from(watchlist))}", today=today)
        if not o.get("ok"):
            raise SystemExit(f"init failed: {o}")
        if o.get("missing"):
            print("tickers not found on EDGAR:", o["missing"])


def cmd_init(a):
    d = A.connect(a.disk)
    prepare(d, a.watchlist or "default")
    print(f"disk '{d.name}' ({d.id}) ready.")


def prepare_run_mode(disk, as_of):
    """Keep a historical seed isolated from a disk that has observed later data."""
    key = "nightdesk-run-mode.json"
    has_marker = any(obj.key == key for obj in disk.list_objects(key).objects)
    mode = json.loads(disk.get_object(key)) if has_marker else None
    if as_of:
        if mode is not None:
            if mode != {"as_of": as_of}:
                raise SystemExit("Use an empty disk for a historical seed at a different cutoff.")
            return
        if disk.list_objects("").objects:
            raise SystemExit("Use an empty disk for a historical seed. Existing data may be newer than the cutoff.")
        disk.put_object(key, json.dumps({"as_of": as_of}).encode(), "application/json")
    elif mode and "as_of" in mode:
        disk.put_object(key, b'{"live":true}', "application/json")


def publication_journal_status(disk, *, prefix=""):
    marker = prefix + ".night-publish.json"
    try:
        pending = any(obj.key == marker for obj in disk.list_objects(marker).objects)
    except Exception:
        return "unavailable"
    return "pending" if pending else "absent"


def find_committed_run(disk, attempt_id, coverage_id, *, prefix=""):
    """Find a specific finished run without replaying publication."""
    if publication_journal_status(disk, prefix=prefix) != "absent":
        return None
    history = A.read(disk, prefix + "runs.jsonl") or ""
    matches = []
    for line in history.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("attempt_id") == attempt_id and row.get("coverage_sha256") == coverage_id:
            matches.append(row)
    if len(matches) == 1 and publication_journal_status(disk, prefix=prefix) == "absent":
        return matches[0]
    return None


def read_committed_result(disk, attempt_id, record):
    """Recover the exact remote response bound to a committed attempt."""
    raw = A.read(disk, f"attempts/completed/{attempt_id}.json")
    if raw is None or hashlib.sha256(raw.encode("utf-8")).hexdigest() != record.get("result_sha256"):
        return None
    try:
        result = json.loads(raw)
    except ValueError:
        return None
    if (not isinstance(result, dict) or not isinstance(result.get("brief"), str)
            or (result.get("run_ts"), result.get("changes"), result.get("wrote")) != (
                record.get("ts"), record.get("changes"), record.get("wrote"))):
        return None
    return result


def cmd_run(a):
    t0 = time.monotonic()
    started_at = dt.datetime.now(dt.timezone.utc).isoformat()
    if a.seed_estimates is not None and not a.as_of:
        raise SystemExit("--seed-estimates requires --as-of")
    if a.as_of:
        try:
            a.as_of = dt.date.fromisoformat(a.as_of).isoformat()
        except ValueError as exc:
            raise SystemExit("--as-of requires a valid calendar date (YYYY-MM-DD)") from exc
    discover_transcripts = getattr(a, "discover_transcripts", False)
    if discover_transcripts and (a.as_of or a.dry):
        raise SystemExit("--discover-transcripts requires a live run")
    transcript_rows = None
    if getattr(a, "transcript_plan", None):
        from .transcript import read_plan, refresh_transcripts

        if a.as_of or a.dry:
            raise SystemExit("--transcript-plan requires a live run")
        try:
            transcript_rows = read_plan(a.transcript_plan)
        except (OSError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
    A.load_env()
    disk_name = a.disk or os.environ.get("ND_DISK", A.DEFAULT_DISK)
    if a.as_of and disk_name == A.DEFAULT_DISK:
        raise SystemExit("Supply a separate --disk name for historical seeding.")
    d = A.connect(a.disk)
    prepare_run_mode(d, a.as_of)
    prepare(d, a.watchlist, a.as_of)
    extra = (f" --as-of {a.as_of}" if a.as_of else "") + f" --lookback {a.lookback}"
    expected = json.loads(d.get_object("watchlist.json"))["tickers"]
    timings, outcomes, source_failures = {}, {}, {}
    seed = f" --backfill-days {a.seed_estimates}" if a.seed_estimates else ""
    omit_earnings = a.no_earnings or (a.as_of and not a.seed_estimates)
    for source, args, skipped in (
        ("filings", extra, False), ("earnings", seed, omit_earnings),
        ("insiders", extra, a.no_insiders),
    ):
        start = time.monotonic()
        outcomes[source], attempts = ([], {}) if skipped else pexec_retry(
            d, f"fetch-{source}", args, a.shards, expected, a.as_of,
        )
        timings[source] = {"skipped": bool(skipped), "seconds": round(time.monotonic() - start, 3), **attempts}
        remote_failures = Counter(result["remote_failure"] for result in outcomes[source] if "remote_failure" in result)
        if remote_failures:
            timings[source]["remote_failures"] = dict(remote_failures)
        source_failures[source] = {} if skipped else stage_coverage(expected, outcomes[source])

    transcript_discovery = None
    nvidia_transcript_discovery = None
    if discover_transcripts:
        from .transcript import discover_amd_transcripts, discover_nvidia_transcripts

        planned_discovery = {row["ticker"] for row in (transcript_rows or ()) if row.get("source") is None}

        def check_transcript_index(ticker, discover, stage):
            start = time.monotonic()
            report = {"ticker": ticker, "status": "skipped"}
            if ticker in expected or ticker in planned_discovery:
                try:
                    report = {**discover(), "status": "completed"}
                except (OSError, ValueError) as exc:
                    report = {"ticker": ticker, "status": "failed", "error": str(exc)}
                if report["status"] == "completed":
                    try:
                        report["archive_path"] = A.store_transcript_index(d, report)
                    except Exception as exc:
                        report["archive_error"] = type(exc).__name__
            timings[stage] = {"seconds": round(time.monotonic() - start, 3), "status": report["status"]}
            return report

        transcript_discovery = check_transcript_index("AMD", discover_amd_transcripts, "transcript_discovery")
        nvidia_transcript_discovery = check_transcript_index("NVDA", discover_nvidia_transcripts,
                                                             "nvidia_transcript_discovery")

    transcript_results = None
    if transcript_rows is not None:
        start = time.monotonic()
        transcript_results = refresh_transcripts(d, transcript_rows, discovery=transcript_discovery)
        timings["transcripts"] = {"seconds": round(time.monotonic() - start, 3),
                                  "attempted": len(transcript_results),
                                  "confirmed": sum(row["status"] == "verified" for row in transcript_results)}

    failed = {}
    for source, failures in source_failures.items():
        for ticker, reason in failures.items():
            failed.setdefault(ticker, []).append(f"{source}: {reason}")
    over_budget = len(failed) > FAIL_BUDGET * max(1, len(expected))
    preview_only = a.dry or over_budget
    skipped_sources = sorted(source for source in source_failures if timings[source]["skipped"])
    source_coverage = {}
    for source, failures in source_failures.items():
        attempted = 0 if source in skipped_sources else len(expected)
        source_coverage[source] = {"attempted": attempted, "confirmed": attempted - len(failures),
                                   "skipped": source in skipped_sources}
    ambiguous_eps = {row["ticker"]: row["ambiguous_history_dates"]
                     for result in outcomes["earnings"] for row in result.get("results", [])
                     if row.get("ambiguous_history_dates")}
    retries_by_source = retry_diagnostics(timings)
    cov = json.dumps({"failed": {ticker: " | ".join(reasons) for ticker, reasons in failed.items()},
                      "skipped_sources": skipped_sources, "by_source": source_coverage,
                      **({"retries_by_source": retries_by_source} if retries_by_source else {}),
                      **({"ambiguous_eps": ambiguous_eps} if ambiguous_eps else {})},
                     sort_keys=True, indent=1)
    errs = [error for stage in outcomes.values() for error in errs_of(stage)]
    new = sum(len(row["new"]) for result in outcomes["filings"] for row in result.get("results", []))
    coverage_raw = cov.encode("utf-8")
    coverage_id = hashlib.sha256(coverage_raw).hexdigest()
    coverage_path = f"coverage/{coverage_id}.json"
    if A.read(d, coverage_path) != cov:
        d.put_object(coverage_path, coverage_raw, "application/json")
    if (A.read(d, "coverage.json") or "") != cov:  # Only write the coverage snapshot when it changes.
        d.put_object("coverage.json", coverage_raw, "application/json")
    OUT.mkdir(exist_ok=True)
    report_path = OUT / "run-report.json"
    from uuid import uuid4

    attempt_id = uuid4().hex
    repo = os.environ.get("GITHUB_REPOSITORY")
    workflow_run = os.environ.get("GITHUB_RUN_ID")
    workflow = {
        "event": os.environ.get("GITHUB_EVENT_NAME"),
        "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        "commit": os.environ.get("GITHUB_SHA"),
        "run": f"https://github.com/{repo}/actions/runs/{workflow_run}" if repo and workflow_run else None,
    }
    if workflow["event"] == "schedule" and (cron := os.environ.get("NIGHT_SCHEDULE_CRON")):
        workflow["schedule_cron"] = cron
    report = {"run": None, "started_at": started_at, "finished_at": None, "attempt_id": attempt_id, "coverage_sha256": coverage_id, "ticker_count": len(expected),
              "workflow": workflow,
              "stages": timings, "source_failures": source_failures, "skipped_sources": skipped_sources,
              "source_coverage": source_coverage, "ambiguous_eps": ambiguous_eps,
              "tickers_confirmed_for_attempted_sources": len(expected) - len(failed),
              "verified_changes": None, "published": None,
              "publication_withheld": over_budget, "dry_run": bool(a.dry)}

    if transcript_discovery is not None:
        report["transcript_discovery"] = transcript_discovery
    if nvidia_transcript_discovery is not None:
        report["nvidia_transcript_discovery"] = nvidia_transcript_discovery
    if transcript_results is not None:
        report["transcript_results"] = transcript_results

    def save_report():
        report["seconds"] = round(time.monotonic() - t0, 3)
        temporary = report_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        temporary.replace(report_path)

    start = time.monotonic()
    timings["publish"] = {"status": "started"}
    save_report()
    n_out = A.run_remote(d, f"night --coverage-id {coverage_id} --attempt-id {attempt_id}" + (f" --day {a.as_of}" if a.as_of else "") + (" --no-write" if preview_only else ""), today=a.as_of)
    timings["publish"]["seconds"] = round(time.monotonic() - start, 3)
    if not n_out.get("ok", True) or "brief" not in n_out:
        failure = n_out.get("remote_failure")
        timings["publish"]["response_failure"] = (
            failure if failure in ("transport", "invalid_response") else "remote_error"
        )
        recovery_started = time.monotonic()
        committed = None if preview_only else find_committed_run(d, attempt_id, coverage_id)
        recovered = read_committed_result(d, attempt_id, committed) if committed else None
        if not preview_only:
            timings["publish"]["recovery_seconds"] = round(time.monotonic() - recovery_started, 3)
        timings["publish"]["seconds"] = round(time.monotonic() - start, 3)
        if recovered is None:
            timings["publish"]["status"] = "unconfirmed"
            if committed is not None:
                timings["publish"]["status"] = "confirmed_from_archil"
                report.update(run=committed["ts"], published=committed["wrote"],
                              verified_changes=committed["changes"])
            report["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
            save_report()
            print("night stage failed:", json.dumps(n_out)[:1200])
            sys.exit(1)
        n_out = recovered
        timings["publish"]["status"] = "confirmed_from_archil"
    else:
        timings["publish"]["status"] = "confirmed"
    if over_budget:
        n_out["publication_withheld"] = True
        n_out["brief"] = "> Preview. Publication held because the coverage failure budget was exceeded.\n\n" + n_out["brief"]
    report.update(run=n_out["run_ts"], verified_changes=n_out["changes"], published=n_out["wrote"])
    if n_out["wrote"] and n_out.get("public_filing_changes"):
        report["public_filing_changes"] = n_out["public_filing_changes"]
    if over_budget and not n_out["wrote"]:
        held = {
            "attempt_id": attempt_id, "coverage_sha256": coverage_id, "run": n_out["run_ts"],
            "published": False, "reason": "coverage_budget_exceeded",
            "ticker_count": len(expected), "failed_tickers": sorted(failed),
        }
        held_raw = json.dumps(held, sort_keys=True).encode()
        report["held_receipt_sha256"] = hashlib.sha256(held_raw).hexdigest()
    report["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    save_report()
    (OUT / "latest_brief.md").write_text(n_out["brief"], encoding="utf-8")
    if "held_receipt_sha256" in report:
        d.put_object(f"attempts/held/{attempt_id}.json", held_raw, "application/json")
    print(n_out["brief"])
    print(f"--- fetched {new} new filing(s) · {len(errs)} fetch error(s) · {n_out['changes']} verified change(s) · wrote={n_out['wrote']} · {time.monotonic()-t0:.1f}s")
    for e in errs:
        print("  fetch error:", e)
    n_ins = sum(len(r["new"]) for o in outcomes["insiders"] for r in o.get("results", []))
    print(f"--- insiders: {n_ins} new Form 4 file(s) read · coverage: {n_out['tickers'] - len(failed)}/{n_out['tickers']} tickers confirmed for attempted sources")
    if a.site:
        from . import site
        print("site:", site.build(d, OUT / "site", n_out, run_report=report))
    if over_budget:
        print(f"FAILURE BUDGET EXCEEDED: {len(failed)}/{len(expected)} tickers failed (budget {FAIL_BUDGET:.0%}).", file=sys.stderr)
        sys.exit(3)


def restore_run_artifacts(disk, destination, report, result):
    """Render the verified response into a new directory without running another shift."""
    from tempfile import TemporaryDirectory
    from . import site

    destination = pathlib.Path(destination).resolve()
    if destination.exists():
        raise ValueError(f"Restore destination already exists: {destination}")
    restored = {**report, "run": result["run_ts"], "published": result["wrote"],
                "verified_changes": result["changes"]}
    restored["stages"] = {**report.get("stages", {})}
    restored["stages"]["publish"] = {**restored["stages"].get("publish", {}), "status": "confirmed_from_archil"}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".nightdesk-restore-", dir=destination.parent) as scratch:
        bundle = pathlib.Path(scratch) / "artifacts"
        bundle.mkdir()
        (bundle / "run-report.json").write_text(json.dumps(restored, indent=2) + "\n", encoding="utf-8")
        (bundle / "latest_brief.md").write_text(result["brief"], encoding="utf-8")
        site.build(disk, bundle / "site", result, run_report=restored, include_last_change=False)
        bundle.rename(destination)
    return str(destination)


def retry_diagnostics(stages):
    fields = ("retried_tickers", "recovered_tickers", "retry_tickers", "retry_recovered_tickers")
    return {source: {key: details.get(key) for key in fields}
            for source, details in stages.items() if details.get("retry_tickers") is not None}


def cmd_check_run(a):
    """Inspect the exact attempt named in a local run report."""
    import re

    report = json.loads(pathlib.Path(a.report).read_bytes())
    attempt_id = report.get("attempt_id", "")
    coverage_id = report.get("coverage_sha256", "")
    if (not isinstance(attempt_id, str) or not re.fullmatch(r"[0-9a-f]{32}", attempt_id)
            or not isinstance(coverage_id, str) or not re.fullmatch(r"[0-9a-f]{64}", coverage_id)):
        raise SystemExit("Run report requires a valid attempt ID and coverage SHA-256.")
    disk = A.connect(a.disk, create=False)
    expected_retries = retry_diagnostics(report.get("stages", {}))
    archived_coverage = A.read(disk, f"coverage/{coverage_id}.json")
    archive_matches = archived_coverage and hashlib.sha256(archived_coverage.encode()).hexdigest() == coverage_id
    archived_retries = json.loads(archived_coverage).get("retries_by_source", {}) if archive_matches else {}
    retry_mismatches = ["stages.retry_diagnostics"] if expected_retries != archived_retries else []
    if archived_coverage and not archive_matches:
        retry_mismatches.append("coverage_sha256")
    destination = getattr(a, "restore_to", None)
    if report.get("publication_withheld") is True:
        if destination is not None:
            raise SystemExit("A held preview has no committed result to restore.")
        archived = A.read(disk, f"attempts/held/{attempt_id}.json")
        receipt = None
        mismatches = retry_mismatches.copy()
        if archived and hashlib.sha256(archived.encode()).hexdigest() == report.get("held_receipt_sha256"):
            candidate = json.loads(archived)
            if (isinstance(candidate, dict) and candidate.get("attempt_id") == attempt_id
                    and candidate.get("coverage_sha256") == coverage_id and candidate.get("published") is False
                    and candidate.get("reason") == "coverage_budget_exceeded"):
                receipt = candidate
                mismatches.extend(field for field in ("run", "published", "ticker_count")
                              if report.get(field) is not None and (type(report[field]) is not type(receipt.get(field))
                                                                   or report[field] != receipt[field]))
                if (failures := report.get("source_failures")) is not None:
                    if (not isinstance(failures, dict) or any(not isinstance(rows, dict) for rows in failures.values())
                            or sorted({ticker for rows in failures.values() for ticker in rows}) != receipt.get("failed_tickers")):
                        mismatches.append("source_failures")
        status = "run_report_mismatch" if mismatches else "publication_withheld" if receipt else "unconfirmed"
        print(json.dumps({"attempt_id": attempt_id, "coverage_sha256": coverage_id,
                          "status": status, "held_receipt": receipt,
                          "mismatched_report_fields": mismatches}, indent=2))
        if status != "publication_withheld":
            raise SystemExit(1)
        return
    committed = find_committed_run(disk, attempt_id, coverage_id)
    has_result = committed is not None and "result_sha256" in committed
    result = read_committed_result(disk, attempt_id, committed) if has_result else None
    status = "confirmed_from_archil" if committed else "unconfirmed"
    archive_fields = {
        "run": "ts", "verified_changes": "changes", "published": "wrote", "ticker_count": "tickers",
        "source_coverage": "by_source", "skipped_sources": "skipped_sources",
    }
    mismatches = [
        field for field, archive_field in archive_fields.items()
        if committed is not None and archive_field in committed and report.get(field) is not None
        and (type(report[field]) is not type(committed[archive_field]) or report[field] != committed[archive_field])
    ]
    mismatches.extend(retry_mismatches)
    if mismatches:
        status = "run_report_mismatch"
    if has_result and result is None:
        status = "archived_response_unverified"
    restored = {}
    if destination is not None and status == "confirmed_from_archil":
        if result is None:
            raise SystemExit("The committed attempt has no verifiable archived response to restore.")
        try:
            restored["restored_to"] = restore_run_artifacts(disk, destination, report, result)
        except (OSError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
    journal = "absent" if committed else publication_journal_status(disk)
    print(json.dumps({
        "attempt_id": attempt_id, "coverage_sha256": coverage_id,
        "status": status, "archived_run": committed, "publication_journal": journal,
        "archived_response_verified": (result is not None) if has_result else None,
        "mismatched_report_fields": mismatches,
        **restored,
    }, indent=2))
    if status != "confirmed_from_archil":
        raise SystemExit(1)


def cmd_brief(a):
    d = A.connect(a.disk, create=False)
    wanted = a.file if a.file not in (None, "latest") else None
    if wanted and not wanted.startswith("briefs/"):
        wanted = f"briefs/{wanted}"
    archive = read_archive(lambda key: A.read_optional_object(d, key), wanted)
    if archive is None:
        print("No committed brief available for that selection." if wanted else "No committed briefs yet.")
        return
    print(archive["brief"].decode("utf-8"))


def cmd_status(a):
    d = A.connect(a.disk, create=False)
    st = json.loads(A.read(d, "state.json") or "{}")
    wl = json.loads(A.read(d, "watchlist.json") or '{"tickers":{}}')["tickers"]
    runs = [json.loads(l) for l in (A.read(d, "runs.jsonl") or "").splitlines() if l.strip()]
    print(f"disk {d.name} ({d.id}) region {d.region}")
    print(f"watchlist: {len(wl)} tickers · last verified-change run: {st.get('last_run')}")
    journal = publication_journal_status(d)
    if journal == "pending":
        print("publication journal: pending; check the writer before attempting recovery")
    elif journal == "unavailable":
        print("publication journal: status unavailable")
    print(f"runs logged: {len(runs)}" + (f" · last: {runs[-1]}" if runs else ""))
    try:
        print("Archil usage this month:", d.monthly_usage, "· data:", getattr(d, "total_data_bytes", "?"), "bytes")
    except Exception as e:
        print("usage: unavailable", type(e).__name__)


def cmd_dossier(a):
    d = A.connect(a.disk, create=False)
    t = a.ticker.upper()
    print(A.read(d, f"notebook/{t}.md") or f"no dossier entries for {t} yet (nothing has changed for it).")


def cmd_verify(a):
    d = A.connect(a.disk, create=False)
    A.deploy(d)
    o = A.run_remote(d, "verify")
    print(json.dumps(o, indent=1))
    sys.exit(0 if o.get("ok") else 2)


def run_query(d, sql, limit=500):
    import base64
    A.deploy(d)
    return A.run_remote(d, f"query {base64.b64encode(sql.encode()).decode()} --limit {limit}")


def cmd_query(a):
    d = A.connect(a.disk, create=False)
    o = run_query(d, a.sql, a.limit)
    if a.json or not o.get("ok"):
        print(json.dumps(o, indent=1)); sys.exit(0 if o.get("ok") else 2)
    cols, rows = o["columns"], o["rows"]
    w = [min(60, max(len(str(c)), *(len(str(r[i])) for r in rows)) if rows else len(str(c))) for i, c in enumerate(cols)]
    print("  ".join(str(c).ljust(w[i]) for i, c in enumerate(cols)))
    for r in rows:
        print("  ".join(str(v)[:60].ljust(w[i]) for i, v in enumerate(r)))
    print(f"({len(rows)} row{'s' if len(rows) != 1 else ''}{', truncated' if o.get('truncated') else ''})")


def get_packet(d, ticker, eps_as_of=None, transcripts_as_of=None, filings_as_of=None, *, as_of=None):
    from shlex import quote

    A.deploy(d)
    time_filter = f" --eps-as-of={quote(eps_as_of)}" if eps_as_of else ""
    if transcripts_as_of:
        time_filter += f" --transcripts-as-of={quote(transcripts_as_of)}"
    if filings_as_of:
        time_filter += f" --filings-as-of={quote(filings_as_of)}"
    if as_of:
        time_filter += f" --as-of={quote(as_of)}"
    return A.run_remote(d, f"packet {quote(ticker)}{time_filter}")


def cmd_packet(a):
    d = A.connect(a.disk, create=False)
    o = get_packet(d, a.ticker, a.eps_as_of, a.transcripts_as_of, a.filings_as_of, as_of=a.as_of)
    if a.json or not o.get("ok"):
        print(json.dumps(o, indent=1)); return
    L = [f"# Research packet: {o['ticker']} ({o['name']})", ""]
    if snapshot := o.get("as_of"):
        L.append(f"Historical evidence through {snapshot}. The current view has the dossier and archived claims.")
    else:
        L += ["## Dossier", o["dossier"] or "(no dossier entries: nothing has changed for this company yet)", ""]
    if cutoff := o.get("eps_as_of"):
        L.append(f"Consensus and EPS history below use observations captured by {cutoff}.")
    L += ["", "## Consensus trail"]
    if "consensus_evidence" in o:
        rows = [
            f"- Captured {row['observed_at'] or 'time unavailable'} · EPS {row['estimate']} · "
            f"next earnings {row['next_earnings']} · {row['source']} [{row['path']}]"
            for row in o["consensus_evidence"]
        ]
    else:
        rows = [f"- {x[0]} · {x[1]} · {x[2]} · {x[3]}" for x in o["consensus_trail"]]
    L += rows or ["No consensus captures match this view."]
    L += ["", "## Last prints"]
    L += [f"- {h['d']}: est {h['est']} rep {h['rep']} ({h['surprise_pct']}%) [{h['ref']}]" for h in o["surprise_history"]]
    if versions := o.get("provider_eps_versions"):
        L += ["", "## Provider EPS revisions"]
        for event in versions:
            L += [f"### {event['d']}"] + [
                f"- Captured {row['fetched'] or 'time unavailable'} · estimate {row['est']} · reported {row['rep']} [{row['ref']}]"
                for row in event["observations"]
            ]
    L += ["", "## Recent filings"]
    if cutoff := o.get("filings_as_of"):
        L.append(f"Filings and earnings exhibits accepted by EDGAR through {cutoff}.")
    filing_timing = {row["path"]: row for row in o.get("filing_evidence", [])}
    for filed, form, items, path in o["recent_filings"]:
        timing = filing_timing.get(path, {})
        accepted = timing.get("acceptance_at")
        stamp = f" · EDGAR accepted {accepted} [{timing['acceptance_ref']}]" if accepted else ""
        L.append(f"- {filed} {form} {items} [{path}]{stamp}")
    if not o["recent_filings"]:
        L.append("No archived filings with an eligible acceptance time for this view.")
    L += ["", "## Earnings exhibits"]
    exhibits = [f"- {m['filed']} {e['type']} [{e['path']}] {e['url']}"
                for m in o.get("earnings_exhibits", []) for e in m["exhibits"]]
    L += exhibits or ["No HTML earnings exhibits archived for the recent filings."]
    if index := o.get("transcript_index"):
        L += ["", "## Archived publisher transcript index",
              f"Observed {index['observed_at']} [{index['archive_path']}] {index['publisher_index']}",
              "Listed PDFs are publisher links. Verified page excerpts appear in the next section."]
        listed = [item for item in index["documents"] if item.get("status") == "listed" and item.get("source")]
        L.extend(f"- {item['fiscal_quarter']} · {item['source']}" for item in listed[:8])
    receipts = o.get("transcript_receipts", [])
    L += ["", "## Registered transcript receipts"]
    if cutoff := o.get("transcripts_as_of"):
        L.append(f"Filtered using the recorded evidence time at {cutoff}.")
    if not receipts:
        L.append("No verified transcript pages match this view.")
    else:
        from .transcript import transcript_timing_label

        for item in receipts:
            evidence = item["receipt"]
            timing = transcript_timing_label(evidence)
            L.append(f"- {item['fiscal_quarter']} · page {evidence['page']} · {timing} {evidence['available_at']} "
                     f"[{item['path']}] {evidence['page_url']}")
    L += ["", "## Insider Form 4 files (filed, open-market buys USD)"]
    insider_timing = {row["path"]: row for row in o.get("insider_evidence", [])}
    for filed, buy_usd, path in o["insider_filings"]:
        timing = insider_timing.get(path, {})
        accepted = timing.get("acceptance_at")
        stamp = f" · EDGAR accepted {accepted} [{timing['index_ref']}]" if accepted else ""
        L.append(f"- {filed} ${buy_usd:,.0f} [{path}]{stamp}")
    if not o["insider_filings"]:
        L.append("No archived Form 4 filings match this view.")
    if not o.get("as_of"):
        L += ["", "## Archived verified claims"]
        L += [f"- ({c['kind']}) {c['text']} {c['evidence']}" for c in o["archived_claims"]]
    L += ["", o["how_to_cite"]]
    print("\n".join(L))


def cmd_backtest(a):
    d = A.connect(a.disk, create=False)
    A.deploy(d)
    o = A.run_remote(d, "backtest --point-in-time" if a.point_in_time else "backtest")
    if a.json or "rows" not in o:
        print(json.dumps(o, indent=1)); return
    mode = "Point-in-time" if o.get("history_mode") == "point_in_time" else "Retrospective"
    print(f"{mode} backtest of the history-only setup rules: {o['prints_evaluated']} prints across {o['tickers']} tickers.")
    if mode == "Point-in-time":
        print(f"Events skipped for insufficient observed history: {o['insufficient_observed_history']}.")
        if not o["prints_evaluated"]:
            print("No scored events. Beat rates and intervals are unavailable.")
            for caveat in o["caveats"]:
                print(f" - {caveat}")
            return
    print()
    print(f"{'verdict':<14}{'n':>5}{'beat rate':>11}{'95% interval':>18}{'median surprise':>17}{'all-prints beat rate':>22}")
    for r in o["rows"]:
        if not r["n"]:
            print(f"{r['verdict']:<14}{0:>5}"); continue
        print(f"{r['verdict']:<14}{r['n']:>5}{r['beat_rate']*100:>10.0f}%{str(r['beat_ci95']):>18}{r['median_surprise_pct']:>16.1f}%{r['base_beat_rate']*100:>21.0f}%")
    print("\nRead this honestly:"); [print(" -", c) for c in o["caveats"]]


def cmd_mcp(a):
    from . import mcp_server
    mcp_server.serve(a.disk)


def cmd_site(a):
    from . import site
    d = A.connect(a.disk, create=False)
    print("site written:", site.build(d, OUT / "site", None, a.brief))


def cmd_replay(a):
    if a.scenario_history is not None and not a.site:
        raise SystemExit("--scenario-history requires --site")
    if (a.pin and (a.site or a.as_of or a.verify)) or (a.from_disk and (a.as_of or a.verify)):
        raise SystemExit("--pin takes only a file, and --from-disk evaluates all phases")
    if a.pin or a.from_disk:
        A.load_env()
        if not os.environ.get("ARCHIL_API_KEY"):
            raise SystemExit("Set ARCHIL_API_KEY to use the Archil replay")
        disk = A.connect(a.disk, create=False)
        if a.pin:
            print(A.store_replay(disk, pathlib.Path(a.case).read_bytes()))
        else:
            results = A.run_replay(disk, a.case)
            if a.site:
                from .replay_site import write_replay_site

                raw = disk.get_object(f"replays/cases/{a.case}.json")
                print(write_replay_site(results, a.site, a.scenario_history, case_input=raw))
            else:
                print(json.dumps(results, indent=2))
        return
    if a.verify:
        from .replay import verify_phases

        report = json.loads(pathlib.Path(a.verify).read_text(encoding="utf-8"))
        digest = verify_phases(pathlib.Path(a.case).read_bytes(), report)
        print(f"Verified replay {digest}")
        return
    if a.site:
        from .replay_site import build_replay_site

        print(build_replay_site(a.case, a.site, a.scenario_history))
        return
    from .replay import replay

    print(json.dumps(replay(a.case, a.as_of), indent=2))


def cmd_return_study(a):
    from .replay import replay
    from .return_study import validate

    print(json.dumps(validate([replay(case) for case in a.cases], threshold_pct=a.minimum_surprise_pct), indent=2))


def cmd_transcript_check(a):
    from .transcript import transcript_receipt

    evidence = pathlib.Path(a.evidence).read_text(encoding="utf-8-sig")
    receipt = transcript_receipt(a.pdf, a.source, a.available_at, a.page, evidence)
    if (a.ticker is None) != (a.quarter is None):
        raise SystemExit("Supply both --register-ticker and --fiscal-quarter to register a receipt")
    if a.ticker is not None:
        disk = A.connect(a.disk, create=False)
        path = A.store_transcript_receipt(disk, a.ticker, a.quarter, receipt)
        receipt = {**receipt, "archive_path": path}
    print(json.dumps(receipt, indent=2))


def cmd_transcript_inspect(a):
    from .transcript import inspect_publisher_document, inspected_locator

    try:
        evidence = pathlib.Path(a.evidence).read_text(encoding="utf-8-sig")
        result = inspect_publisher_document(a.ticker, a.quarter, a.source, evidence)
        if a.plan_output:
            with pathlib.Path(a.plan_output).open("x", encoding="utf-8") as plan:
                json.dump([inspected_locator(result, evidence)], plan, indent=2)
                plan.write("\n")
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Publisher PDF verification failed. {exc}") from exc
    print(json.dumps(result, indent=2))


def cmd_transcript_discover(a):
    from .transcript import discover_amd_transcripts, discover_nvidia_transcripts

    try:
        if a.archived:
            result = A.read_transcript_index(A.connect(a.disk, create=False), a.ticker, a.archived)
        else:
            discover = {"AMD": discover_amd_transcripts, "NVDA": discover_nvidia_transcripts}[a.ticker]
            result = discover()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"{a.ticker} transcript discovery failed: {exc}") from exc
    if a.quarter:
        result["documents"] = [row for row in result["documents"] if row["fiscal_quarter"] == a.quarter]
        result["requested_quarter"] = a.quarter
        result["status"] = result["documents"][0]["status"] if result["documents"] else "unlisted"
    print(json.dumps(result, indent=2))


def cmd_transcript_refresh(a):
    from .transcript import read_plan, refresh_transcripts

    try:
        rows = read_plan(a.plan)
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
    disk = A.connect(a.disk, create=False)
    results = refresh_transcripts(disk, rows)
    print(json.dumps(results, indent=2))
    if any(row["status"] == "failed" for row in results):
        raise SystemExit(1)


def cmd_compare_replays(a):
    from .replay_site import write_replay_comparison

    print(write_replay_comparison(a.bundles, a.output))


def cmd_seal_scenarios(a):
    from .scenario_capture import seal

    disk = A.connect(a.disk, create=False)
    print(json.dumps(seal(disk, a.target, a.history), indent=2))


def cmd_prepare_micron_release(a):
    from .scenario_capture import micron_release_from_archive

    disk = A.connect(a.disk, create=False)
    receipt = json.loads(pathlib.Path(a.seal).read_bytes())
    output = pathlib.Path(a.output)
    try:
        raw = micron_release_from_archive(receipt, a.accession, disk)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    output.write_bytes(raw)
    accession = json.loads(raw)["sources"]["release"]["accession"]
    print(f"Release-only replay for {accession} written to {output}")


def cmd_complete_market_replay(a):
    from .scenario_capture import complete_market_replay

    release = pathlib.Path(a.release).read_bytes()
    market = json.loads(pathlib.Path(a.market).read_bytes())
    if documents := getattr(a, "market_documents", None):
        from .market_capture import verify_documents

        try:
            verify_documents(json.loads(release), market, pathlib.Path(documents))
        except (ValueError, OSError) as exc:
            raise SystemExit(f"Market evidence verification failed: {exc}") from exc
        print("Market receipt verified against retained documents.")
    output = pathlib.Path(a.output)
    output.write_bytes(complete_market_replay(release, market))
    print(f"Completed replay written to {output}")


def cmd_reconcile_scenario(a):
    from .scenario_capture import reconcile

    market_receipt = getattr(a, "market_receipt", None)
    documents = getattr(a, "market_documents", None)
    if (market_receipt or documents) and not (market_receipt and documents and a.verify_on_disk and not a.release_only):
        raise SystemExit("Market evidence requires --market-receipt, --market-documents and --verify-on-disk on a completed replay.")
    seal_paths = [a.seal, *(getattr(a, "additional_seal", None) or [])]
    receipts = [json.loads(pathlib.Path(path).read_bytes()) for path in seal_paths]
    outcome = pathlib.Path(a.outcome).read_bytes()
    disk = A.connect(a.disk, create=False) if a.verify_on_disk else None
    if documents:
        from .market_capture import verify_documents
        from .scenario_capture import complete_market_replay, micron_release_from_archive

        try:
            case = json.loads(outcome)
            accession = case["sources"]["release"]["accession"]
            release = micron_release_from_archive(receipts[0], accession, disk)
            market = json.loads(pathlib.Path(market_receipt).read_bytes())
            verify_documents(json.loads(release), market, pathlib.Path(documents))
            if json.loads(complete_market_replay(release, market)) != case:
                raise ValueError("Completed replay differs from the archived release and retained source documents")
        except (ValueError, OSError, KeyError) as exc:
            raise SystemExit(f"Market evidence verification failed: {exc}") from exc
    results = [reconcile(receipt, outcome, disk=disk, release_only=a.release_only) for receipt in receipts]
    if len({result["seal_path"] for result in results}) != len(results):
        raise SystemExit("The same scenario seal was provided more than once.")
    if documents:
        for result in results:
            result["checked_market_documents"] = True
    print(json.dumps(results[0] if len(results) == 1 else results, indent=2))


def cmd_return_scenarios(a):
    from .replay import evaluate, replay
    from .return_study import scenario_preview

    raw = pathlib.Path(a.target).read_bytes()
    cutoff = json.loads(raw.decode("utf-8-sig"))["cutoff"]
    result = scenario_preview(evaluate(raw, cutoff), [replay(case) for case in a.history],
                              threshold_pct=a.minimum_surprise_pct)
    print(json.dumps(result, indent=2))


def main():
    ap = argparse.ArgumentParser(prog="nightdesk", description="Overnight analyst agent whose memory is an Archil disk.")
    ap.add_argument("--disk", help="Archil disk name (default: nightdesk)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("init", help="create/find the disk, install deps, set the watchlist")
    s.add_argument("--watchlist", help="comma list of tickers, or 'default'"); s.set_defaults(f=cmd_init)
    s = sp.add_parser("run", help="run the whole night shift")
    s.add_argument("--watchlist"); s.add_argument("--shards", type=int, default=4)
    s.add_argument("--as-of", help="YYYY-MM-DD: replay the world as of that date (filings only)")
    s.add_argument("--discover-transcripts", action="store_true", help="check supported publisher indexes for watchlisted issuers and planned index lookups")
    s.add_argument("--transcript-plan", help="verify and archive authorized publisher locators during the live run")
    s.add_argument("--lookback", type=int, default=45); s.add_argument("--no-earnings", action="store_true"); s.add_argument("--no-insiders", action="store_true")
    s.add_argument("--seed-estimates", type=int, metavar="DAYS", help="with --as-of: seed consensus snapshots from Yahoo's own trend table N days back (labeled backfill)")
    s.add_argument("--dry", action="store_true", help="fetch and verify without publishing a brief")
    s.add_argument("--site", action="store_true", help="also build the static brief site"); s.set_defaults(f=cmd_run)
    s = sp.add_parser("brief", help="print the latest archived brief"); s.add_argument("file", nargs="?"); s.set_defaults(f=cmd_brief)
    s = sp.add_parser("check-run", help="confirm an earlier run using its local report and the Archil log")
    s.add_argument("report", nargs="?", default=str(OUT / "run-report.json"))
    s.add_argument("--restore-to", type=pathlib.Path, help="rebuild verified artifacts in a new directory")
    s.set_defaults(f=cmd_check_run)
    s = sp.add_parser("status", help="disk + run status"); s.set_defaults(f=cmd_status)
    s = sp.add_parser("dossier", help="print a company's living notebook"); s.add_argument("ticker"); s.set_defaults(f=cmd_dossier)
    s = sp.add_parser("verify", help="re-verify every archived claim against the disk (tamper test)"); s.set_defaults(f=cmd_verify)
    s = sp.add_parser("query", help="read-only SQL over the disk's SQLite index (tables: filings snapshots history facts insider claims runs)"); s.add_argument("sql"); s.add_argument("--limit", type=int, default=200); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_query)
    s = sp.add_parser("packet", help="research packet for one company: dossier, trails, filings, insiders, claims, with file:line refs"); s.add_argument("ticker"); s.add_argument("--json", action="store_true"); s.add_argument("--eps-as-of", help="limit consensus and EPS history to captures by an ISO 8601 timestamp"); s.add_argument("--transcripts-as-of", help="limit transcript pages by documented publisher availability"); s.add_argument("--filings-as-of", help="limit SEC filings and exhibits by EDGAR acceptance time"); s.add_argument("--as-of", help="apply one historical cutoff to all packet evidence"); s.set_defaults(f=cmd_packet)
    s = sp.add_parser("backtest", help="how often did the history-only setup verdicts precede beats? (offline, honest sample sizes)"); s.add_argument("--json", action="store_true"); s.add_argument("--point-in-time", action="store_true"); s.set_defaults(f=cmd_backtest)
    s = sp.add_parser("mcp", help="serve the disk to Claude Code / Codex as an MCP server over stdio"); s.set_defaults(f=cmd_mcp)
    s = sp.add_parser("replay", help="replay a sourced historical earnings event")
    s.add_argument("case", help="path to an event JSON file or, with --from-disk, the pinned SHA-256")
    mode = s.add_mutually_exclusive_group()
    mode.add_argument("--pin", action="store_true", help="store a case on an existing Archil disk")
    mode.add_argument("--from-disk", action="store_true", help="evaluate a pinned case in an Archil exec")
    fmt = s.add_mutually_exclusive_group()
    fmt.add_argument("--as-of", help="ISO 8601 timestamp with UTC offset")
    fmt.add_argument("--verify", metavar="JSON", help="recompute and compare a published replay bundle")
    fmt.add_argument("--site", metavar="DIR", help="render linked replay pages in DIR")
    s.add_argument("--scenario-history", nargs="*", help="prior cases for the pre-release scenario panel")
    s.set_defaults(f=cmd_replay)
    s = sp.add_parser("return-study", help="compare conditional and historical return ranges walk-forward")
    s.add_argument("cases", nargs="+", help="paths to comparable replay cases")
    s.add_argument("--minimum-surprise-pct", help="partition outcomes at this positive EPS surprise percentage")
    s.set_defaults(f=cmd_return_study)
    s = sp.add_parser("transcript-check", help="verify a locator in a PDF transcript you are authorized to use")
    s.add_argument("pdf", help="local transcript PDF")
    s.add_argument("--source", required=True, help="HTTPS source URL")
    s.add_argument("--available-at", required=True, help="ISO 8601 availability time with UTC offset")
    s.add_argument("--page", type=int, required=True, help="1-based page number")
    s.add_argument("--evidence", required=True, help="UTF-8 file with the exact evidence text")
    s.add_argument("--register-ticker", dest="ticker", help="store the receipt for this ticker on Archil")
    s.add_argument("--fiscal-quarter", dest="quarter", help="fiscal quarter label such as 2027Q3")
    s.set_defaults(f=cmd_transcript_check)
    s = sp.add_parser("transcript-inspect", help="find a verified excerpt in an official publisher PDF")
    s.add_argument("--ticker", required=True, choices=("AMD", "MU", "NVDA"))
    s.add_argument("--fiscal-quarter", dest="quarter", required=True, help="fiscal quarter such as 2027Q1")
    s.add_argument("--source", required=True, help="direct HTTPS URL published by the issuer")
    s.add_argument("--evidence", required=True, help="UTF-8 file with the exact evidence text")
    s.add_argument("--plan-output", help="write a new local refresh plan with the verified source hashes")
    s.set_defaults(f=cmd_transcript_inspect)
    s = sp.add_parser("transcript-discover", help="find PDF transcripts listed by an issuer's investor relations site")
    s.add_argument("--ticker", choices=("AMD", "NVDA"), default="AMD", help="issuer to look up")
    s.add_argument("--archived", metavar="SHA256", help="read a verified index observation from Archil")
    s.add_argument("--fiscal-quarter", dest="quarter", help="fiscal quarter such as 2026Q3")
    s.set_defaults(f=cmd_transcript_discover)
    s = sp.add_parser("transcript-refresh", help="verify a planned set of authorized publisher PDF locators")
    s.add_argument("plan", help="JSON array of transcript locators")
    s.set_defaults(f=cmd_transcript_refresh)
    s = sp.add_parser("return-scenarios", help="show cutoff-stage conditional ranges from prior cases only")
    s.add_argument("target", help="case being evaluated")
    s.add_argument("history", nargs="*", help="zero or more prior replay cases")
    s.add_argument("--minimum-surprise-pct", help="partition outcomes at this positive EPS surprise percentage")
    s.set_defaults(f=cmd_return_scenarios)
    s = sp.add_parser("seal-scenarios", help="capture an upcoming earnings scenario with the Archil execution clock")
    s.add_argument("target", help="dated pre-release estimate and scheduled release JSON")
    s.add_argument("history", nargs="*", help="zero or more prior replay cases")
    s.set_defaults(f=cmd_seal_scenarios)
    s = sp.add_parser("prepare-micron-release", help="build a release-only replay from a Micron exhibit on Archil")
    s.add_argument("seal", help="JSON receipt from seal-scenarios")
    s.add_argument("accession", nargs="?", help="Micron SEC filing accession if multiple archived exhibits match")
    s.add_argument("--output", required=True, help="write a release-only replay case")
    s.set_defaults(f=cmd_prepare_micron_release)
    s = sp.add_parser("complete-market-replay", help="attach sourced market closes to a release-only replay")
    s.add_argument("release", help="release-only replay")
    s.add_argument("market", help="JSON with market window, dated quotes and source URLs")
    s.add_argument("--market-documents", help="require the receipt to match the retained source documents")
    s.add_argument("--output", required=True, help="write the completed replay")
    s.set_defaults(f=cmd_complete_market_replay)
    s = sp.add_parser("reconcile-scenario", help="compare a sealed expectation with a completed replay")
    s.add_argument("seal", help="JSON receipt from seal-scenarios")
    s.add_argument("outcome", help="sourced replay case")
    s.add_argument("--additional-seal", action="append", help="score another seal against the same outcome; repeat as needed")
    s.add_argument("--release-only", action="store_true", help="verify the EPS result without scoring market returns")
    s.add_argument("--verify-on-disk", action="store_true", help="also match both saved objects on Archil")
    s.add_argument("--market-receipt", help="market JSON to verify against its retained source documents")
    s.add_argument("--market-documents", help="rebuild the completed Micron replay from its retained evidence")
    s.set_defaults(f=cmd_reconcile_scenario)
    s = sp.add_parser("compare-replays", help="render a comparison from verified replay bundles")
    s.add_argument("bundles", nargs="+", help="paths to replay.json files")
    s.add_argument("--output", required=True, help="path to the generated HTML")
    s.set_defaults(f=cmd_compare_replays)
    s = sp.add_parser("site", help="build the read-only static brief site"); s.add_argument("--brief", help="'latest' or a brief file name to render an archived brief"); s.set_defaults(f=cmd_site)
    a = ap.parse_args(); a.f(a)


if __name__ == "__main__":
    main()
