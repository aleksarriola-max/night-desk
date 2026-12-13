"""Exercise the public night-shift CLI against live sources in an Archil prefix."""
import base64
import hashlib
import io
import json
import os
import shlex
import sys
import uuid
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io, cli
from scripts.nightly_summary import render_summary

WATCHLIST = ("AMD", "AVGO", "MU", "NVDA")
SHARDS = 2


class IsolatedDisk:
    """Expose an isolated root while using the disk's installed dependencies."""

    def __init__(self, disk):
        self.disk = disk
        self.prefix = f"replays/smoke/night-cli-{uuid.uuid4().hex}/"

    def put_object(self, key, content, media_type):
        self.disk.put_object(self.prefix + key, content, media_type)

    def get_object(self, key):
        return self.disk.get_object(self.prefix + key)

    def object_exists(self, key):
        if key == ".pylib/.ok":
            return True
        return self.disk.object_exists(self.prefix + key)

    def list_objects(self, prefix):
        listing = self.disk.list_objects(self.prefix + prefix)
        return SimpleNamespace(objects=[
            SimpleNamespace(key=item.key.removeprefix(self.prefix)) for item in listing.objects
        ])

    def exec(self, command, *, env, **options):
        mount = f"/mnt/archil/{self.prefix.rstrip('/')}"
        return self.disk.exec(command.replace(archil_io.APP, f"{mount}/app"),
                              env={**env, "ND_ROOT": mount}, **options)


def run_shift(disk, destination, options, *, expected_exit=0, expected_status="confirmed"):
    with patch.object(archil_io, "connect", return_value=disk), patch.object(cli, "OUT", destination):
        with patch.object(sys, "argv", ["nightdesk", "--disk", "isolated", "run", *options]):
            exit_code = 0
            try:
                cli.main()
            except SystemExit as exc:
                if exc.code != expected_exit:
                    raise
                exit_code = exc.code
            assert exit_code == expected_exit
    report = json.loads((destination / "run-report.json").read_bytes())
    with patch.object(archil_io, "connect", return_value=disk):
        cli.cmd_check_run(SimpleNamespace(report=destination / "run-report.json", disk="isolated"))
    assert report["stages"]["publish"]["status"] == expected_status
    return report


def run_shift_with_lost_acknowledgment(disk, destination, options):
    original = archil_io.run_remote
    committed = []

    def lose_acknowledgment(scope, command, **kwargs):
        result = original(scope, command, **kwargs)
        if command.startswith("night --coverage-id "):
            assert result["ok"] and "brief" in result
            committed.append(result)
            return {"ok": False, "error": "simulated disconnect after commit", "remote_failure": "transport"}
        return result

    with patch.object(archil_io, "run_remote", side_effect=lose_acknowledgment):
        report = run_shift(disk, destination, options, expected_status="confirmed_from_archil")
    [result] = committed
    stage = report["stages"]["publish"]
    assert stage["response_failure"] == "transport"
    assert 0 <= stage["recovery_seconds"] <= stage["seconds"]
    assert report["run"] == result["run_ts"] and report["published"] == result["wrote"]
    assert (destination / "latest_brief.md").read_text(encoding="utf-8") == result["brief"]
    html = (destination / "site/index.html").read_text(encoding="utf-8")
    assert "Confirmed from Archil · response lost in transit" in html and "archive lookup" in html
    restored = destination / "restored"
    with patch.object(archil_io, "connect", return_value=disk):
        cli.cmd_check_run(SimpleNamespace(report=destination / "run-report.json", disk="isolated", restore_to=restored))
    assert (restored / "latest_brief.md").read_bytes() == (destination / "latest_brief.md").read_bytes()
    assert (restored / "site/index.html").is_file()
    return report


def run_recovered_shift(disk, destination, options):
    """Omit the first ticker without an error, then let the real retry fetch it."""
    original = archil_io.run_remote
    retry_calls = []
    missing = WATCHLIST[0]
    healthy = ",".join(WATCHLIST[SHARDS::SHARDS])

    def omit_result(scope, command, **kwargs):
        if command == f"fetch-earnings --shard 0/{SHARDS}":
            return original(scope, f"{command} --tickers {healthy}", **kwargs)
        if command == f"fetch-earnings --shard 0/1 --tickers {missing}":
            retry_calls.append(command)
        return original(scope, command, **kwargs)

    with patch.object(archil_io, "run_remote", side_effect=omit_result):
        report = run_shift(disk, destination, options)
    assert len(retry_calls) == 1
    assert report["stages"]["earnings"]["retried_tickers"] == 1
    assert report["stages"]["earnings"]["recovered_tickers"] == 1
    assert report["stages"]["earnings"]["retry_tickers"] == [missing]
    assert report["stages"]["earnings"]["retry_recovered_tickers"] == [missing]
    assert report["source_failures"]["earnings"] == {}
    assert not report["publication_withheld"]
    assert report["source_coverage"]["earnings"]["confirmed"] == len(WATCHLIST)
    html = (destination / "site/index.html").read_text(encoding="utf-8")
    assert f"1 of 1 recovered on retry ({missing})" in html
    assert "Partial data refresh" not in html
    assert "Incomplete refreshes by source" not in html
    return report


def run_partial_shift(disk, destination, options, *, missing=1):
    """Hold one or more issuer earnings responses unavailable through retries."""
    original = archil_io.run_remote
    unavailable = WATCHLIST[:missing]
    attempts = []
    shards = {f"fetch-earnings --shard {index}/{SHARDS}": WATCHLIST[index::SHARDS]
              for index in range(SHARDS)}

    def fetch_with_gap(scope, command, **kwargs):
        if command in shards:
            affected = set(shards[command]).intersection(unavailable)
            healthy = [ticker for ticker in shards[command] if ticker not in affected]
            if not affected:
                return original(scope, command, **kwargs)
            result = original(scope, f"{command} --tickers {','.join(healthy)}", **kwargs)
            if missing == 1:
                result = {**result, "results": [
                    {**row, "ambiguous_history_dates": ["2026-10-31"]}
                    if row["ticker"] == "MU" else row for row in result.get("results", [])
                ]}
        elif command.startswith("fetch-earnings --shard 0/1 --tickers "):
            affected = set(command.split("--tickers ", 1)[1].split(","))
            assert affected <= set(unavailable)
            result = {"results": [], "errors": []}
        else:
            return original(scope, command, **kwargs)
        attempts.append(command)
        errors = [{"ticker": ticker, "error": "simulated source timeout"} for ticker in sorted(affected)]
        return {**result, "ok": False, "errors": result.get("errors", []) + errors}

    held = missing / len(WATCHLIST) > cli.FAIL_BUDGET
    with patch.object(archil_io, "run_remote", side_effect=fetch_with_gap):
        report = run_shift(disk, destination, options, expected_exit=3 if held else 0)
    assert len(attempts) == missing + min(SHARDS, missing)
    assert report["publication_withheld"] is held
    assert report["stages"]["earnings"]["retried_tickers"] == missing
    assert report["stages"]["earnings"]["recovered_tickers"] == 0
    assert report["stages"]["earnings"]["retry_tickers"] == sorted(unavailable)
    assert report["stages"]["earnings"]["retry_recovered_tickers"] == []
    assert report["source_failures"]["earnings"] == {ticker: "simulated source timeout" for ticker in unavailable}
    assert report["source_coverage"]["earnings"] == {
        "attempted": len(WATCHLIST), "confirmed": len(WATCHLIST) - missing, "skipped": False,
    }
    html = (destination / "site/index.html").read_text(encoding="utf-8")
    assert "Partial data refresh" in html and "Last available data may be shown" in html
    assert f"{len(WATCHLIST) - missing} of {len(WATCHLIST)} companies confirmed" in html
    tickers = ", ".join(unavailable)
    assert 'aria-label="Incomplete refreshes by source"' in html
    assert f"<th scope=\"row\">Earnings data</th><td>{tickers}</td>" in html
    brief_path = destination / "latest_brief.md"
    brief = brief_path.read_text(encoding="utf-8") if brief_path.is_file() else None
    archive_path = destination / "site/last-change/brief.md"
    archived = archive_path.read_text(encoding="utf-8") if archive_path.is_file() else None
    summary = render_summary(report, brief, "failure" if held else "success", archived_brief=archived)
    if held:
        assert archive_path.is_file()
        assert "<summary>Open the last published brief with changes</summary>" in summary
        assert archived.strip() in summary
        assert "| Verification and publication | Preview verified · publication held |" in summary
        assert "Verification and publication</th><td>Preview verified · publication held</td>" in html
    assert f"| Earnings data | {tickers} |" in summary
    (destination / "actions-summary.md").write_text(summary, encoding="utf-8")
    if missing == 1:
        expected = {"MU": ["2026-10-31"]}
        assert report["ambiguous_eps"] == expected
        raw = disk.get_object(f'coverage/{report["coverage_sha256"]}.json')
        assert json.loads(raw)["ambiguous_eps"] == expected
        assert "Conflicting provider EPS rows" in html and "MU · 2026-10-31" in html
        run = cli.find_committed_run(disk, report["attempt_id"], report["coverage_sha256"])
        assert run and run["ambiguous_eps"] == expected
    if not report["published"]:
        assert 'href="last-change/index.html"' in html
    if held:
        assert not report["published"] and "Publication held" in html
        assert "Publication withheld because coverage was incomplete." in html
    return report


def render_archived_shift(disk, destination, report, delivered_brief):
    archived = cli.find_committed_run(disk, report["attempt_id"], report["coverage_sha256"])
    if not archived or not archived["brief"]:
        raise ValueError("The published turn is missing its archived brief")
    with patch.object(archil_io, "connect", return_value=disk), patch.object(cli, "OUT", destination):
        with patch.object(sys, "argv", ["nightdesk", "--disk", "isolated", "site", "--brief", archived["brief"]]):
            cli.main()
    archived_brief = (destination / "site/brief.md").read_bytes()
    assert archived_brief == delivered_brief
    html = (destination / "site/index.html").read_text(encoding="utf-8")
    assert report["run"] in html and "Coverage by source" in html
    assert html.count(f"{len(WATCHLIST)} of {len(WATCHLIST)} companies confirmed") == 3
    assert 'class="evidence"' in html
    return {"source_attempt": report["attempt_id"], "archived_path": archived["brief"],
            "sha256": hashlib.sha256(archived_brief).hexdigest()}


def research_hashes(disk):
    keys = {item.key for prefix in ("briefs/", "notebook/") for item in disk.list_objects(prefix).objects}
    keys.update(key for key in ("beliefs.jsonl",) if disk.object_exists(key))
    return {key: hashlib.sha256(disk.get_object(key)).hexdigest() for key in sorted(keys)}


def earnings_hashes(disk):
    keys = [item.key for item in disk.list_objects("earnings/").objects
            if item.key.endswith("/history.jsonl") or "/snapshots/" in item.key]
    return {key: hashlib.sha256(disk.get_object(key)).hexdigest() for key in sorted(keys)}


def verify_historical_micron_release(disk, destination):
    """Use a synthetic seal and a real SEC exhibit within the isolated test disk."""
    from nightdesk.scenario_capture import complete_market_replay, encode, micron_release_from_archive, prepare, reconcile
    from nightdesk.market_capture import CALENDAR, MICRON_MONTHLY_SOURCE, capture
    from scripts.advance_micron_review import build_review, review_status
    from scripts.replay_bundle import sealed_scenarios_section

    accession = "0000723125-23-000018"
    filing = f"https://www.sec.gov/Archives/edgar/data/723125/000072312523000018/mu-20230328.htm"
    program = (
        "from nd_filings import archive_earnings_exhibits; "
        f"archive_earnings_exhibits('MU', {{'acc': {accession!r}, 'filed': '2023-03-28', 'url': {filing!r}}})"
    )
    command = f"PYTHONPATH={archil_io.PYLIB}:{archil_io.APP} python3 -c {shlex.quote(program)}"
    sec_env = {"SEC_UA": "NightDesk verification " + os.environ["SEC_CONTACT"]}
    result = disk.exec(command, stream=True, timeout_seconds=90, env=sec_env).wait()
    if result.exit_code:
        raise RuntimeError(f"Could not archive historical Micron exhibit: {result.stderr}")

    def fetch_public_edgar(url):
        program = ("from base64 import b64encode; from nd_common import get; "
                   f"print(b64encode(get({url!r})).decode('ascii'))")
        command = f"PYTHONPATH={archil_io.PYLIB}:{archil_io.APP} python3 -c {shlex.quote(program)}"
        fetched = disk.exec(command, stream=True, timeout_seconds=90, env=sec_env).wait()
        if fetched.exit_code:
            raise RuntimeError(f"Could not read public EDGAR document {url}: {fetched.stderr}")
        return base64.b64decode(fetched.stdout.strip(), validate=True)

    case = json.loads((ROOT / "examples/mu-fy23q2.json").read_bytes())
    reference = case["observations"]["adjusted_eps_reference"]
    prior = case["sources"][reference["source"]]
    observed = datetime.fromisoformat(case["cutoff"]) - timedelta(seconds=30)
    target = {
        "ticker": case["ticker"], "quarter": case["quarter"], "benchmark": case["benchmark"],
        "study_cohort": case["study_cohort"],
        "scheduled_release": {"at": case["cutoff"], "url": "https://example.org/synthetic-rehearsal"},
        "eps_reference": {**reference, **prior},
    }
    packet = prepare(encode(target), [], observed)
    digest = hashlib.sha256(encode(packet)).hexdigest()
    body = {"schema": 1, "packet": packet, "input_path": f"replays/scenario-inputs/{digest}.json",
            "proof": {"payload_sha256": digest, "observed_by_archil": observed.isoformat()}}
    path = f"replays/scenario-seals/{hashlib.sha256(encode(body)).hexdigest()}.json"
    disk.put_object(path, encode(body), "application/json")
    disk.put_object(body["input_path"], encode(packet), "application/json")
    receipt = {**body, "archive_path": path}

    raw = micron_release_from_archive(receipt, None, disk)
    assert json.loads(raw)["sources"]["release"]["accession"] == accession
    outcome = reconcile(receipt, raw, disk=disk, release_only=True)
    assert outcome["status"] == "market_not_evaluated"
    assert outcome["actual_release"]["url"] == case["sources"]["release"]["url"]
    assert outcome["reported_adjusted_eps"]["value"] == case["observations"]["adjusted_eps"]["value"]
    assert outcome["reported_gaap_eps"]["value"] == case["observations"]["gaap_eps"]["value"]
    assert outcome["reported_gaap_eps"]["locator"] != outcome["reported_adjusted_eps"]["locator"]
    assert outcome["reported_revenue"]["value"] == case["observations"]["revenue"]["value"]
    assert outcome["eps_surprise_usd_per_share"] == "-1.29" and outcome["checked_on_archil"] and outcome["checked_release_archive"]
    release_stage = destination / "synthetic-seal-release-stage"
    name = "micron-historical-pre-release-seal.json"
    destination.mkdir(parents=True, exist_ok=True)
    registry = destination / "synthetic-seal-registry.json"
    registry.write_bytes(encode({name: Path(path).stem}))
    acceptance = datetime.fromisoformat(outcome["actual_release"]["available"])
    status = review_status(disk, registry=registry, now=acceptance, edgar_fetch=fetch_public_edgar)
    assert status["edgar_corroboration"] == "confirmed"
    assert status["edgar"]["edgar_exhibit"] == outcome["actual_release"]["url"]
    assert status["edgar"]["fiscal_period_end"] == case["quarter_end"]
    (destination / "edgar-corroboration.json").write_bytes(encode(status))
    release_review = build_review(release_stage, disk, stage="release", registry=registry)
    assert release_review["accession"] == accession and release_review["seals_checked"] == 1
    assert build_review(release_stage, None, stage="release", registry=registry)["reused"]
    assert "Return scoring is pending" in sealed_scenarios_section(release_stage)
    print("Archived Micron exhibit: reconciled adjusted EPS of -1.91, release only (synthetic seal).")
    benchmark_url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2023-03-28&coed=2023-04-04"
    equity_url = MICRON_MONTHLY_SOURCE + "2023-03"
    # Use the captured historical rows to keep the Archil check independent of quote feeds.
    sources = {
        CALENDAR: (
            b"<table><tr><th>Holiday</th><th>Date</th><th>Market Status</th></tr>"
            b"<tr><td>Good Friday</td><td>April 07, 2023</td><td>Closed</td></tr></table>"
        ),
        benchmark_url: (
            b"observation_date,NASDAQCOM\n2023-03-28,11716.080\n2023-03-29,11926.240\n"
            b"2023-03-30,12013.470\n2023-03-31,12221.910\n2023-04-03,12189.450\n2023-04-04,12126.330\n"
        ),
        equity_url: (
            b"<table><tr><th>Date</th><th>Close</th></tr><tr><th>Mar 28</th><td>59.28</td></tr>"
            b"<tr><th>Mar 29</th><td>63.54</td></tr></table>"
        ),
    }
    market = capture(json.loads(raw), now=datetime.now(tz=observed.tzinfo),
                     fetch=sources.__getitem__, use_calendar=True)
    completed = complete_market_replay(raw, market)
    documents = destination / "market-sources"
    documents.mkdir(parents=True, exist_ok=True)
    for document in sources.values():
        (documents / hashlib.sha256(document).hexdigest()).write_bytes(document)
    seal_file, market_file, completed_file = (destination / name for name in ("seal.json", "market.json", "completed.json"))
    seal_file.write_bytes(encode(receipt))
    market_file.write_bytes(encode(market))
    completed_file.write_bytes(completed)
    args = ["nightdesk", "--disk", "isolated", "reconcile-scenario", str(seal_file), str(completed_file),
            "--verify-on-disk", "--market-receipt", str(market_file), "--market-documents", str(documents)]
    result = io.StringIO()
    with patch.object(archil_io, "connect", return_value=disk), patch.object(sys, "argv", args), redirect_stdout(result):
        cli.main()
    scored = json.loads(result.getvalue())
    assert scored["checked_market_documents"] and scored["checked_release_archive"]
    assert scored["reported_adjusted_eps"] == outcome["reported_adjusted_eps"]
    assert scored["observed_equity_return_pct"] == "7.19"
    assert round(float(scored["observed_relative_return_pp"]), 2) == 5.39
    assert len(scored["market_evidence"]["closes"]) == 4
    market_stage = destination / "synthetic-seal-market-stage"
    def unavailable(_):
        raise OSError("Simulated market feed unavailable")

    try:
        build_review(market_stage, disk, stage="market", registry=registry, fetch=unavailable)
    except OSError as exc:
        assert str(exc) == "Simulated market feed unavailable"
    else:
        raise AssertionError("Missing quotes should prevent publishing a market review")
    assert not market_stage.exists()
    assert "Return scoring is pending" in sealed_scenarios_section(release_stage)
    market_review = build_review(market_stage, disk, stage="market", registry=registry,
                                 fetch=sources.__getitem__)
    assert market_review["files_verified"] > release_review["files_verified"]
    assert build_review(market_stage, None, stage="market", registry=registry)["reused"]
    assert "stock +7.19%" in sealed_scenarios_section(market_stage)
    (destination / "reconciled.json").write_bytes(encode(scored))
    print("Completed Micron replay verified against the SEC exhibit and captured prices: stock +7.19%, Nasdaq-relative +5.39 pp.")
    return {"synthetic_seal": True, "real_sec_exhibit": True, "outcome": outcome,
            "market_acquisition": "historical FRED CSV and equity rows with a Nasdaq-format calendar fixture",
            "market_receipt": market, "completed_replay": json.loads(completed), "reconciled_outcome": scored,
            "release_review": release_review, "market_review": market_review}


def verify_archived_evidence(backing, destination):
    """Verify synthetic evidence and query historical EPS versions in Archil."""
    disk = IsolatedDisk(backing)
    archil_io.deploy(disk)
    path = "corpus/TEST/facts.jsonl"
    fact = {"c": "StockholdersEquity", "u": "USD", "s": None, "e": "2024-06-30", "filed": "2024-08-01"}
    rows = [json.dumps({**fact, "a": accession, "v": value}) for accession, value in (("A1", 100), ("A2", 170))]
    evidence = [{"path": path, "line": number, "line_sha256": hashlib.sha256(row.encode()).hexdigest()}
                for number, row in enumerate(rows, 1)]
    run = {"fact_conflicts": [{"label": "Synthetic same-day SEC conflict", "evidence": evidence}]}
    disk.put_object(path, ("\n".join(rows) + "\n").encode(), "application/x-ndjson")
    disk.put_object("runs.jsonl", (json.dumps(run) + "\n").encode(), "application/x-ndjson")
    intact = archil_io.run_remote(disk, "verify")
    assert intact["ok"] and intact["fact_conflicts"] == {"verified": 1, "errors": []}

    altered = [json.dumps({**fact, "a": "A1", "v": 999}), rows[1]]
    try:
        disk.put_object(path, ("\n".join(altered) + "\n").encode(), "application/x-ndjson")
        tampered = archil_io.run_remote(disk, "verify")
        assert not tampered["ok"]
        assert "evidence changed: corpus/TEST/facts.jsonl:L1" in tampered["fact_conflicts"]["errors"][0]["reason"]
    finally:
        disk.put_object(path, ("\n".join(rows) + "\n").encode(), "application/x-ndjson")
    disk.put_object("watchlist.json", b'{"tickers":{"TEST":{"name":"Synthetic issuer"}}}', "application/json")
    history = [
        {"d": "2026-12-09", "est": 1.05, "rep": value, "fetched": captured}
        for value, captured in ((1.20, "2026-12-09T22:00:00Z"), (1.18, "2026-12-10T22:00:00Z"),
                                (1.22, "2026-12-09T16:45:00-05:00"))
    ]
    disk.put_object("earnings/TEST/history.jsonl",
                    "".join(json.dumps(row) + "\n" for row in history).encode(), "application/x-ndjson")
    for key, consensus, captured, source in (
        ("prior", 1.00, "2026-12-09T22:00:00Z", "provider"),
        ("cutoff", 1.05, "2026-12-10T22:00:00Z", "provider"),
        ("seed", 9.99, "2026-12-09T22:00:00Z", "provider backfill"),
    ):
        snapshot = {"consensus": {"avg": consensus}, "observed_at": captured,
                    "fetched": "2026-12-09T21:00:00Z", "source": source}
        disk.put_object(f"earnings/TEST/snapshots/{key}.json", json.dumps(snapshot).encode(), "application/json")
    before = cli.get_packet(disk, "TEST", "2026-12-10T16:59:59-05:00")
    after = cli.get_packet(disk, "TEST", "2026-12-10T17:00:00-05:00")
    assert before["ok"] and after["ok"]
    assert [row["rep"] for row in before["surprise_history"]] == [1.20]
    assert [row["rep"] for row in before["provider_eps_versions"][0]["observations"]] == [1.22, 1.20]
    assert {row[1] for row in before["consensus_trail"]} == {1.00}
    assert {row[1] for row in after["consensus_trail"]} == {1.00, 1.05}
    assert [row["path"] for row in before["consensus_evidence"]] == ["earnings/TEST/snapshots/prior.json"]
    for evidence in after["consensus_evidence"]:
        archived = json.loads(disk.get_object(evidence["path"]))
        assert archived["consensus"]["avg"] == evidence["estimate"]
        assert archived["observed_at"] == evidence["observed_at"]
    assert [row["rep"] for row in before["surprise_history"]] == [1.20]
    assert [row["rep"] for row in after["surprise_history"]] == [1.18]
    current_packet = cli.get_packet(disk, "TEST")
    assert current_packet["surprise_history"] == after["surprise_history"]
    assert current_packet["provider_eps_versions"] == after["provider_eps_versions"]
    filing = {"acc": "SEC-CUTOFF", "form": "8-K", "filed": "2026-12-10", "items": "2.02"}
    disk.put_object("corpus/TEST/index.jsonl", (json.dumps(filing) + "\n").encode(), "application/x-ndjson")
    manifest = {**filing, "accepted_eastern": "2026-12-10T17:00:00", "exhibits": []}
    disk.put_object("corpus/TEST/exhibits/SEC-CUTOFF.json", json.dumps(manifest).encode(), "application/json")
    before_filing = cli.get_packet(disk, "TEST", filings_as_of="2026-12-10T21:59:59Z")
    at_filing = cli.get_packet(disk, "TEST", filings_as_of="2026-12-10T22:00:00Z")
    assert before_filing["recent_filings"] == before_filing["earnings_exhibits"] == []
    assert len(at_filing["recent_filings"]) == 1 and at_filing["earnings_exhibits"] == [manifest]
    assert at_filing["filing_evidence"][0]["acceptance_ref"] == "corpus/TEST/exhibits/SEC-CUTOFF.json"
    insider = {"acc": "FORM4", "filed": "2026-12-10", "buy_usd": 500_000,
               "accepted_at": "2026-12-10T22:00:01Z"}
    disk.put_object("corpus/TEST/insider/index.jsonl", (json.dumps(insider) + "\n").encode(), "application/x-ndjson")
    disk.put_object("notebook/TEST.md", b"Current dossier", "text/markdown")
    at_all = cli.get_packet(disk, "TEST", as_of="2026-12-10T22:00:00Z")
    after_all = cli.get_packet(disk, "TEST", as_of="2026-12-10T22:00:01Z")
    assert at_all["as_of"] == "2026-12-10T22:00:00+00:00"
    assert at_all["recent_filings"] == at_filing["recent_filings"]
    assert at_all["consensus_trail"] == after["consensus_trail"]
    assert at_all["insider_filings"] == [] and at_all["dossier"] is None
    assert len(after_all["insider_filings"]) == 1 and after_all["dossier"] is None
    assert cli.get_packet(disk, "TEST")["dossier"] == "Current dossier"
    versions, = after["provider_eps_versions"]
    assert [row["ref"] for row in versions["observations"]] == [
        "earnings/TEST/history.jsonl:L3", "earnings/TEST/history.jsonl:L1", "earnings/TEST/history.jsonl:L2",
    ]
    return {"fact_conflict": {"intact": intact["fact_conflicts"], "altered": tampered["fact_conflicts"]},
            "eps_cutoff": {"before": before, "after": after},
            "filing_cutoff": {"before": before_filing, "at": at_filing},
            "historical_packet": {"at": at_all, "after": after_all},
            "micron_release": verify_historical_micron_release(disk, destination)}


def expected_transcript_receipts(plan):
    cases = {
        ("AMD", "2023Q4", 3): ("amd-fy23q4", "current_call"),
        ("AMD", "2023Q4", 15): ("amd-fy23q4", "call_qa"),
        ("AMD", "2024Q1", 3): ("amd-fy24q1", "current_call"),
        ("AMD", "2024Q1", 10): ("amd-fy24q1", "call_qa"),
        ("AMD", "2024Q4", 2): ("amd-fy24q4", "current_call"),
        ("AMD", "2024Q4", 8): ("amd-fy24q4", "call_qa"),
        ("AMD", "2024Q2", 3): ("amd-fy24q2", "current_call"),
        ("AMD", "2024Q2", 11): ("amd-fy24q2", "call_qa"),
        ("AMD", "2024Q3", 4): ("amd-fy24q3", "current_call"),
        ("AMD", "2024Q3", 13): ("amd-fy24q3", "call_qa"),
        ("AMD", "2026Q2", 3): ("amd-fy26q2", "current_call"),
        ("AMD", "2026Q2", 9): ("amd-fy26q2", "call_qa"),
        ("AMD", "2026Q3", 1): ("amd-fy26q3", "current_call"),
        ("AMD", "2026Q3", 11): ("amd-fy26q3", "call_qa"),
        ("MU", "2026Q3", 10): ("mu-fy26q3", "current_call"),
        ("MU", "2026Q4", 9): ("mu-fy26q4", "current_call"),
        ("NVDA", "2026Q4", 6): ("nvda-fy26q4", "current_call"),
        ("NVDA", "2026Q4", 11): ("nvda-fy26q4", "call_qa"),
        ("NVDA", "2027Q2", 7): ("nvda-fy27q3", "prior_call"),
        ("NVDA", "2027Q3", 7): ("nvda-fy27q3", "call_qa"),
        ("NVDA", "2027Q3", 8): ("nvda-fy27q3", "current_call"),
    }
    expected = {}
    for locator in json.loads(plan.read_bytes()):
        key = locator["ticker"], locator["fiscal_quarter"], locator["page"]
        case_name, source = cases[key]
        case = json.loads((ROOT / "examples" / f"{case_name}.json").read_bytes())
        receipt = case["sources"][source]["receipt"]
        expected[key] = {**receipt, "available_at": locator["available_at"],
                         "timing_basis": "verified_at"}
    assert set(expected) == set(cases)
    return expected


def verify_transcript_shift(disk, report, expected):
    results = report["transcript_results"]
    assert len(results) == len(expected)
    assert report["stages"]["transcripts"]["confirmed"] == len(expected)
    by_ticker = {}
    for result in results:
        ticker, quarter = result["ticker"], result["fiscal_quarter"]
        receipt = expected[(ticker, quarter, result["page"])]
        assert result["status"] == "verified" and result["page_url"] == receipt["page_url"]
        if ticker == "AMD":
            assert result["index_sha256"] == report["transcript_discovery"]["index_sha256"]
        elif ticker == "MU":
            assert result["evidence_kind"] == "Prepared remarks"
        else:
            assert result["evidence_kind"] == "Publisher transcript"
        assert json.loads(disk.get_object(result["archive_path"])) == {
            "schema": 1, "ticker": ticker, "fiscal_quarter": quarter, "receipt": receipt,
        }
        by_ticker.setdefault(ticker, {})[result["archive_path"]] = receipt
    evidence = {}
    for ticker, receipts in by_ticker.items():
        captured = [datetime.fromisoformat(row["available_at"]) for row in receipts.values()]
        before_cutoff = (min(captured) - timedelta(seconds=1)).isoformat()
        complete_cutoff = max(captured).isoformat()
        before = cli.get_packet(disk, ticker, transcripts_as_of=before_cutoff)
        at = cli.get_packet(disk, ticker, transcripts_as_of=complete_cutoff)
        assert before["ok"] and at["ok"] and not before["transcript_receipts"]
        observed = {row["path"]: row["receipt"] for row in at["transcript_receipts"]}
        assert observed == receipts
        evidence[ticker] = {"available_at": complete_cutoff, "archived_pages": sorted(observed)}
    return evidence


def main():

    destination = Path(sys.argv[1]).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    backing = archil_io.connect(create=False)
    if not backing.object_exists(".pylib/.ok"):
        raise SystemExit("The Archil disk needs its Night Desk dependencies installed")
    disk = IsolatedDisk(backing)
    seed = run_shift(disk, destination / "seed", [
        "--watchlist", ",".join(WATCHLIST), "--as-of", "2026-11-16", "--lookback", "45",
        "--no-insiders", "--shards", str(SHARDS),
    ])
    live_options = ["--lookback", "45", "--shards", str(SHARDS), "--site"]
    plan = ROOT / "examples/nightly-transcript-plan.json"
    expected_receipts = expected_transcript_receipts(plan)
    live = run_shift(disk, destination / "live", [
        *live_options, "--discover-transcripts", "--transcript-plan", str(plan),
    ])
    assert live["stages"]["transcript_discovery"]["status"] == "completed", live["transcript_discovery"]
    assert live["transcript_discovery"]["ticker"] == "AMD"
    nvidia_discovery = live["nvidia_transcript_discovery"]
    assert nvidia_discovery["status"] == "completed", nvidia_discovery
    for discovery in (live["transcript_discovery"], nvidia_discovery):
        digest = Path(discovery["archive_path"]).stem
        assert archil_io.read_transcript_index(disk, discovery["ticker"], digest) == discovery
        observed = datetime.fromisoformat(discovery["observed_at"])
        prior = cli.get_packet(disk, discovery["ticker"], transcripts_as_of=(observed - timedelta(seconds=1)).isoformat())
        current = cli.get_packet(disk, discovery["ticker"], transcripts_as_of=observed.isoformat())
        assert prior["ok"] and prior["transcript_index"] is None
        assert current["ok"] and current["transcript_index"] == discovery
    nvidia_q3, = [row for row in nvidia_discovery["documents"] if row["fiscal_quarter"] == "2027Q3"]
    assert nvidia_q3["source"] == expected_receipts[("NVDA", "2027Q3", 8)]["source"]
    transcript_roundtrip = verify_transcript_shift(disk, live, expected_receipts)
    assert not live["skipped_sources"] and live["tickers_confirmed_for_attempted_sources"] == len(WATCHLIST)
    live_html = (destination / "live/site/index.html").read_text(encoding="utf-8")
    assert "Coverage by source" in live_html
    assert "Publisher transcript discovery</th><td>AMD index checked</td>" in live_html
    assert "NVIDIA transcript discovery</th><td>NVIDIA index checked</td>" in live_html
    assert live_html.count(">Prepared remarks</a>") == 2
    reviewed = len(expected_receipts)
    verified_locators = f"{reviewed} of {reviewed} locators verified"
    assert f"Publisher transcript locators</th><td>{verified_locators}</td>" in live_html
    live_summary = render_summary(live, None, "success")
    assert f"| Publisher transcript locators | {verified_locators} |" in live_summary
    (destination / "live" / "actions-summary.md").write_text(live_summary, encoding="utf-8")
    assert 'href="../run-report.json"' in live_html and "Run stages and timing" in live_html
    assert "Verification and publication</th><td>Completed</td>" in live_html
    assert set(live["source_coverage"]) == {"filings", "earnings", "insiders"}
    assert all(row == {"attempted": len(WATCHLIST), "confirmed": len(WATCHLIST), "skipped": False}
               for row in live["source_coverage"].values())
    before = research_hashes(disk)
    assert before, "The seed and live shifts produced no research to compare"
    source_before = earnings_hashes(disk)
    provider_updates = []
    for number in range(1, 4):
        target = destination / f"repeat-{number}"
        if number == 1:
            repeat = recovery = run_recovered_shift(disk, target, live_options)
        else:
            repeat = run_shift(disk, target, live_options)
        after = research_hashes(disk)
        source_after = earnings_hashes(disk)
        assert repeat["tickers_confirmed_for_attempted_sources"] == len(WATCHLIST)
        assert repeat["attempt_id"] != live["attempt_id"]
        if source_before == source_after:
            assert not repeat["published"] and repeat["verified_changes"] == 0
            summary = render_summary(repeat, None, "success")
            assert "**No verified changes**" in summary
            assert f"| SEC filings | {len(WATCHLIST)} / {len(WATCHLIST)} |" in summary
            assert before == after, "An unchanged shift modified the archived research"
            repeat_site = destination / f"repeat-{number}/site"
            assert 'href="last-change/index.html"' in (repeat_site / "index.html").read_text(encoding="utf-8")
            assert "Coverage by source" in (repeat_site / "last-change/index.html").read_text(encoding="utf-8")
            break
        changed_keys = sorted(key for key in source_before.keys() | source_after.keys()
                              if source_before.get(key) != source_after.get(key))
        provider_updates.append({"report": repeat, "changed_earnings_inputs": changed_keys})
        before, source_before = after, source_after
    else:
        raise SystemExit("Provider inputs changed on all three repeat runs")

    archived_view = render_archived_shift(
        disk, destination / "archived", live, (destination / "live/latest_brief.md").read_bytes(),
    )
    prior_brief = disk.get_object(archived_view["archived_path"])
    partial = run_partial_shift(disk, destination / "partial", live_options)
    assert disk.get_object(archived_view["archived_path"]) == prior_brief
    last_published = (repeat_site / "last-change/brief.md").read_bytes()
    if partial["published"]:
        partial_run = cli.find_committed_run(disk, partial["attempt_id"], partial["coverage_sha256"])
        assert partial_run and partial_run["brief"]
        last_published = disk.get_object(partial_run["brief"])
    archive_before = research_hashes(disk)
    runs_before = disk.get_object("runs.jsonl")
    withheld = run_partial_shift(disk, destination / "withheld", live_options, missing=2)
    with patch.object(archil_io, "connect", return_value=disk):
        cli.cmd_check_run(SimpleNamespace(report=destination / "withheld/run-report.json", disk="isolated"))
    assert (destination / "withheld/site/last-change/brief.md").read_bytes() == last_published
    assert research_hashes(disk) == archive_before
    assert disk.get_object("runs.jsonl") == runs_before
    publication_recovery = run_shift_with_lost_acknowledgment(disk, destination / "publication-recovery", live_options)
    verification = archil_io.run_remote(disk, "verify")
    expected_runs = 5 + len(provider_updates)
    assert verification["ok"] and verification["run_coverage"]["verified_runs"] == expected_runs
    retrospective = archil_io.run_remote(disk, "backtest")
    observed = archil_io.run_remote(disk, "backtest --point-in-time")
    assert retrospective["history_mode"] == "latest_provider_versions"
    assert observed["history_mode"] == "point_in_time"
    assert observed["prints_evaluated"] <= retrospective["prints_evaluated"]
    assert len(observed["folds"]) == observed["prints_evaluated"] + observed["insufficient_observed_history"]
    print("Backtest coverage:", json.dumps({
        "latest_provider_versions": retrospective["prints_evaluated"],
        "point_in_time": observed["prints_evaluated"],
        "insufficient_observed_history": observed["insufficient_observed_history"],
    }, sort_keys=True))
    evidence = {"watchlist": WATCHLIST, "shards_per_source": SHARDS,
                "seed": seed, "live": live, "repeat": repeat, "publication_recovery": publication_recovery, "unchanged_research_hashes": after,
                "transcript_roundtrip": transcript_roundtrip, "recovered_shift": recovery,
                "provider_updates": provider_updates, "archived_view": archived_view,
                "partial": partial, "withheld": withheld,
                "archil_verification": verification,
                "backtests": {"retrospective": retrospective, "point_in_time": observed},
                "synthetic_archive_evidence": verify_archived_evidence(backing, destination / "micron-historical")}
    (destination / "verification.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
