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
