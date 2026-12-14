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

One serial trial uses two default-size calls and one four-worker trial uses five. The three-trial matrix uses 21 calls. At the published rate of $0.05 per 1,000 default-size calls the matrix estimates $0.00105 in execution charges. This is a list-price estimate, not an invoice. Call count excludes corpus staging, the separate recovery experiment, disk storage and any account minimum. [Archil pricing](https://archil.com/pricing)

## Demo walkthrough

1. Open Proof on Archil and step through **Replay a recovery**. Show the pending journal, denied confirmation, recovered publication and no-op retry.
2. Open the timed recovery receipt and point to the full brief hash.
3. Compare the serial and four-worker ranges. Download the raw samples and show that all result hashes match the local reference.
4. Return to the NVIDIA replay and open one source stamp so the viewer can see what the verified workload delivers.

This receipt records a controlled interruption and application-level readback at defined checkpoints. It makes no claims about a platform outage or cross-region durability.

## Checkpoint experiment

A separate scratch sandbox staged the same 53 inputs. The experiment paused it, forked it twice from its persistent root checkpoint, and ran one and four workers in separate forks. Both matched the independently computed digest. A separate read after both writes confirmed that each fork kept its own selection file and that the source did not contain either write.

| Fork | Start from checkpoint | Replay and verify |
| --- | ---: | ---: |
| One worker | 0.988 s | 0.099 s |
| Four workers | 1.337 s | 0.223 s |

This is one trial per configuration in a persistent sandbox. The startup times include the SDK request and waiting for the child to run. They do not measure the storage API in isolation. Before this run, a harness bug mixed process output into the JSON receipt and the verifier rejected it. The next run redirected worker output and passed. [Initial failed run](https://github.com/aleksarriola-max/night-desk/actions/runs/49158289263) · [Successful run](https://github.com/aleksarriola-max/night-desk/actions/runs/49158450264) · [Sanitized fork receipt](evidence/archil-checkpoint-forks.json) · [Archil sandbox docs](https://docs.archil.com/compute/sandboxes/introduction)

## What a reader sees during an interrupted publish

The fixture writes a prior committed brief and interrupts the next publish after the run ledger was appended and before the publication journal is removed. Both readers use the same committed-archive resolver as the archived brief page. The resolver limits the claims and run ledgers to the byte counts recorded in the pending journal and checks recorded result hashes where available. The fixture uses synthetic filings in a unique prefix on the dedicated experiment disk.

```bash
python scripts/check_brief_reader_visibility.py out/brief-reader-visibility.json --disk <experiment-disk>
```

The proof records both readers before the fault, after deliberate exit and before recovery, during recovery, and after a further retry. The prior brief and the recovered brief are included in the receipt with full hashes, byte counts and committed publication paths. It also records the staged version's hash and verifies that it was never returned by a probe.

Recovery timing starts just before the recovery call is dispatched from the orchestrator. The receipt reports the end of the first successful probe returning the new brief. The mounted probe starts a fresh microVM for each observation. The S3 adapter performs fresh GETs against the Archil API. Both times include probe work and transport, and timings from a single run cannot establish a performance advantage. The interval from fault observation includes an intentional diagnostic hold before recovery. No browser or CDN refresh is measured. [First mounted and S3 reader experiment](https://github.com/aleksarriola-max/night-desk/actions/runs/49163069443)

### Reproduce the Proof walkthrough

Build the review bundle with `python scripts/build_replays.py out/judge-current --local --with-pinned-seals` and open `proof.html#reader-visibility` from a local HTTP server. Open the previous brief under **Interrupt publication**, then open **Retry and recover** and the recovered brief. Use **Inspect each recovery probe** to check the reader and sample behind each observation.

The walkthrough uses the archived visibility receipt, SHA-256 `760d1506cf5461b82109cb7f1b7cf272383f9a9695c7b7cc71c3513b0f0fb7c1`. Its download and pinned GitHub copy contain the same bytes. The first Actions experiment linked above produced a separate receipt. [Pinned walkthrough receipt](https://github.com/aleksarriola-max/night-desk/blob/12946278dffead38fca092eca99f9cbfaa556403/docs/evidence/brief-reader-visibility.json)

### Repeated trial on a temporary disk

A second isolated trial used the same synthetic fixture on a newly provisioned Archil disk. Both readers returned the earlier committed brief during the stop. From recovery dispatch, the first probe with the new brief returned after 0.774 s on a fresh microVM and 0.528 s over Archil S3. These are two observations from one trial. The receipt was written after the runner confirmed removal of its temporary disk. [Repeat execution](https://github.com/aleksarriola-max/night-desk/actions/runs/49218427533) · [Repeat receipt](evidence/brief-reader-visibility-repeat.json)

Use **Compare with the repeat trial** to open the side-by-side timing table at `proof.html#reader-visibility-repeat`. The repeat section links to its Actions run and downloadable receipt. The bundle verifier checks both receipts and rebuilds the timing table from their recorded first reads, so changing a displayed timing fails verification even after rebuilding the file manifest.

To repeat the trial from a configured Archil CLI, run:

```bash
python scripts/check_brief_reader_visibility.py out/reader-recovery.json --temporary-pilot-disk
```

The `verify_reader_recovery` input on the review branch runs the same command through GitHub Actions without deploying Pages.

## Incremental replay with a warm cache

The experiment stages two frozen snapshots of the same earnings cases and seeds the cache from the original snapshot once. The partial snapshot adds a synthetic $0.01 to the closing price in every seventh fixture, for eight revised inputs. These fixture revisions are for replay testing only and are never treated as market observations. Every timed trial starts from the same original cache. Results written by one trial cannot warm the next one.

```bash
python scripts/measure_archil_incremental.py out/incremental.json --disk YOUR_SCRATCH_DISK
```

Compare three trials per configuration, alternating the execution order. Detection hashes every snapshot input and matches the cache by input and replay engine hash. Replay starts up to the configured number of workers and writes only changed output. Verification checks all result bytes on Archil, including the reused results, and commits a complete manifest. Its digest must equal the independent full recomputation of that snapshot. Stage and seed costs are excluded; they are not savings per trial. The phase timings include fresh exec overhead. Worker rows in the receipt separately record their compute and result write time. An unchanged run starts zero replay workers at either concurrency setting. [Initial Archil run](https://github.com/aleksarriola-max/night-desk/actions/runs/49164719552)

## Micron EPS scenarios from one checkpoint

Both forks start from the verified any-beat seal for Micron Q1 FY2027. The shared reference is the company's $38.15 non-GAAP diluted EPS guidance midpoint, rather than an analyst consensus. The fork inputs are hypothetical $39.15 and $37.15. The above-reference cohort has 11 comparable events. The below-reference input falls into the sealed meet-or-miss bucket, which has no qualified cases. The worker reports the existing historical figures or abstains; it does not create a forecast.

```bash
python scripts/check_micron_scenario_forks.py out/micron-scenario-forks.json
```

The experiment checks the disk's original seal against the pinned registry before staging the scratch sandbox. Both forks start from one paused checkpoint and write distinct output bytes. Each output hash stays unchanged after its sibling runs, and the resumed parent has the same seal hash and no scenario output. The downloadable receipt includes the seal ID, checkpoint fingerprint, measured times, and full output hashes. [Archil run](https://github.com/aleksarriola-max/night-desk/actions/runs/49165926002) · [Scenario receipt](evidence/micron-scenario-forks.json)
