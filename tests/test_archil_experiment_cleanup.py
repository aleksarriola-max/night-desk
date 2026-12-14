import json
from types import SimpleNamespace

import pytest

from nightdesk import archil_io
from scripts.measure_archil_replays import clean_scratch_prefix, run_benchmark


def test_fan_out_cleans_only_its_prefix_when_staging_fails(monkeypatch, tmp_path):
    class FailedStageDisk:
        def put_object(self, name, contents, content_type):
            self.prefix = name.split("/cases/")[0]
            raise OSError("staging interrupted")

        def exec(self, command, timeout_seconds):
            assert f"/mnt/archil/{self.prefix}" in command
            assert "assert not p.exists()" in command
            assert timeout_seconds == 20
            self.cleaned = True
            return SimpleNamespace(exit_code=0)

    disk = FailedStageDisk()
    monkeypatch.setattr(archil_io, "connect", lambda _name, *, create: disk)
    output = tmp_path / "receipt.json"
    with pytest.raises(OSError, match="staging interrupted"):
        run_benchmark(output, "scratch-disk", 1)
    assert disk.cleaned
    assert not output.exists()
    diagnostic = json.loads((tmp_path / "receipt-diagnostics.json").read_bytes())
    assert diagnostic["status"] == "failed"
    assert diagnostic["scratch_prefix"] == disk.prefix
    assert diagnostic["scratch_cleanup_verified"] is True


@pytest.mark.parametrize("prefix", ["benchmarks/night-desk", "benchmarks/../production", "briefs/2026-12-12.md"])
def test_fan_out_refuses_cleanup_outside_an_experiment_prefix(prefix):
    with pytest.raises(ValueError, match="unrecognized benchmark prefix"):
        clean_scratch_prefix(object(), prefix)
