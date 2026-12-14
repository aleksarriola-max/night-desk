from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen

import pytest

from nightdesk.public_nightly import json_bytes, public_snapshot


@pytest.fixture
def report():
    return {
        "workflow": {"commit": "a" * 40, "attempt": "2", "run": "https://github.com/team/project/actions/runs/123"},
        "dry_run": False,
        "publication_withheld": False,
        "published": False,
        "run": "2026-12-13T05:30:10-05:00",
        "stages": {"publish": {"status": "confirmed_from_archil"}},
        "ticker_count": 2,
        "tickers_confirmed_for_attempted_sources": 2,
        "verified_changes": 0,
        "source_failures": {"filings": {}, "earnings": {}, "insiders": {}},
        "skipped_sources": [],
        "attempt_id": "b" * 32,
        "coverage_sha256": "c" * 64,
        "contact": "PRIVATE_SENTINEL",
    }


def export(report):
    return public_snapshot(report, repository="team/project", commit="a" * 40, run_id="123", run_attempt="2")


def test_complete_quiet_run_does_not_claim_a_new_brief(report):
    result = export(report)
    assert result["as_of"] == "2026-12-13T10:30:10+00:00"
    assert result["coverage"]["status"] == "complete"
    assert result["changes"] == {"status": "none", "verified_count": 0}
    assert result["brief_written"] is False
    assert b"PRIVATE_SENTINEL" not in json_bytes(result)


def test_scheduled_quiet_publication_keeps_its_receipt_after_manual_turn(tmp_path, report):
    import json
    from hashlib import sha256

    from nightdesk.promote_nightly import promote
    from nightdesk.public_nightly import write_public_artifact
    from scripts.carry_pages_nightly_state import merge_nightly_state
    from scripts.check_nightly_pages import scheduled_summary
    from scripts.review_nightly import scheduled_publication_proof

    state_path = tmp_path / "nightly-state.json"
    archived_brief = {**export(report), "brief_written": True,
                      "changes": {"status": "detected", "verified_count": 1}}
    state_path.write_bytes(json_bytes({
        "schema_version": 1, "latest_run": archived_brief, "latest_brief_run": archived_brief,
    }))

    def apply_run(run_id, minute, event):
        report["workflow"].update(event=event, run=f"https://github.com/team/project/actions/runs/{run_id}")
        report["run"] = f"2026-12-13T05:{minute}:10-05:00"
        snapshot = public_snapshot(report, repository="team/project", commit="a" * 40, run_id=run_id, run_attempt="2")
        artifact = tmp_path / run_id
        write_public_artifact(snapshot, artifact)
        assert promote(artifact, state_path, manifest_sha256=sha256((artifact / "manifest.json").read_bytes()).hexdigest(),
                       commit="a" * 40, run_id=run_id, run_attempt="2") == "promoted"
        return json.loads(state_path.read_bytes())

    scheduled = apply_run("124", "31", "schedule")
    receipt = scheduled["scheduled_publication"]
    assert receipt["brief_before"] == receipt["brief_after"] == archived_brief
    assert "No verified changes. The same complete brief remained available." in scheduled_publication_proof(receipt)
    assert 'href="https://github.com/team/project/actions/runs/124"' in scheduled_publication_proof(receipt)
    (tmp_path / "proof.html").write_text(scheduled_publication_proof(receipt), encoding="utf-8")
    assert "Complete brief before: 123. Complete brief after: 123." in scheduled_summary(tmp_path, "124")
    with pytest.raises(ValueError, match="does not match"):
        scheduled_summary(tmp_path, "125")
    manual = apply_run("125", "32", "workflow_dispatch")
    assert manual["latest_run"]["run_id"] == "125"
    assert manual["scheduled_publication"] == receipt
    assert merge_nightly_state(manual, scheduled) == manual


def test_partial_run_omits_failure_messages_and_zero_is_unknown(report):
    report["source_failures"]["filings"] = {"MU": "PRIVATE_SENTINEL"}
    report["tickers_confirmed_for_attempted_sources"] = 1
    result = export(report)
    assert result["coverage"]["status"] == "partial"
    assert result["coverage"]["sources"]["filings"]["incomplete_ticker_count"] == 1
    assert result["changes"]["status"] == "unknown"
    assert b"PRIVATE_SENTINEL" not in json_bytes(result)


@pytest.mark.parametrize("field", ["dry_run", "publication_withheld"])
def test_previews_cannot_be_exported(report, field):
    report[field] = True
    with pytest.raises(ValueError, match="no confirmed production result"):
        export(report)


def test_wrong_workflow_or_unconfirmed_run_cannot_be_exported(report):
    report["workflow"]["attempt"] = "1"
    with pytest.raises(ValueError, match="provenance"):
        export(report)
    report["workflow"]["attempt"] = "2"
    report["stages"]["publish"]["status"] = "unconfirmed"
    with pytest.raises(ValueError, match="no confirmed production result"):
        export(report)


def test_stage_rejects_truncation_and_late_arrival_without_replacing_valid_brief(tmp_path, report):
    from hashlib import sha256
    import json

    from nightdesk.promote_nightly import promote

    state = tmp_path / "public" / "nightly-state.json"

    def make_artifact(run_id, timestamp, *, partial=False):
        artifact = tmp_path / run_id
        artifact.mkdir()
        report["workflow"]["run"] = f"https://github.com/team/project/actions/runs/{run_id}"
        report["run"] = timestamp
        report["published"] = True
        report["source_failures"]["filings"] = {"MU": "PRIVATE_SENTINEL"} if partial else {}
        report["tickers_confirmed_for_attempted_sources"] = 1 if partial else 2
        identity = {"commit": "a" * 40, "run_id": run_id, "run_attempt": "2"}
        raw = json_bytes(public_snapshot(report, repository="team/project", **identity))
        (artifact / "nightly-public.json").write_bytes(raw)
        manifest = json_bytes({"schema_version": 1, **identity, "files": {
            "nightly-public.json": {"sha256": sha256(raw).hexdigest(), "bytes": len(raw)},
        }})
        (artifact / "manifest.json").write_bytes(manifest)
        return artifact, raw, {"manifest_sha256": sha256(manifest).hexdigest(), **identity}

    state.parent.mkdir()
    handler = partial(SimpleHTTPRequestHandler, directory=state.parent)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        server_thread = Thread(target=server.serve_forever, daemon=True)
        server_thread.start()

        def read_public():
            url = f"http://127.0.0.1:{server.server_port}/nightly-state.json"
            with urlopen(url, timeout=5) as response:
                return response.read()

        try:
            first, _, first_identity = make_artifact("123", "2026-12-13T10:30:00Z")
            second, raw, second_identity = make_artifact("124", "2026-12-14T10:30:00Z")
            assert promote(first, state, **first_identity) == "promoted"
            original = read_public()
            (second / "nightly-public.json").write_bytes(raw[:30])
            with pytest.raises(ValueError, match="digest or size mismatch"):
                promote(second, state, **second_identity)
            assert read_public() == original
            (second / "nightly-public.json").write_bytes(raw)
            assert promote(second, state, **second_identity) == "promoted"
            published = read_public()
            assert json.loads(published)["latest_brief_run"]["run_id"] == "124"
            assert promote(second, state, **second_identity) == "unchanged"
            assert promote(first, state, **first_identity) == "stale"
            assert read_public() == published

        finally:
            server.shutdown()
            server_thread.join()

    partial_artifact, _, partial_identity = make_artifact("125", "2026-12-15T10:30:00Z", partial=True)
    assert promote(partial_artifact, state, **partial_identity) == "promoted"
    result = json.loads(state.read_bytes())
    assert result["latest_run"]["run_id"] == "125"
    assert result["latest_brief_run"]["run_id"] == "124"


def test_staged_browser_files_keep_previous_release_during_truncated_update(tmp_path, report):
    import json
    from hashlib import sha256

    from shutil import copytree

    from scripts.build_replays import ROOT, build_collection
    from scripts.carry_pages_nightly_state import carry_pages_state
    from scripts.check_nightly_pages import wait_for_release
    from scripts.replay_bundle import create_manifest, write_review_page
    from scripts.stage_nightly_review import stage_review

    source = ROOT / "examples"
    registry = source / "upcoming" / "verified-seals.json"
    baseline, first, second = [tmp_path / name for name in ("baseline", "first", "second")]
    build_collection(source, baseline)
    for name in json.loads(registry.read_bytes()):
        (baseline / name).write_bytes((registry.parent / name).read_bytes())
    write_review_page(baseline)
    create_manifest(baseline)

    def artifact_for(run_id, day):
        artifact = tmp_path / run_id
        artifact.mkdir()
        report["workflow"]["run"] = f"https://github.com/team/project/actions/runs/{run_id}"
        report["run"] = f"2026-12-{day}T10:30:00Z"
        report["published"] = True
        identity = {"commit": "a" * 40, "run_id": run_id, "run_attempt": "2"}
        raw = json_bytes(public_snapshot(report, repository="team/project", **identity))
        (artifact / "nightly-public.json").write_bytes(raw)
        manifest = json_bytes({"schema_version": 1, **identity, "files": {
            "nightly-public.json": {"sha256": sha256(raw).hexdigest(), "bytes": len(raw)},
        }})
        (artifact / "manifest.json").write_bytes(manifest)
        return artifact, raw, {"manifest_sha256": sha256(manifest).hexdigest(), **identity}

    artifact_a, _, identity_a = artifact_for("123", 13)
    artifact_b, raw_b, identity_b = artifact_for("124", 14)
    assert stage_review(baseline, artifact_a, first, seal_registry=registry, **identity_a)[0] == "promoted"
    serving = first

    class StagingHandler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=serving, **kwargs)

    with ThreadingHTTPServer(("127.0.0.1", 0), StagingHandler) as server:
        server_thread = Thread(target=server.serve_forever, daemon=True)
        server_thread.start()

        def fetch(name):
            with urlopen(f"http://127.0.0.1:{server.server_port}/{name}", timeout=5) as response:
                return response.read()

        def publish_retry(_interval):
            nonlocal serving
            assert fetch("morning-brief.html") == (first / "morning-brief.html").read_bytes()
            serving = second

        try:
            assert wait_for_release(first, attempts=1, fetch=fetch) == 1
            (artifact_b / "nightly-public.json").write_bytes(raw_b[:30])
            with pytest.raises(ValueError, match="digest or size mismatch"):
                stage_review(first, artifact_b, second, seal_registry=registry, **identity_b)
            assert not second.exists()
            assert wait_for_release(first, attempts=1, fetch=fetch) == 1
            assert b'data-nightly-run="123"' in fetch("morning-brief.html")

            (artifact_b / "nightly-public.json").write_bytes(raw_b)
            assert stage_review(first, artifact_b, second, seal_registry=registry, **identity_b)[0] == "promoted"
            assert wait_for_release(second, attempts=2, fetch=fetch, pause=publish_retry) == 2
            with pytest.raises(ValueError, match="older than the verified baseline"):
                stage_review(second, artifact_a, tmp_path / "late", seal_registry=registry, **identity_a)
            assert b'data-nightly-run="124"' in fetch("morning-brief.html")
            state = json.loads(fetch("nightly-state.json"))
            assert state["latest_brief_run"]["run_id"] == "124"
            assert wait_for_release(second, attempts=1, fetch=fetch) == 1

            # The displayed brief survives when a different code artifact is restored.
            (second / "release-marker.txt").write_text("asset present only in the newer release", encoding="utf-8")
            create_manifest(second)
            previous_manifest = (first / "bundle-manifest.json").read_bytes()
            rollback = tmp_path / "rollback"
            copytree(first, rollback)
            assert carry_pages_state(rollback, seal_registry=registry, fetch=fetch).split("; ")[0] == "retained published nightly state"
            assert not (rollback / "release-marker.txt").exists()
            assert (first / "bundle-manifest.json").read_bytes() == previous_manifest
            for name in json.loads(registry.read_bytes()):
                if name.endswith("-pre-release-seal.json"):
                    assert (rollback / name).read_bytes() == (first / name).read_bytes()
            serving = rollback
            assert wait_for_release(rollback, attempts=1, fetch=fetch) == 1
            assert b'data-nightly-run="124"' in fetch("morning-brief.html")
            assert json.loads(fetch("nightly-state.json")) == state

            report["source_failures"]["filings"] = {"MU": "PRIVATE_SENTINEL"}
            report["tickers_confirmed_for_attempted_sources"] = 1
            artifact_c, _, identity_c = artifact_for("125", 15)
            stale_baseline = tmp_path / "partial-from-old-baseline"
            assert stage_review(first, artifact_c, stale_baseline, seal_registry=registry,
                                **identity_c)[0] == "promoted"
            before_carry = json.loads((stale_baseline / "nightly-state.json").read_bytes())
            assert before_carry["latest_brief_run"]["run_id"] == "123"
            carried = carry_pages_state(stale_baseline, seal_registry=registry, fetch=fetch)
            assert carried.split("; ")[0] == "combined staged and published nightly state"
            after_carry = json.loads((stale_baseline / "nightly-state.json").read_bytes())
            assert after_carry["latest_run"] == before_carry["latest_run"]
            assert after_carry["latest_brief_run"] == state["latest_brief_run"]
            combined_html = (stale_baseline / "morning-brief.html").read_bytes()
            assert b'data-nightly-run="125"' in combined_html
            assert b'<time datetime="2026-12-14T10:30:00+00:00">' in combined_html
            assert b"The earlier complete brief remains available." in combined_html
            partial_review = tmp_path / "partial"
            assert stage_review(rollback, artifact_c, partial_review, seal_registry=registry,
                                **identity_c)[0] == "promoted"
            serving = partial_review
            assert wait_for_release(partial_review, attempts=1, fetch=fetch) == 1
            partial_state = json.loads(fetch("nightly-state.json"))
            assert partial_state["latest_run"]["coverage"]["status"] == "partial"
            assert partial_state["latest_run"]["run_id"] == "125"
            assert partial_state["latest_run"]["brief_written"] is True
            assert partial_state["latest_brief_run"] == state["latest_brief_run"]
            html = fetch("morning-brief.html")
            assert b'data-nightly-run="125"' in html
            assert b'data-nightly-cutoff="2026-12-15T10:30:00+00:00"' in html
            assert b'<time datetime="2026-12-14T10:30:00+00:00">' in html
            assert b"PRIVATE_SENTINEL" not in html
        finally:
            server.shutdown()
            server_thread.join()


@pytest.mark.parametrize("field,value", [
    ("path", ".github/workflows/ci.yml"), ("head_branch", "other"),
    ("run_attempt", 1), ("conclusion", "failure"),
    ("event", "pull_request"), ("head_repository", {"full_name": "other/project"}),
])
def test_staging_checks_github_producer_before_accepting_artifact(field, value):
    from scripts.verify_nightly_producer import verified_commit

    good = {
        "path": ".github/workflows/nightly.yml", "id": 123, "run_attempt": 2, "head_branch": "main",
        "status": "completed", "conclusion": "success", "event": "schedule", "head_sha": "a" * 40,
        "head_repository": {"full_name": "team/project"}, "repository": {"full_name": "team/project"},
    }
    identity = {"repository": "team/project", "run_id": "123", "run_attempt": "2"}
    assert verified_commit(good, **identity) == "a" * 40
    with pytest.raises(ValueError, match="successful Night Shift"):
        verified_commit({**good, field: value}, **identity)
    jobs = {"jobs": [{"name": "night", "conclusion": "success", "steps": [{
        "name": "Store the separately verified publication inputs", "conclusion": "success",
    }]}]}
    if (field, value) == ("conclusion", "failure"):
        assert verified_commit({**good, field: value}, jobs=jobs, **identity) == "a" * 40
        jobs["jobs"][0]["steps"][0]["conclusion"] = "failure"
        with pytest.raises(ValueError, match="successful Night Shift"):
            verified_commit({**good, field: value}, jobs=jobs, **identity)
    else:
        with pytest.raises(ValueError, match="successful Night Shift"):
            verified_commit({**good, field: value}, jobs=jobs, **identity)


def test_nightly_sec_filing_rows_are_public_evidence_only(report):
    from scripts.review_workspaces import nightly_filing_section

    filing = {
        "ticker": "MU", "kind": "filing_high", "accession": "0000123456-26-000001",
        "form": "8-K", "filed": "2026-12-12",
        "source_url": "https://www.sec.gov/Archives/edgar/data/123456/000012345626000001/form8k.htm",
        "line": 3, "filing_sha256": "d" * 64, "line_sha256": "e" * 64,
        "private_preview": "PRIVATE_SENTINEL",
    }
    report.update(verified_changes=1, published=True, public_filing_changes=[filing, filing])
    result = export(report)
    assert len(result["filing_observations"]) == 1
    assert b"PRIVATE_SENTINEL" not in json_bytes(result)
    html = nightly_filing_section({"latest_brief_run": result})
    assert "New 8-K filing" in html and filing["source_url"] in html
    report["public_filing_changes"] = [{**filing, "source_url": "https://www.sec.gov.example.com/filing.htm"}]
    with pytest.raises(ValueError, match="SEC filing URL"):
        export(report)


def test_public_nightly_timings_are_normalized_and_exclude_raw_stage_details(report):
    from scripts.review_nightly import nightly_status

    report.update(started_at="2026-12-13T05:29:50-05:00", finished_at="2026-12-13T10:30:15Z",
                  seconds=25.316)
    report["stages"]["filings"] = {"seconds": 8.2, "err": "PRIVATE_SENTINEL"}
    report["stages"]["publish"]["seconds"] = 2.25
    result = export(report)
    assert result["timings"] == {
        "started_at": "2026-12-13T10:29:50+00:00", "finished_at": "2026-12-13T10:30:15+00:00",
        "verified_wall_seconds": 25.316, "phase_wall_seconds": {"filings": 8.2, "publish": 2.25},
    }
    html = nightly_status({"schema_version": 1, "latest_run": result, "latest_brief_run": None})
    assert "25.316 s" in html and "SEC filings · 8.200 s" in html
    assert b"PRIVATE_SENTINEL" not in json_bytes(result)
    report["finished_at"] = "2026-12-12T10:30:15Z"
    with pytest.raises(ValueError, match="timing window"):
        export(report)
