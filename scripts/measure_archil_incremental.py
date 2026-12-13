"""Compare warm Night Desk replay on unchanged and partially revised corpora."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from decimal import Decimal
from hashlib import sha256
import json
import os
import shlex
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter, sleep
from uuid import uuid4

from measure_archil_replays import ENGINE, ROOT, encoded, file_corpus

WORKER = Path(__file__).with_name("incremental_replay_worker.py")


def fixture(*, sweep=False):
    original = {path.name: path.read_bytes() for path in file_corpus()}
    mutations = {}
    for name, raw in sorted(original.items()):
        case = json.loads(raw)
        close = case["observations"]["after_close"]
        close["value"] = str(Decimal(close["value"]) + Decimal("0.01"))
        mutations[name] = encoded(case)
    selected = list(mutations)[::7]
    snapshots = {"unchanged": original}
    if sweep:
        first = next(iter(mutations))
        snapshots["single"] = {**original, first: mutations[first]}
    snapshots["partial"] = {**original, **{name: mutations[name] for name in selected}}
    if sweep:
        snapshots["full"] = mutations
        snapshots["cold"] = original
    return snapshots


def benchmark(output, disk_name, repetitions, *, sweep=False):
    sys.path.insert(0, str(ROOT))
    from nightdesk.replay import phases

    snapshots = fixture(sweep=sweep)
    inputs = {scenario: {name: sha256(raw).hexdigest() for name, raw in cases.items()}
              for scenario, cases in snapshots.items()}
    reference = {scenario: sha256(encoded({name: sha256(encoded(phases(raw))).hexdigest()
                                           for name, raw in cases.items()})).hexdigest()
                 for scenario, cases in snapshots.items()}
    change_inventory = {scenario: sorted(name for name in hashes if hashes[name] != inputs["unchanged"][name])
                        for scenario, hashes in inputs.items()}
    changed = change_inventory["partial"]
    disk = None
    samples = []
    with ExitStack() as scope:
        local = scope.enter_context(tempfile.TemporaryDirectory(prefix="night-desk-incremental-"))
        if disk_name:
            from nightdesk import archil_io
            disk = archil_io.connect(disk_name, create=False)
            prefix = f"benchmarks/night-desk-incremental/{uuid4().hex}"
            remote = f"/mnt/archil/{prefix}"

            def cleanup():
                program = (
                    "import pathlib, shutil; "
                    f"p=pathlib.Path({remote!r}); "
                    "assert p.parent == pathlib.Path('/mnt/archil/benchmarks/night-desk-incremental'); "
                    "assert len(p.name) == 32 and all(c in '0123456789abcdef' for c in p.name); "
                    "shutil.rmtree(p) if p.exists() else None; assert not p.exists()"
                )
                command = "python3 -c " + shlex.quote(program)
                result = disk.exec(command, timeout_seconds=20)
                if result.exit_code:
                    raise RuntimeError("Could not confirm cleanup of the isolated benchmark directory")

            scope.callback(cleanup)

        def stage(name, raw):
            if disk is not None:
                disk.put_object(f"{prefix}/{name}", raw, "application/octet-stream")
            else:
                path = Path(local, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)

        for scenario, cases in snapshots.items():
            for name, raw in cases.items():
                stage(f"snapshots/{scenario}/{name}", raw)
        stage("worker.py", WORKER.read_bytes())
        stage("replay.py", ENGINE.read_bytes())

        def invoke(*args):
            command = list(map(str, args))
            started = perf_counter()
            if disk is not None:
                result = disk.exec(f"python3 {remote}/worker.py {' '.join(command)}", timeout_seconds=60)
                if result.exit_code:
                    raise RuntimeError(f"Incremental replay {args[0]} failed: {result.stderr[-400:]}")
            else:
                result = subprocess.run([sys.executable, str(Path(local, "worker.py")), *command],
                                        capture_output=True, text=True, check=True, timeout=60)
            return {**json.loads(result.stdout), "wall_seconds": round(perf_counter() - started, 6)}

        seed = invoke("seed", "unchanged", "seed")
        for repeat in range(1, repetitions + 1):
            configurations = [(scenario, workers) for scenario in snapshots for workers in (1, 4)]
            for scenario, workers in configurations if repeat % 2 else reversed(configurations):
                attempt = f"{repeat}-{scenario}-{workers}"
                started = perf_counter()
                plan = invoke("plan", scenario, attempt)
                if (plan["input_sha256"] != sha256(encoded(inputs[scenario])).hexdigest()
                        or plan["dirty"] != (sorted(inputs[scenario]) if scenario == "cold" else change_inventory[scenario])):
                    raise ValueError("Planner invalidation disagrees with independent fixture")
                active = min(workers, plan["reprocessed"])
                work = []
                dispatch_seconds = 0.0
                if active:
                    dispatched = perf_counter()
                    with ThreadPoolExecutor(max_workers=active) as pool:
                        work = list(pool.map(lambda index: invoke("worker", scenario, attempt, index, active),
                                             range(active)))
                    dispatch_seconds = perf_counter() - dispatched
                checked = invoke("verify", scenario, attempt, 0, active)
                if (checked["result_sha256"] != reference[scenario] or checked["case_count"] != seed["case_count"]
                        or sum(row["reprocessed"] for row in work) != plan["reprocessed"]):
                    raise ValueError("Incremental result differs from an independent full replay")
                samples.append({"scenario": scenario, "repeat": repeat, "configured_workers": workers,
                                "active_workers": active, "reused": plan["reused"], "reprocessed": plan["reprocessed"],
                                "detect_seconds": plan["wall_seconds"], "replay_seconds": round(dispatch_seconds, 6),
                                "verify_seconds": checked["wall_seconds"], "workers": work,
                                "total_seconds": round(perf_counter() - started, 6), "result_sha256": checked["result_sha256"]})
    receipt = {"schema": 1, "backend": "archil" if disk is not None else "local",
               "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "region": os.environ.get("ARCHIL_REGION", "aws-us-east-1") if disk is not None else None,
               "engine_sha256": sha256(ENGINE.read_bytes()).hexdigest(), "fixture": "synthetic_close_plus_0.01",
               "inputs": inputs, "changed_cases": changed, "reference_sha256": reference,
               "seed_seconds_not_timed": seed["wall_seconds"], "samples": samples,
               "default_exec_calls": 2 + sum(2 + s["active_workers"] for s in samples) if disk is not None else 0}
    if disk is not None:
        receipt["scratch_cleanup_verified"] = True
    if sweep:
        receipt.update(schema=2, repeats=repetitions, changed_cases_by_scenario=change_inventory)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded(receipt) + b"\n")


@contextmanager
def temporary_pilot_disk():
    """Create and delete only the scratch disk provisioned by the current pilot."""
    import archil

    archil.configure(api_key=os.environ["ARCHIL_API_KEY"], region=os.environ.get("ARCHIL_REGION", "aws-us-east-1"))
    name = f"nd-incremental-pilot-{uuid4().hex[:12]}"
    disk = archil.create_disk(name=name).disk
    if disk.name != name:
        raise ValueError("Archil did not return the unique pilot disk")
    try:
        yield name
    finally:
        disk.delete()
        for _ in range(6):
            if not any(item.name == name for item in archil.list_disks()):
                break
            sleep(1)
        else:
            raise RuntimeError("Could not confirm the pilot disk was deleted")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument("--disk")
    backend.add_argument("--temporary-pilot-disk", action="store_true",
                         help="provision and remove an isolated disk for the one-pass sweep")
    parser.add_argument("--repetitions", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--sweep", action="store_true", help="compare warm 0, 1, 8, and all changes plus an empty cache")
    args = parser.parse_args()
    if args.temporary_pilot_disk:
        if not args.sweep or args.repetitions != 1:
            parser.error("a temporary pilot disk requires --sweep --repetitions 1")
        with tempfile.TemporaryDirectory(prefix="night-desk-pilot-receipt-") as temporary:
            pending = Path(temporary) / "receipt.json"
            with temporary_pilot_disk() as disk_name:
                benchmark(pending, disk_name, args.repetitions, sweep=True)
            receipt = json.loads(pending.read_bytes())
            receipt["temporary_disk_deleted"] = True
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(encoded(receipt) + b"\n")
    else:
        benchmark(args.output, args.disk, args.repetitions, sweep=args.sweep)
