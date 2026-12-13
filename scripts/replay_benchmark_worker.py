"""Run one shard or verify all shards from a fresh process against pinned inputs."""

from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter

from replay import phases


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def main(mode, attempt, worker_count, index=0):
    start = perf_counter()
    root = Path(__file__).resolve().parent
    inputs = json.loads((root / "inputs.json").read_bytes())
    names = sorted(inputs)
    output = root / "results" / attempt
    output.mkdir(parents=True, exist_ok=True)
    if mode == "worker":
        selected = names[index::worker_count]
        rows = {}
        for name in selected:
            raw = (root / "cases" / name).read_bytes()
            if sha256(raw).hexdigest() != inputs[name]:
                raise ValueError(f"Input digest mismatch: {name}")
            rows[name] = sha256(encoded(phases(raw))).hexdigest()
        data = encoded(rows)
        partial = output / f"{index}.tmp"
        with partial.open("wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        partial.replace(output / f"{index}.json")
    else:
        rows = {}
        for shard in range(worker_count):
            data = json.loads((output / f"{shard}.json").read_bytes())
            if set(data) != set(names[shard::worker_count]):
                raise ValueError(f"Unexpected or missing cases in shard {shard}")
            rows.update(data)
        data = encoded(rows)
    print(json.dumps({"case_count": len(rows), "result_sha256": sha256(data).hexdigest(),
                      "work_seconds": round(perf_counter() - start, 6), "python": platform.python_version()}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], *map(int, sys.argv[3:]))
