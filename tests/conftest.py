import os, sys, tempfile
_ROOT = tempfile.mkdtemp(prefix="nd_disk_")
os.environ["ND_ROOT"] = _ROOT
os.environ["ND_TODAY"] = "2026-12-11"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "remote"))
import shutil, pytest


@pytest.fixture(autouse=True)
def fresh_disk():
    for n in os.listdir(_ROOT):
        shutil.rmtree(os.path.join(_ROOT, n), ignore_errors=True) if os.path.isdir(os.path.join(_ROOT, n)) else os.remove(os.path.join(_ROOT, n))
    yield _ROOT
