"""Measure deterministic replay fan-out on a scratch Archil prefix or locally."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import shlex
import subprocess
import sys
import tempfile
from time import perf_counter
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
WORKER = Path(__file__).with_name("replay_benchmark_worker.py")
ENGINE = ROOT / "nightdesk" / "replay.py"


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def file_corpus():
    return sorted(path for path in (ROOT / "examples").glob("*.json")
                  if re.fullmatch(r"(amd|avgo|mu|nvda)-fy\d+q[1-4]", path.stem))


def clean_scratch_prefix(disk, prefix):
    if not re.fullmatch(r"benchmarks/night-desk(?:-incremental)?/[a-f0-9]{32}", prefix):
        raise ValueError("Refusing to clean an unrecognized benchmark prefix")
    remote = f"/mnt/archil/{prefix}"
    program = (
        "import pathlib, shutil; "
        f"p=pathlib.Path({remote!r}); "
        "assert p.resolve() == p and p.parent.name in ('night-desk', 'night-desk-incremental'); "
        "shutil.rmtree(p) if p.exists() else None; assert not p.exists()"
    )
    result = disk.exec("python3 -c " + shlex.quote(program), timeout_seconds=20)
    if result.exit_code:
        raise RuntimeError("Could not confirm cleanup of the isolated benchmark directory")


def run_benchmark(output, disk_name=None, repetitions=3):
    sys.path.insert(0, str(ROOT))
    from nightdesk.replay import phases

    cases = file_corpus()
    inputs = {path.name: sha256(path.read_bytes()).hexdigest() for path in cases}
    corpus_digest = sha256(encoded(inputs)).hexdigest()
    files = {f"cases/{path.name}": path.read_bytes() for path in cases}
    files.update({"worker.py": WORKER.read_bytes(), "replay.py": ENGINE.read_bytes(),
                  "inputs.json": encoded(inputs)})
    expected = sha256(encoded({name: sha256(encoded(phases(files[f"cases/{name}"]))).hexdigest()
                                for name in inputs})).hexdigest()
    source_revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    samples = []
    logical_execs = 0
    disk = None
    prefix = None
    cleanup_verified = False

    def cleanup():
        nonlocal cleanup_verified
        clean_scratch_prefix(disk, prefix)
        cleanup_verified = True

    try:
        with ExitStack() as scope:
            scratch = scope.enter_context(tempfile.TemporaryDirectory(prefix="night-desk-benchmark-"))
            if disk_name:
                from nightdesk import archil_io
                disk = archil_io.connect(disk_name, create=False)
                prefix = f"benchmarks/night-desk/{uuid4().hex}"
                target = "/mnt/archil/" + prefix
                scope.callback(cleanup)
            else:
                target = scratch
            for name, contents in files.items():
                if disk is not None:
                    disk.put_object(f"{prefix}/{name}", contents, "application/octet-stream")
                else:
                    path = Path(target, name)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(contents)

            def invoke(*args):
                start = perf_counter()
                if disk is not None:
                    result = disk.exec(f"python3 {target}/worker.py {' '.join(map(str, args))}", timeout_seconds=60)
                    if result.exit_code:
                        raise RuntimeError(f"Archil worker exit {result.exit_code}")
                else:
                    result = subprocess.run(
                        [sys.executable, str(Path(target, "worker.py")), *map(str, args)],
                        check=True, capture_output=True, text=True, timeout=60,
                    )
                return {**json.loads(result.stdout), "wall_seconds": round(perf_counter() - start, 6)}

            for repeat in range(repetitions):
                for workers in ((1, 4) if repeat % 2 == 0 else (4, 1)):
                    attempt = f"{repeat}-{workers}"
                    start = perf_counter()
                    with ThreadPoolExecutor(max_workers=workers) as pool:
                        parts = list(pool.map(lambda index: invoke("worker", attempt, workers, index), range(workers)))
                    logical_execs += workers
                    merged = invoke("verify", attempt, workers)
                    logical_execs += 1
                    if merged["result_sha256"] != expected or merged["case_count"] != len(inputs):
                        raise RuntimeError("Worker configurations produced different replay results")
                    samples.append({"repeat": repeat + 1, "workers": workers, "wall_seconds": round(perf_counter() - start, 6),
                                    "parts": parts, "verification": merged})
    except Exception as error:
        output.parent.mkdir(parents=True, exist_ok=True)
        diagnostics = output.with_name(output.stem + "-diagnostics.json")
        diagnostics.write_bytes(encoded({
            "schema": 1, "status": "failed", "error_type": type(error).__name__,
            "scratch_prefix": prefix, "scratch_cleanup_verified": cleanup_verified,
        }) + b"\n")
        raise
    report = {"schema": 1, "backend": "archil" if disk is not None else "local",
              "revision": source_revision, "engine_sha256": sha256(files["replay.py"]).hexdigest(),
              "worker_sha256": sha256(files["worker.py"]).hexdigest(),
              "region": os.environ.get("ARCHIL_REGION", "aws-us-east-1") if disk is not None else None,
              "orchestrator_python": platform.python_version(), "inputs": inputs,
              "corpus_sha256": corpus_digest, "reference_result_sha256": expected, "samples": samples,
              "default_exec_calls": logical_execs if disk is not None else 0}
    if disk is not None:
        report.update(scratch_prefix=prefix, scratch_cleanup_verified=cleanup_verified)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded(report) + b"\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--disk", help="Name of an existing scratch Archil disk. Omit for local mode.")
    parser.add_argument("--repetitions", type=int, choices=range(1, 4), default=3)
    args = parser.parse_args()
    run_benchmark(args.output, args.disk, args.repetitions)
