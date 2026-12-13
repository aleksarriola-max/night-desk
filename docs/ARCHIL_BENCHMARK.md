# Night Desk workload on Archil

The benchmark compares one and four mounted replay workers on 53 pinned earnings cases. Each worker checks the source file SHA-256, runs the same historical replay engine and writes one shard. A subsequent microVM reads every shard and checks that every case appears exactly once. The result hash must agree with an independent local execution.

Three trials per configuration alternate which one runs first. Wall time starts before dispatch and ends after the fresh verification call. It includes worker startup, replay, shard writes and readback. Corpus upload and local reference calculation are outside the timed interval. Trials share one staged corpus and a unique scratch prefix. Cache state is uncontrolled, so these are end-to-end observations rather than cold-cache results.

The first Archil run measured medians of 0.569 s for one worker and 0.506 s for four. The respective ranges were 0.539–0.633 s and 0.504–0.629 s. All six results matched the local reference. These samples establish parity and report observed timing. They are too few to establish a speed advantage. [Raw CI artifact](https://github.com/aleksarriola-max/night-desk/actions/runs/49157691101)

## Reproduce

Run from the repository root with Python and the project dependencies.

```bash
python scripts/measure_archil_replays.py out/benchmark/local.json
python scripts/measure_archil_replays.py out/benchmark/archil.json --disk YOUR_SCRATCH_DISK
python scripts/check_publish_recovery.py > out/benchmark/publication-recovery.json
```

The Archil commands use the configured account and region. The fan-out command writes to a unique prefix on an existing disk. The recovery script uses its own isolated prefix on the configured Night Desk disk and intentionally interrupts the test publisher. Both jobs retain their receipts. Run only on storage you own or administer.

One serial trial uses two default-size calls and one four-worker trial uses five. The three-trial matrix uses 21 calls. Cost should be calculated from the plan and metered usage. Call count excludes corpus staging, the separate recovery experiment, disk storage and any account minimum. [Archil pricing](https://archil.com/pricing)

## Demo walkthrough

1. Open Proof on Archil and step through **Replay a recovery**. Show the pending journal, denied confirmation, recovered publication and no-op retry.
2. Open the timed recovery receipt and point to the full brief hash.
3. Compare the serial and four-worker ranges. Download the raw samples and show that all result hashes match the local reference.
4. Return to the NVIDIA replay and open one source stamp so the viewer can see what the verified workload delivers.

This receipt records a controlled interruption and application-level readback at defined checkpoints. It makes no claims about a platform outage, cross-region durability or checkpoints and branches.
