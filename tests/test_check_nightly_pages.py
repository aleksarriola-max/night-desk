import pytest

from scripts.check_nightly_pages import wait_for_release
from scripts.review_workspaces import WORKSPACE_SCRIPT_NAME


@pytest.mark.parametrize("with_state", [False, True])
def test_pages_comparison_requires_each_staged_file(tmp_path, with_state):
    filenames = [
        "bundle-manifest.json", "review.html", "morning-brief.html", "proof.html", "hero.html",
        "compare.html", "brief-reader-visibility-repeat.json", "micron-any-beat-pre-release-market-receipt.json",
        "latest-night.json", WORKSPACE_SCRIPT_NAME,
    ]
    if with_state:
        filenames.append("nightly-state.json")
    for name in filenames:
        (tmp_path / name).write_text(name, encoding="utf-8")

    def fetch(name):
        assert name in filenames
        return (tmp_path / name).read_bytes()

    assert wait_for_release(tmp_path, attempts=1, fetch=fetch) == 1
    pending = True

    def after_cache_refresh(name):
        nonlocal pending
        if name == "proof.html" and pending:
            pending = False
            return b"old Proof"
        return fetch(name)

    assert wait_for_release(tmp_path, attempts=2, fetch=after_cache_refresh, pause=lambda _: None) == 2
    for stale in ("review.html", "compare.html", "brief-reader-visibility-repeat.json",
                  "micron-any-beat-pre-release-market-receipt.json", "latest-night.json", WORKSPACE_SCRIPT_NAME):
        with pytest.raises(RuntimeError, match=f"last unverified file: {stale}"):
            wait_for_release(tmp_path, attempts=1, fetch=lambda name: b"old" if name == stale else fetch(name))



def test_pages_retries_if_manifest_changes_during_the_probe(tmp_path):
    filenames = ("bundle-manifest.json", "review.html", "morning-brief.html", "proof.html", "earnings-calendar.json")
    for name in filenames:
        (tmp_path / name).write_text(name, encoding="utf-8")
    manifest_reads = 0

    def racing_release(name):
        nonlocal manifest_reads
        if name == "bundle-manifest.json":
            manifest_reads += 1
            if manifest_reads == 2:
                return b"another release"
        return (tmp_path / name).read_bytes()

    assert wait_for_release(tmp_path, attempts=2, fetch=racing_release, pause=lambda _: None) == 2
    assert manifest_reads == 4



def test_carry_forward_cannot_use_a_manifest_superseded_during_the_read():
    from scripts.carry_pages_nightly_state import read_public_state

    reads = iter([b'{"schema":1,"files":{}}', b'{"schema":1,"files":{"nightly-state.json":{}}}'])

    def fetch(name):
        assert name == "bundle-manifest.json"
        return next(reads)

    with pytest.raises(ValueError, match="Published release changed"):
        read_public_state(fetch)


def test_carry_forward_rejects_conflicting_attempt_across_run_and_brief():
    from scripts.carry_pages_nightly_state import merge_nightly_state

    complete = {"run_id": "124", "run_attempt": "1", "as_of": "2026-12-14T10:30:00+00:00",
                "brief_written": True, "coverage": {"status": "complete"}}
    partial = {**complete, "run_id": "125", "as_of": "2026-12-15T10:30:00+00:00",
               "brief_written": False, "coverage": {"status": "partial"}}
    staged = {"schema_version": 1, "latest_run": partial, "latest_brief_run": complete}
    published = {"schema_version": 1, "latest_run": complete, "latest_brief_run": complete}
    assert merge_nightly_state(staged, published) == staged
    conflicting = {**complete, "as_of": "2026-12-14T10:30:01+00:00"}
    published["latest_run"] = published["latest_brief_run"] = conflicting
    with pytest.raises(ValueError, match="Conflicting nightly state for the same run"):
        merge_nightly_state(staged, published)


def test_carry_forward_retains_newer_legacy_run_with_the_same_archived_brief(tmp_path):
    import json
    from hashlib import sha256

    from scripts.build_replays import ROOT, build_collection
    from scripts.carry_pages_nightly_state import LEGACY_FILE, carry_pages_state
    from scripts.replay_bundle import MANIFEST, create_manifest, write_review_page

    examples = ROOT / "examples"
    registry = examples / "upcoming" / "verified-seals.json"
    candidate = tmp_path / "candidate"
    build_collection(examples, candidate)
    for name in json.loads(registry.read_bytes()):
        (candidate / name).write_bytes((registry.parent / name).read_bytes())
    write_review_page(candidate)
    create_manifest(candidate)
    original = json.loads((candidate / LEGACY_FILE).read_bytes())
    newer = "2026-12-14T15:00:00Z"
    published = {**original, "disk": "internal-disk-name", "runs": [
        {**original["runs"][0], "ts": newer}, *original["runs"],
    ]}
    document = json.dumps(published).encode()
    manifest = json.dumps({"schema": 1, "files": {
        LEGACY_FILE: {"bytes": len(document), "sha256": sha256(document).hexdigest()},
    }}).encode()
    fetch = {MANIFEST: manifest, LEGACY_FILE: document}.__getitem__
    assert carry_pages_state(candidate, seal_registry=registry, fetch=fetch) == "retained published legacy nightly state"
    carried = json.loads((candidate / LEGACY_FILE).read_bytes())
    assert carried["brief"] == original["brief"] and carried["claims"] == original["claims"]
    assert carried["runs"][0]["ts"] == newer and "disk" not in carried
    assert newer in (candidate / "hero.html").read_text(encoding="utf-8")
    assert carry_pages_state(candidate, seal_registry=registry, fetch=fetch) == "staged legacy nightly state is current"


def test_carry_forward_uses_one_manifest_to_choose_the_nightly_format():
    from scripts.carry_pages_nightly_state import LEGACY_FILE, STATE_FILE, read_public_state
    from scripts.replay_bundle import MANIFEST

    old = b'{"schema":1,"files":{"latest-night.json":{"bytes":6,"sha256":"unused"}}}'
    promoted = b'{"schema":1,"files":{"nightly-state.json":{"bytes":6,"sha256":"unused"}}}'
    responses = iter([(MANIFEST, old), (LEGACY_FILE, b"legacy"), (MANIFEST, promoted)])

    def fetch(name):
        expected_name, payload = next(responses)
        assert name == expected_name
        assert name != STATE_FILE
        return payload

    with pytest.raises(ValueError, match="Published release changed"):
        read_public_state(fetch)


def test_carry_forward_reads_both_nightly_records_from_one_release():
    import json
    from hashlib import sha256

    from scripts.carry_pages_nightly_state import LEGACY_FILE, STATE_FILE, read_public_state
    from scripts.replay_bundle import MANIFEST

    files = {STATE_FILE: b"structured", LEGACY_FILE: b"archive"}
    manifest = {"schema": 1, "files": {
        name: {"bytes": len(data), "sha256": sha256(data).hexdigest()} for name, data in files.items()
    }}
    published = {MANIFEST: json.dumps(manifest).encode(), **files}
    assert read_public_state(published.__getitem__) == files
    published[LEGACY_FILE] = b"changed"
    with pytest.raises(ValueError, match="Pages manifest: latest-night.json"):
        read_public_state(published.__getitem__)
