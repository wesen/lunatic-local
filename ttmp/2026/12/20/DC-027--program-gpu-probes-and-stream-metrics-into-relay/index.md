---
Title: Program GPU probes and stream metrics into Relay
Ticket: DC-027
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/inference-programs/src/catalog.rs
      Note: Probe admission and descriptor publication
    - Path: repo://crates/inference-programs/src/probe.rs
      Note: Request-local reservation, event loss and finalization
    - Path: repo://crates/serve/src/http/inference.rs
      Note: Text, tool and completion event drains
    - Path: repo://tools/decoding-compiler/programs/margins.inference
      Note: Editable score-margin probe and programmed mode
    - Path: repo://tools/decoding-compiler/workbench/src/probes.ts
      Note: Scoped measurements and rendering
    - Path: repo://ttmp/2026/12/20/DC-027--program-gpu-probes-and-stream-metrics-into-relay/scripts/09-compare.py
      Note: Matched timing and consistency checks
ExternalSources: []
Summary: Capture bounded GPU observations and report distributions, dropped samples and per-call provenance in Relay.
LastUpdated: 2026-12-20T19:43:30.532000529-05:00
WhatFor: DC-026 provides device reductions. DC-025 defines the workload and clock controls.
WhenToUse: Use to add read-only probes, client instrumentation or exports.
---

# Program GPU probes and stream metrics into Relay

Capture bounded GPU observations and report distributions, dropped samples and per-call provenance in Relay. DC-026 provides device reductions. DC-025 defines the workload and clock controls.

## Start here

[Tracing GPU score distributions from CUDA to Relay](design-doc/01-tracing-gpu-score-distributions-from-cuda-to-relay.md) is the intern guide. The public program is `tools/decoding-compiler/programs/margins.inference`. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Implementation and qualification

The live worker counts projected rows before target edits and samples. A three-bin histogram includes all evaluated rows. A separate channel emits selected details. Each invocation starts with a pinned descriptor and retains it with the final result. The implementation spans DC-026's checked row plan and CUDA kernels, DC-027's catalog and transport (`abb767f`) and the Relay reducer and panels (`19d5f3b`).

### Host and browser

The original [aggregation experiment](scripts/01-relay-merge.mjs) retains the generic latest-result lookup of 57 and now also asserts the pooled count of 106. Its [reference output](scripts/02-results.txt) is unchanged. The [browser test](scripts/08-relay.py) creates two synthetic calls, opens both HTML downloads offline and verifies the detached chart. [The screenshot](various/02-probe-aggregation.png) shows 106 rows, one omitted device detail and two received details.

Run from the repository root with the local workbench dependencies, Python Playwright and Google Chrome installed. The command-isolation test requires permission to create a bubblewrap network namespace.

```sh
s=$(echo ttmp/2026/12/20/DC-027*/scripts)
node "$s/01-relay-merge.mjs" | diff "$s/02-results.txt" -
cargo +1.90.0 test --locked --offline -p inference-programs --lib
cargo +1.90.0 test --locked --offline -p serve --lib http::inference::tests
(cd tools/decoding-compiler && python3 -B -m unittest test_infer && node --test inference.test.mjs)
(cd tools/decoding-compiler/workbench && pnpm run build && pnpm test)
python3 -B "$s/08-relay.py"
```

### Device and streaming qualification

The [additional programs](scripts/03-live.inference) extend the public demo with unchanged-temperature and native controls, tracing, a totals-only observation and a zero multiplier for forcing ties. The [private server driver](scripts/05-live.py) uses the [compiled deployment](scripts/04-live.json). Regenerate the deployment and compare its bytes with the saved file.

```sh
s=$(echo ttmp/2026/12/20/DC-027*/scripts)
cat tools/decoding-compiler/programs/margins.inference "$s/03-live.inference" |
  node tools/decoding-compiler/inference.mjs /dev/stdin | cmp "$s/04-live.json" -
(sed 's/if d < 0.25/if d < 1e39/' tools/decoding-compiler/programs/margins.inference && cat "$s/03-live.inference") |
  node tools/decoding-compiler/inference.mjs /dev/stdin | cmp "$s/12-all.json" -
```

The device driver expects the Spark checkout, executable `target/release/lunatic-local`, model directories `../q4` and `../draft` and free loopback port 18827. The driver binds one slot, a 4,096-token context and a 512-token prefill chunk. It creates temporary operator access, starts its own loopback process, and terminates only that process. Run the following sequentially inside tmux on a prepared host using fresh output paths.

```sh
s=$(echo ttmp/2026/12/20/DC-027*/scripts)
python3 -B "$s/05-live.py" graph > /tmp/dc027-graph.jsonl
python3 -B "$s/05-live.py" direct > /tmp/dc027-direct.jsonl
python3 -B "$s/05-live.py" graph --all-details > /tmp/dc027-all-graph.jsonl
python3 -B "$s/05-live.py" direct --all-details > /tmp/dc027-all-direct.jsonl
```

## Interpreting the measurements

The [graph](scripts/06-graph.jsonl) and [direct](scripts/07-direct.jsonl) records each include 40 completed calls, one interrupted stream and one unsupported greedy invocation. The first 32-token request evaluated 33 rows. The row counter includes eight width-four verifications and the initial single-row projection. The original predicate selected no natural margins. The [second deployment](scripts/12-all.json) raises the threshold to 1e39, exceeding the maximum difference of two finite FP32 scores, while preserving the unmodified margins. It measures delivery of all detail events under the same timing protocol.

Recompute the comparison of IDs, positions, matches, callbacks, usage, termination, details and bins with the following commands. The replay groups saved observations within a single worker run. It never merges ordinal revisions from separately launched processes.

```sh
s=$(echo ttmp/2026/12/20/DC-027*/scripts)
python3 -B "$s/09-compare.py"
node "$s/11-replay.mjs"
```

The [all-details graph](scripts/13-all-graph.jsonl) and [direct](scripts/14-all-direct.jsonl) records add 14 completed calls each. The [comparison](scripts/10-comparison.txt) found zero differences across the combined 54 completed request pairs. The [Relay replay](scripts/15-replayed.txt) recovered all 231 reported margins across seven observed calls on each all-details worker.

| Observation | Graph control → observed HTTP tokens/s | Direct control → observed HTTP tokens/s |
|---|---:|---:|
| Totals only | 162.21 → 158.84 | 160.28 → 158.04 |
| Filter below 0.25, no matches | 163.73 → 160.45 | 160.57 → 155.83 |
| Every margin | 161.55 → 158.11 | 158.99 → 155.91 |

Each row uses six warm pairs on a single repeated 32-output counting request. These are pooled rates under the stated control. A comparison across prompts requires a separate panel.

## Related tickets

- [DC-025 — Reproduce inference baselines and profile Qwen4 on Spark](../DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/index.md)
- [DC-026 — Compile parallel operations and device state with CTK](../DC-026--compile-parallel-operations-and-device-state-with-ctk/index.md)
- [DC-028 — Compile sampling routing and activation policies to CUDA](../DC-028--compile-sampling-routing-and-activation-policies-to-cuda/index.md)
- [DC-029 — Evaluate GPU resident speculative decoding across rounds](../DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/index.md)
