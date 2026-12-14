from types import SimpleNamespace

import pytest

from nightdesk.cli import prepare_run_mode


class Disk:
    def __init__(self):
        self.objects = {}

    def list_objects(self, prefix):
        return SimpleNamespace(objects=[
            SimpleNamespace(key=key) for key in self.objects if key.startswith(prefix)
        ])

    def get_object(self, key):
        return self.objects[key]

    def put_object(self, key, data, media_type):
        self.objects[key] = data


def test_historical_disk_can_retry_its_cutoff_then_transition_once_to_live():
    disk = Disk()
    prepare_run_mode(disk, "2026-11-17")
    disk.objects["watchlist.json"] = b"{}"
    prepare_run_mode(disk, "2026-11-17")
    with pytest.raises(SystemExit, match="different cutoff"):
        prepare_run_mode(disk, "2026-08-26")
    prepare_run_mode(disk, None)
    with pytest.raises(SystemExit, match="different cutoff"):
        prepare_run_mode(disk, "2026-11-17")


def test_historical_run_rejects_a_legacy_disk_with_live_data():
    disk = Disk()
    disk.objects["earnings/NVDA/history.jsonl"] = b"{}"
    before = disk.objects.copy()
    with pytest.raises(SystemExit, match="Existing data"):
        prepare_run_mode(disk, "2026-11-17")
    assert disk.objects == before


def test_remote_exec_classifies_transport_and_invalid_response(monkeypatch):
    from types import SimpleNamespace

    from nightdesk import archil_io

    monkeypatch.setenv("SEC_CONTACT", "contact@example.test")
    monkeypatch.setattr(archil_io.time, "sleep", lambda _: None)

    def offline(*args, **kwargs):
        raise TimeoutError("connection dropped")

    unavailable = SimpleNamespace(exec=offline)
    assert archil_io.run_remote(unavailable, "fetch-filings")["remote_failure"] == "transport"

    for stdout in ("", "gateway returned non-JSON", "null", "[]"):
        response = SimpleNamespace(exit_code=0, stdout=stdout, stderr="")
        disk = SimpleNamespace(exec=lambda *args, **kwargs: SimpleNamespace(wait=lambda: response))
        assert archil_io.run_remote(disk, "fetch-filings")["remote_failure"] == "invalid_response"


def test_committed_result_requires_matching_receipt_bytes(monkeypatch):
    import hashlib
    import json

    from nightdesk import cli

    result = {"run_ts": "2026-12-13T10:30:00Z", "changes": 0, "wrote": False, "brief": "No changes"}
    raw = json.dumps(result)
    record = {"ts": result["run_ts"], "changes": 0, "wrote": False,
              "result_sha256": hashlib.sha256(raw.encode()).hexdigest()}
    monkeypatch.setattr(cli.A, "read", lambda _, key: raw if key == "attempts/completed/attempt.json" else None)
    assert cli.read_committed_result(object(), "attempt", record) == result
    assert cli.read_committed_result(object(), "different", record) is None
    assert cli.read_committed_result(object(), "attempt", {**record, "changes": 1}) is None
    assert cli.read_committed_result(object(), "attempt", {**record, "result_sha256": "0" * 64}) is None


def test_stage_coverage_marks_missing_and_partial_shard_results():
    from nightdesk.cli import stage_coverage

    result = stage_coverage(["AAA", "BBB", "CCC", "DDD"], [
        {"ok": False, "error": "transport interrupted"},
        {"ok": True, "results": [{"ticker": "AAA", "status": "ok"},
                                 {"ticker": "BBB", "status": "ok", "partial": "TimeoutError"},
                                 {"ticker": "CCC", "status": "no_data"}]},
    ])
    assert result == {
        "BBB": "partial result (TimeoutError)",
        "CCC": "no_data",
        "DDD": "no confirmed result from this source",
    }


def test_retry_recovers_only_issuers_with_confirmed_results(monkeypatch):
    from nightdesk import cli

    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    monkeypatch.setattr(cli, "pexec", lambda *_: [
        {"ok": False, "results": [{"ticker": "AAA"}], "deferred": ["DDD"],
         "errors": [{"ticker": "AAA", "error": "partial response"}]},
    ])

    def retry(_, command, **kwargs):
        if command.endswith("--tickers DDD"):
            return {"ok": True, "results": [{"ticker": "DDD"}]}
        assert command.endswith("--tickers AAA,BBB,CCC")
        return {"ok": True, "results": [{"ticker": "BBB"}, {"ticker": "CCC", "partial": "TimeoutError"}]}

    monkeypatch.setattr(cli.A, "run_remote", retry)
    expected = ("AAA", "BBB", "CCC", "DDD")
    outcomes, attempts = cli.pexec_retry(object(), "fetch-filings", "", 1, expected)
    assert attempts == {
        "deferred_rounds": 1, "deferred_ticker_attempts": 1, "retried_tickers": 3, "recovered_tickers": 1,
        "retry_tickers": ["AAA", "BBB", "CCC"], "retry_recovered_tickers": ["BBB"],
    }
    assert cli.stage_coverage(expected, outcomes) == {
        "AAA": "no confirmed result from this source", "CCC": "partial result (TimeoutError)",
    }


def test_failed_tickers_keep_parallel_capacity_on_retry(monkeypatch):
    from nightdesk import cli

    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    monkeypatch.setattr(cli, "pexec", lambda *_: [{"ok": False}, {"ok": False}])

    def fetch(_, command, *, today):
        tickers = command.split("--tickers ", 1)[1].split(",")
        assert len(tickers) == 2
        return {"ok": True, "results": [{"ticker": ticker} for ticker in tickers]}

    monkeypatch.setattr(cli.A, "run_remote", fetch)
    expected = ("AAA", "BBB", "CCC", "DDD")
    outcomes, attempts = cli.pexec_retry(object(), "fetch-filings", "", 2, expected)
    assert attempts["recovered_tickers"] == 4
    assert cli.stage_coverage(expected, outcomes) == {}


@pytest.mark.parametrize("plan_ticker", ["AAA", "AMD"])
def test_run_receipt_and_failure_budget_include_silent_shard_failure(monkeypatch, tmp_path, plan_ticker):
    import json

    from nightdesk import cli, transcript

    disk = Disk()
    disk.objects["watchlist.json"] = b'{"tickers":{"AAA":{},"BBB":{}}}'
    monkeypatch.setattr(cli, "OUT", tmp_path)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("NIGHT_SCHEDULE_CRON", "30 10 * * *")
    monkeypatch.setenv("GITHUB_REPOSITORY", "example/night-desk")
    monkeypatch.setenv("GITHUB_RUN_ID", "12")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", "revision")
    monkeypatch.setattr(cli.A, "load_env", lambda: None)
    monkeypatch.setattr(cli.A, "connect", lambda _: disk)
    monkeypatch.setattr(cli.A, "read", lambda *_: None)
    monkeypatch.setattr(cli, "prepare", lambda *_: None)
    monkeypatch.setattr(transcript, "read_plan", lambda _: [{"ticker": plan_ticker}])
    discovery = {"ticker": "AMD", "index_sha256": "verified-index"}
    monkeypatch.setattr(transcript, "discover_amd_transcripts", lambda: discovery)
    monkeypatch.setattr(cli.A, "store_transcript_index", lambda *_: "transcripts/AMD/index.json")

    def refresh_plan(_, rows, *, discovery):
        assert rows == [{"ticker": plan_ticker}]
        if plan_ticker == "AMD":
            assert discovery["index_sha256"] == "verified-index"
            assert discovery["archive_path"] == "transcripts/AMD/index.json"
        else:
            assert discovery == {"ticker": "AMD", "status": "skipped"}
        return [{"status": "verified"}]

    monkeypatch.setattr(transcript, "refresh_transcripts", refresh_plan)
    monkeypatch.setattr(cli, "pexec_retry", lambda *args: ([
        {"ok": True, "results": [{"ticker": "AAA", "new": []}]},
        {"ok": False, "error": "exec disappeared", "remote_failure": "transport"},
    ], {}))
    def preview_with_changes(_, command, **kwargs):
        assert "--no-write" in command
        return {"ok": True, "brief": "Partial brief", "changes": 1, "wrote": False,
                "tickers": 2, "run_ts": "2026-12-12T10:00:00Z"}

    monkeypatch.setattr(cli.A, "run_remote", preview_with_changes)
    args = SimpleNamespace(disk="demo", as_of=None, seed_estimates=None, watchlist=None,
                           lookback=45, shards=2, no_earnings=True, no_insiders=True,
                           dry=False, site=False, discover_transcripts=True, transcript_plan="plan.json")
    with pytest.raises(SystemExit) as failure:
        cli.cmd_run(args)
    assert failure.value.code == 3
    assert "BBB" in json.loads(disk.get_object("coverage.json"))["failed"]
    report = json.loads((tmp_path / "run-report.json").read_text(encoding="utf-8"))
    assert report["stages"]["earnings"]["skipped"]
    assert report["stages"]["filings"]["remote_failures"] == {"transport": 1}
    assert report["workflow"] == {
        "event": "schedule", "attempt": "1", "commit": "revision", "schedule_cron": "30 10 * * *",
        "run": "https://github.com/example/night-desk/actions/runs/12",
    }
    assert report["skipped_sources"] == ["earnings", "insiders"]
    assert report["stages"]["transcript_discovery"]["status"] == ("completed" if plan_ticker == "AMD" else "skipped")
    assert report["stages"]["transcripts"]["confirmed"] == report["stages"]["transcripts"]["attempted"] == 1
    assert set(report["source_coverage"]) == {"filings", "earnings", "insiders"}
    assert report["source_coverage"]["filings"] == {"attempted": 2, "confirmed": 1, "skipped": False}
    assert report["source_coverage"]["earnings"] == {"attempted": 0, "confirmed": 0, "skipped": True}
    snapshot = disk.get_object(f'coverage/{report["coverage_sha256"]}.json')
    assert json.loads(snapshot)["skipped_sources"] == report["skipped_sources"]
    assert json.loads(snapshot)["by_source"] == report["source_coverage"]
    assert report["tickers_confirmed_for_attempted_sources"] == 1
    assert report["source_failures"]["filings"]["BBB"] == "no confirmed result from this source"

    assert report["stages"]["publish"]["status"] == "confirmed"
    assert report["published"] is False
    assert report["publication_withheld"] is True
    assert report["verified_changes"] == 1
    held = json.loads(disk.get_object(f'attempts/held/{report["attempt_id"]}.json'))
    assert held["failed_tickers"] == ["BBB"] and held["published"] is False
    assert "runs.jsonl" not in disk.objects
    assert (tmp_path / "latest_brief.md").read_text(encoding="utf-8").startswith("> Preview.")

    def lose_confirmation(*args, **kwargs):
        checkpoint = json.loads((tmp_path / "run-report.json").read_bytes())
        assert checkpoint["stages"]["publish"]["status"] == "started"
        return {"ok": False, "error": "exec disconnected"}

    monkeypatch.setattr(cli.A, "run_remote", lose_confirmation)
    with pytest.raises(SystemExit) as failure:
        cli.cmd_run(args)
    assert failure.value.code == 1
    report = json.loads((tmp_path / "run-report.json").read_bytes())
    assert report["stages"]["publish"]["status"] == "unconfirmed"
    assert report["published"] is None
    assert report["coverage_sha256"]
    assert "BBB" in report["source_failures"]["filings"]


def test_recovered_run_requires_unique_attempt_and_resolved_journal():
    import json

    from nightdesk import cli

    disk = Disk()
    rows = [
        {"attempt_id": "a", "coverage_sha256": "same", "wrote": False},
        {"attempt_id": "b", "coverage_sha256": "same", "wrote": True},
    ]
    disk.objects["runs.jsonl"] = "\n".join(json.dumps(row) for row in rows).encode()
    assert cli.find_committed_run(disk, "b", "same") == rows[1]
    assert cli.find_committed_run(disk, "b", "other") is None
    disk.objects[".night-publish.json"] = b"{}"
    assert cli.find_committed_run(disk, "b", "same") is None

def test_check_run_uses_the_local_attempt_without_creating_a_disk(monkeypatch, tmp_path, capsys):
    import json
    from nightdesk import cli

    disk = Disk()
    attempt, coverage = "a" * 32, "b" * 64
    row = {"attempt_id": attempt, "coverage_sha256": coverage, "wrote": True, "brief": "briefs/night.md"}
    report = tmp_path / "run-report.json"
    report.write_text(json.dumps(row), encoding="utf-8")
    disk.objects["runs.jsonl"] = json.dumps(row).encode()

    def connect(name, *, create):
        assert name == "existing" and create is False
        return disk

    monkeypatch.setattr(cli.A, "connect", connect)
    args = SimpleNamespace(report=report, disk="existing")
    cli.cmd_check_run(args)
    legacy = json.loads(capsys.readouterr().out)
    assert legacy["archived_run"] == row and legacy["archived_response_verified"] is None

    from hashlib import sha256

    response = json.dumps({"run_ts": "2026-12-13T10:30:00Z", "changes": 1, "wrote": True, "brief": "Example"}).encode()
    committed = {**row, "ts": "2026-12-13T10:30:00Z", "changes": 1, "result_sha256": sha256(response).hexdigest()}
    key = f"attempts/completed/{attempt}.json"
    disk.objects["runs.jsonl"] = json.dumps(committed).encode()
    disk.objects[key] = response
    cli.cmd_check_run(args)
    assert json.loads(capsys.readouterr().out)["archived_response_verified"] is True

    report.write_text(json.dumps({**row, "verified_changes": 0, "published": False}), encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        cli.cmd_check_run(args)
    assert error.value.code == 1
    mismatch = json.loads(capsys.readouterr().out)
    assert mismatch["status"] == "run_report_mismatch"
    assert mismatch["mismatched_report_fields"] == ["verified_changes", "published"]
    assert mismatch["archived_response_verified"] is True

    report.write_text(json.dumps({**row, "verified_changes": None, "published": None}), encoding="utf-8")
    cli.cmd_check_run(args)
    assert json.loads(capsys.readouterr().out)["status"] == "confirmed_from_archil"
    disk.objects[key] = response + b" "
    with pytest.raises(SystemExit) as error:
        cli.cmd_check_run(args)
    assert error.value.code == 1
    assert json.loads(capsys.readouterr().out)["status"] == "archived_response_unverified"

    disk.objects[".night-publish.json"] = b"{}"
    with pytest.raises(SystemExit) as error:
        cli.cmd_check_run(args)
    assert error.value.code == 1
    pending = json.loads(capsys.readouterr().out)
    assert pending["status"] == "unconfirmed" and pending["publication_journal"] == "pending"
    assert disk.objects[".night-publish.json"] == b"{}"

def test_check_run_confirms_a_held_publication_by_digest(monkeypatch, tmp_path, capsys):
    import hashlib
    import json
    from nightdesk import cli

    attempt = "a" * 32
    stages = {"earnings": {"retried_tickers": 2, "recovered_tickers": 0,
                          "retry_tickers": ["AMD", "AVGO"], "retry_recovered_tickers": []}}
    coverage_raw = json.dumps({"retries_by_source": stages}).encode()
    coverage = hashlib.sha256(coverage_raw).hexdigest()
    disk = Disk()
    disk.objects[f"coverage/{coverage}.json"] = coverage_raw
    key = f"attempts/held/{attempt}.json"
    original = {"attempt_id": attempt, "coverage_sha256": coverage,
                "reason": "coverage_budget_exceeded", "published": False,
                "run": "2026-12-12T10:30:00Z", "ticker_count": 3, "failed_tickers": ["AMD", "AVGO"]}
    disk.objects[key] = json.dumps(original).encode()
    report = tmp_path / "run-report.json"
    report_data = {"attempt_id": attempt, "coverage_sha256": coverage, "run": original["run"], "ticker_count": 3,
                   "publication_withheld": True, "published": False,
                   "stages": stages,
                   "source_failures": {"earnings": {"AMD": "timeout", "AVGO": "timeout"}},
                   "held_receipt_sha256": hashlib.sha256(disk.objects[key]).hexdigest()}
    report.write_text(json.dumps(report_data), encoding="utf-8")
    monkeypatch.setattr(cli.A, "connect", lambda *args, **kwargs: disk)
    args = SimpleNamespace(report=report, disk="existing")
    cli.cmd_check_run(args)
    confirmed = json.loads(capsys.readouterr().out)
    assert confirmed["status"] == "publication_withheld" and not confirmed["mismatched_report_fields"]
    report.write_text(json.dumps({**report_data, "stages": {}}), encoding="utf-8")
    with pytest.raises(SystemExit, match="1"):
        cli.cmd_check_run(args)
    assert json.loads(capsys.readouterr().out)["mismatched_report_fields"] == ["stages.retry_diagnostics"]
    changed = {**report_data, "ticker_count": 4, "source_failures": {"earnings": {"AMD": "timeout"}}}
    report.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(SystemExit, match="1"):
        cli.cmd_check_run(args)
    rejected = json.loads(capsys.readouterr().out)
    assert rejected["status"] == "run_report_mismatch"
    assert rejected["mismatched_report_fields"] == ["ticker_count", "source_failures"]
    report.write_text(json.dumps(report_data), encoding="utf-8")
    disk.objects[key] = json.dumps({**original, "published": True}).encode()
    with pytest.raises(SystemExit) as failure:
        cli.cmd_check_run(args)
    assert failure.value.code == 1
    assert json.loads(capsys.readouterr().out)["status"] == "unconfirmed"



def test_ambiguous_earnings_dates_are_pinned_without_counting_as_source_failure(monkeypatch, tmp_path):
    import hashlib
    import json
    from nightdesk import cli

    disk = Disk()
    disk.objects["watchlist.json"] = b'{"tickers":{"AAA":{}}}'
    expected = {"AAA": ["2026-12-09"]}
    monkeypatch.setattr(cli, "OUT", tmp_path)
    monkeypatch.setattr(cli.A, "load_env", lambda: None)
    monkeypatch.setattr(cli.A, "connect", lambda _: disk)
    monkeypatch.setattr(cli.A, "read", lambda *_: None)
    monkeypatch.setattr(cli, "prepare", lambda *_: None)

    def fetch(_, command, *args):
        row = {"ticker": "AAA", "status": "ok", "new": []}
        if command == "fetch-earnings":
            row["ambiguous_history_dates"] = expected["AAA"]
        return [{"ok": True, "results": [row]}], {}

    def preview(_, command, **kwargs):
        assert "--no-write" in command
        return {"ok": True, "brief": "Ambiguous EPS", "changes": 0, "wrote": False,
                "tickers": 1, "run_ts": "2026-12-12T10:00:00Z"}

    monkeypatch.setattr(cli, "pexec_retry", fetch)
    monkeypatch.setattr(cli.A, "run_remote", preview)
    cli.cmd_run(SimpleNamespace(disk="demo", as_of=None, seed_estimates=None, watchlist=None,
                                lookback=45, shards=1, no_earnings=False, no_insiders=True,
                                dry=True, site=False))
    report = json.loads((tmp_path / "run-report.json").read_bytes())
    snapshot = disk.get_object(f'coverage/{report["coverage_sha256"]}.json')
    assert hashlib.sha256(snapshot).hexdigest() == report["coverage_sha256"]
    assert json.loads(snapshot)["ambiguous_eps"] == report["ambiguous_eps"] == expected
    assert report["source_failures"]["earnings"] == {}
    assert report["tickers_confirmed_for_attempted_sources"] == 1
    assert report["publication_withheld"] is False



def test_backtest_cli_explains_why_point_in_time_results_are_empty(monkeypatch, capsys):
    from nightdesk import cli

    disk = Disk()
    monkeypatch.setattr(cli.A, "connect", lambda *args, **kwargs: disk)
    monkeypatch.setattr(cli.A, "deploy", lambda *_: None)

    def backtest(_, command):
        assert command == "backtest --point-in-time"
        return {"history_mode": "point_in_time", "prints_evaluated": 0, "tickers": 4,
                "insufficient_observed_history": 71, "caveats": [], "rows": []}

    monkeypatch.setattr(cli.A, "run_remote", backtest)
    cli.cmd_backtest(SimpleNamespace(disk="demo", point_in_time=True, json=False))
    output = capsys.readouterr().out
    assert "Events skipped for insufficient observed history: 71." in output
    assert "No scored events. Beat rates and intervals are unavailable." in output


def test_nightly_summary_distinguishes_no_changes_partial_coverage_and_failed_execution():
    from scripts.nightly_summary import render_summary

    report = {
        "workflow": {"event": "schedule", "attempt": "2", "schedule_cron": "30 10 * * *"},
        "started_at": "2026-12-14T02:07:06Z",
        "run": "2026-12-14T02:07:33Z",
        "finished_at": "2026-12-13T21:07:34-05:00",
        "attempt_id": "a" * 32, "coverage_sha256": "b" * 64,
        "published": False, "publication_withheld": False, "dry_run": False, "verified_changes": 0,
        "ticker_count": 3, "tickers_confirmed_for_attempted_sources": 2, "seconds": 8.123,
        "stages": {
            "filings": {"skipped": False, "seconds": 4.125, "retried_tickers": 2, "recovered_tickers": 1,
                        "retry_recovered_tickers": ["BBB"],
                        "remote_failures": {"transport": 1, "invalid_response": 2}},
            "insiders": {"skipped": True, "seconds": 0},
            "transcripts": {"attempted": 2, "confirmed": 1, "seconds": 0.25},
            "publish": {"status": "confirmed_from_archil", "seconds": 1.8},
        },
        "source_failures": {"filings": {"AAA": "partial result"}},
        "source_coverage": {
            "filings": {"attempted": 3, "confirmed": 2, "skipped": False},
            "insiders": {"attempted": 0, "confirmed": 0, "skipped": True},
        },
    }
    summary = render_summary(report, "Sample brief", "success")
    assert "Execution **Succeeded**" in summary
    assert "**No verified changes**" in summary
    assert "| Workflow trigger | Scheduled |" in summary
    assert "| Configured cron (UTC) | `30 10 * * *` |" in summary
    assert "| CLI started (UTC) | 2026-12-14 02:07:06 |" in summary
    assert "| Archil report timestamp (UTC) | 2026-12-14 02:07:33 |" in summary
    assert "| CLI finished (UTC) | 2026-12-14 02:07:34 |" in summary
    assert "| Workflow attempt | 2 |" in summary
    assert f"| Archil attempt ID | `{'a' * 32}` |" in summary
    assert f"| Coverage SHA-256 | `{'b' * 64}` |" in summary
    assert "| SEC filings | 2 / 3 |" in summary
    assert "| SEC filings | AAA |" in summary
    assert "| SEC insider filings | Skipped |" in summary
    assert "| SEC filings | 1 company incomplete · 1 of 2 recovered on retry (BBB) · 1 Archil transport failure · 2 invalid Archil responses | 4.125 s |" in summary
    assert "| Publisher transcript locators | 1 of 2 locators verified | 0.250 s |" in summary
    assert "| Verification and publication | Confirmed from Archil | 1.800 s |" in summary
    assert "Sample brief" in summary
    recovered_stages = {**report["stages"], "publish": {
        "status": "confirmed_from_archil", "seconds": 2, "response_failure": "transport", "recovery_seconds": .2,
    }}
    recovered = render_summary({**report, "stages": recovered_stages}, "Recovered brief", "success")
    assert "| Verification and publication | Confirmed from Archil · response lost in transit | 2.000 s · 0.200 s archive lookup |" in recovered

    failed = render_summary({**report, "published": None, "verified_changes": None}, None, "failure")
    assert "Execution **Failed**" in failed
    assert "**Publication unconfirmed**" in failed
    assert "| Verified changes | Unconfirmed |" in failed
    assert "Run report unavailable" in render_summary(None, None, "failure")
    preview_stages = {**report["stages"], "publish": {"status": "confirmed", "seconds": 1.8}}
    held = render_summary({**report, "publication_withheld": True, "stages": preview_stages},
                          "Unpublished preview", "failure",
                          archived_brief="Published brief from the prior run")
    assert "Publication held" in held
    assert "| Verification and publication | Preview verified · publication held | 1.800 s |" in held
    assert "<summary>Open the unpublished preview</summary>" in held
    assert held.index("Unpublished preview") < held.index("Open the last published brief with changes")
    assert "Published brief from the prior run" in held

def test_schedule_check_requires_schedule_identity_and_matches_the_report_attempt(monkeypatch, tmp_path, capsys):
    import io
    import json
    import sys
    from datetime import time

    from scripts import check_nightly_schedule
    from scripts.check_nightly_schedule import scheduled_status

    assert scheduled_status([])["status"] == "awaiting_first_scheduled_run"
    url = "https://github.com/aleksarriola-max/night-desk/actions/runs/12"
    run = {"id": 12, "event": "schedule", "head_branch": "main", "path": ".github/workflows/nightly.yml",
           "head_sha": "a" * 40, "html_url": url, "run_attempt": 2, "status": "completed",
           "conclusion": "success", "created_at": "2026-12-13T10:30:00Z"}
    report = {"workflow": {"event": "schedule", "commit": run["head_sha"], "run": url, "attempt": "2"},
              "attempt_id": "b" * 32, "coverage_sha256": "c" * 64,
              "stages": {"publish": {"status": "confirmed"}}, "verified_changes": 0}
    assert scheduled_status([run], report)["report_verified"] is True
    with_cron = {**report, "workflow": {**report["workflow"], "schedule_cron": "30 10 * * *"}}
    status = scheduled_status([run], with_cron)
    assert status["schedule_cron"] == "30 10 * * *"
    assert status["cadence"]["created_offset_seconds"] == 0
    with pytest.raises(ValueError, match="differs from the report"):
        scheduled_status([run], with_cron, expected_utc=time(9, 30))
    report_path = tmp_path / "saved-report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    requests = []

    def get_attempt(request, *, timeout):
        requests.append(request.full_url)
        if request.full_url.startswith("https://raw.githubusercontent.com/"):
            return io.BytesIO(b'on:\n  schedule:\n    - cron: "30 10 * * *"  # UTC\n  workflow_dispatch:\njobs:\n')
        return io.BytesIO(json.dumps(run).encode())

    monkeypatch.setattr(check_nightly_schedule, "urlopen", get_attempt)
    monkeypatch.setattr(sys, "argv", ["check_nightly_schedule.py", "--report", str(report_path)])
    check_nightly_schedule.main()
    assert requests == [
        "https://api.github.com/repos/aleksarriola-max/night-desk/actions/runs/12/attempts/2",
        f"https://raw.githubusercontent.com/aleksarriola-max/night-desk/{run['head_sha']}/.github/workflows/nightly.yml",
    ]
    verified = json.loads(capsys.readouterr().out)
    assert verified["report_verified"] is True
    assert verified["workflow_cron"] == "30 10 * * *"
    requests.clear()
    older = {**run, "id": 11, "html_url": url.replace("/12", "/11"), "head_sha": "d" * 40}

    def get_history(request, *, timeout):
        requests.append(request.full_url)
        if "per_page=7" in request.full_url:
            return io.BytesIO(json.dumps({"workflow_runs": [run, older]}).encode())
        cron = "00 9 * * *" if older["head_sha"] in request.full_url else "30 10 * * *"
        return io.BytesIO(f'on:\n  schedule:\n    - cron: "{cron}"\njobs:\n'.encode())

    monkeypatch.setattr(check_nightly_schedule, "urlopen", get_history)
    monkeypatch.setattr(sys, "argv", ["check_nightly_schedule.py", "--history", "7"])
    check_nightly_schedule.main()
    history = json.loads(capsys.readouterr().out)["recent_scheduled_runs"]
    assert [row["workflow_cron"] for row in history] == ["30 10 * * *", "00 9 * * *"]
    assert len(requests) == 3
    with pytest.raises(ValueError, match="requires a scheduled run URL"):
        check_nightly_schedule.report_attempt_url({"workflow": {**report["workflow"], "run": url + "/artifacts"}})

    assert scheduled_status([run])["report_verified"] is False
    measured = {**run, "created_at": "2026-12-13T02:11:33Z",
                "run_started_at": "2026-12-13T02:12:00Z", "run_attempt": 1}
    assert scheduled_status([measured], expected_utc=time(10, 30))["cadence"] == {
        "same_day_reference_utc": "2026-12-13T10:30:00+00:00",
        "created_offset_seconds": -29907,
        "attempt_started_at": "2026-12-13T02:12:00Z",
        "first_attempt_queue_seconds": 27,
    }
    from datetime import datetime

    before = datetime.fromisoformat("2026-12-13T10:29:59+00:00")
    after = datetime.fromisoformat("2026-12-13T10:30:01+00:00")
    early = scheduled_status([measured], expected_utc=time(10, 30))
    previous_window = check_nightly_schedule.observe_daily_window(early, time(10, 30), before)
    assert previous_window["most_recent_due_at"] == "2026-12-12T10:30:00+00:00"
    assert previous_window["creation_observed_since_due"] is True
    new_window = check_nightly_schedule.observe_daily_window(early, time(10, 30), after)
    assert new_window["most_recent_due_at"] == "2026-12-13T10:30:00+00:00"
    assert new_window["creation_observed_since_due"] is False
    assert new_window["seconds_since_due"] == 1
    rerun = {**measured, "run_attempt": 2}
    assert scheduled_status([rerun], expected_utc=time(10, 30))["cadence"]["first_attempt_queue_seconds"] is None
    with pytest.raises(ValueError, match="outside the scheduled workflow"):
        scheduled_status([{**run, "event": "workflow_dispatch"}])
    with pytest.raises(ValueError, match="differs from the scheduled run"):
        scheduled_status([{**run, "run_attempt": 1}], report)
