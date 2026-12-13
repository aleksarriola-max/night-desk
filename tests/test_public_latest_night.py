import json
from pathlib import Path

from nightdesk.public_latest_night import public_latest_night
from scripts.review_polish import load_night


def test_archived_overview_publishes_only_allowlisted_fields(tmp_path):
    raw = json.loads(Path("docs/evidence/latest-night.json").read_bytes())
    raw["disk"] = "PRIVATE_SENTINEL"
    raw["runs"][0]["error"] = "PRIVATE_SENTINEL"
    raw["claims"][0]["text"] += " PRIVATE_SENTINEL"
    raw["claims"][0]["evidence"] = json.dumps([
        {**row, "preview": "PRIVATE_SENTINEL"} for row in json.loads(raw["claims"][0]["evidence"])
    ])
    public = public_latest_night(raw)
    assert public_latest_night(public) == public
    assert "PRIVATE_SENTINEL" not in json.dumps(public)
    assert len(public["claims"]) == 6
    assert public["setups"]
    assert {key for row in public["claims"] for part in json.loads(row["evidence"]) for key in part} == {
        "path", "line", "line_sha256"}

    rendered = load_night(tmp_path)
    assert len(rendered["claims"]) == 6
    assert b'"preview"' not in (tmp_path / "latest-night.json").read_bytes()
