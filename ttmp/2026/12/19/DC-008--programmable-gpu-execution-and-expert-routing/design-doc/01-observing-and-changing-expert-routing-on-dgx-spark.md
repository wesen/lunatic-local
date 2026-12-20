---
Title: Observing and changing expert routing on DGX Spark
Ticket: DC-008
Status: active
Topics:
    - architecture
    - intern-guide
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/build.rs
      Note: Kernel compilation and embedding
    - Path: repo://crates/cuda/cu/inkling2_moe_sm120.cu
      Note: Routing and block descriptors
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Fused and split launch sites
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Buffer and event lifetimes
    - Path: repo://ttmp/2026/12/19/DC-003--measure-adaptive-verification-and-expert-costs-on-spark/scripts/00-fit.py
      Note: Historical expert labels and group count
ExternalSources: []
Summary: "Collect expert workload statistics on the GPU and admit explicit experiments that change the routing decision."
LastUpdated: 2026-12-19T20:54:59.312668333-05:00
WhatFor: "A device observer matches reference histograms with no per-layer host wait. A separate opt-in routing experiment preserves selection and dispatch consistency."
WhenToUse: "Uses DC-004, DC-005 and DC-006. Coordinate the identity of changed target semantics with DC-007."
---

# DC-008 / Observing and changing expert routing on DGX Spark

In a mixture-of-experts model, several feed-forward networks are available at each layer. A router scores them and selects a small subset for each input. The selected networks are called experts. If sixteen inputs select the same expert, counting that expert once can substantially understate its workload. Counting sixteen independent launches would also be wrong. The engine processes several assignments together.

This ticket brings programs into the GPU execution path. First, measure the assignments without waiting for the GPU at each layer. Then allow a separately authorized program to change selection and measure how the model changes. Instrumentation should leave the target computation unchanged. A different expert set can change every subsequent hidden state, so an experiment with that authority needs a distinct model identity.

The first backend is the single-device Qwen4 CUDA runner on the GB10 DGX Spark with its existing NVFP4 experts. NVFP4 is the compact weight representation used by these kernels. Restrict the initial device hooks to the supported eight-expert routing operation, including the paths used by prefill, ordinary decoding and DFlash2 verification. This is a design for a bounded device program, with no runtime loading of author-provided GPU binaries.

## Measure a discrepancy with historical data

For each input row the router supplies eight expert IDs with associated weights. An **assignment** is one pair of input row and selected expert. Let the number of assignments to expert e be n(e). There are two useful statistics per layer.

- Distinct experts count every e with a positive n(e) once.
- Eight-row groups sum the ceiling of n(e) divided by eight over experts. This models the grouping used by the corresponding packed expert path.

Consider nine rows that all use experts zero through seven. There are 72 assignments, eight distinct experts and sixteen groups. Each expert requires one full group and another group with one row. With at most eight rows and distinct choices per row, no expert can receive a ninth assignment. Both statistics must then agree.

Run the ticket's offline exercise from the repository root. It reads historical Git objects without switching branches or changing the CUDA build.

```sh
git cat-file -t 46f3d82
python3 ttmp/2026/12/19/DC-008*/scripts/01-route-groups.py
```

The prerequisite is the Tulip `rtx-pro-6000` history containing revision `46f3d82`. In GB10-028 the file `04-routes.txt` supplies each block's width. A compressed binary stream stores one record per layer with a group count and room for 128 IDs. The script uses only the first eight times width IDs. These dimensions come from that recording's 16-row maximum and 40 layers. A live producer should obtain actual dimensions from its model configuration.

| Width | Blocks | Layers where counts differ | Additional groups |
|---:|---:|---:|---:|
| 4 | 244 | 0 | 0 |
| 8 | 106 | 0 | 0 |
| 12 | 1 | 9 | 10 |
| 16 | 215 | 5,071 | 8,838 |

The script recomputed every recorded group count from the selected IDs. Of the 8,600 layer records at width sixteen, 5,071 have more groups than active experts. The extra 8,838 groups sum the differences over all those records. These are counts of work units. Measuring time additionally requires the actual kernel variant, execution shape and device conditions. The single twelve-row block cannot estimate how frequently this happens for that width.

## Read one layer from host to device

Use `0a3d1c4` for implementation references. Start at `Qwen4Cuda::forward_body` in `crates/cuda/src/qwen4_runner.rs`. It runs the model layers and uses `launch_moe_and_shexp` for routed and shared expert work. The shared expert runs independently of the router. A routed assignment counter should exclude it.

The variable `m` counts rows in this invocation. During prefill it can be a prompt chunk, in verification several positions of one speculative history, and in batch mode inputs from multiple slots. Do not label every row a generated token. Even rejected speculative rows used the router.

```text
row activations + learned gate weights
                 |
       +---------+----------+
       |                    |
  m <= 64                 m > 64
  fused prep              gate scores
       |                  select top eight
       |                  build offsets
       |                  quantize inputs
       +---------+----------+
                 |
      IDs, weights, packed mapping
                 |
       observe on the same stream
                 |
      W13 -> activation -> W2 -> combine
```

The branch at 64 comes from the existing launcher. W13 computes the gate and up projections of each expert. The activation combines them. W2 projects the result back to the model dimension. The selected weights affect the combination. A measurement hook that reads IDs should run after they have been written and before the scratch memory is reused by another layer.

### Files and contracts

- `crates/cuda/src/qwen4_runner.rs` chooses `ink2_moe_prep_fused` for the small path. The split path invokes `launch_bf16_linear_f32`, `ink2_route_topk8`, `ink2_moe_build_offsets` and input quantization. Inspect `use_m8` for the actual packed implementation. A width alone cannot identify that path.
- `crates/cuda/cu/inkling2_moe_sm120.cu` contains both selection implementations. Find `softmax_route`, `want_bdesc` and the writes to `out_ids`. Check the single-row specialization and the general case. The same file contains kernels consumed by more than one model. Preserve other launchers when introducing arguments.
- `crates/cuda/src/params.rs` defines `Ink2MoePrepFusedArgs`, `Ink2RouteArgs` and the layouts exchanged with CUDA. Follow each pointer to its allocation before adding a field. Verify corresponding device definitions and alignment.
- `crates/cuda/src/runtime.rs` provides `DeviceBuffer`, `HostMappedBuffer`, `Event::record`, `Event::wait_on`, `Event::synchronize` and `GraphExec`. `crates/cuda/build.rs` compiles and embeds the kernel code. Add trusted device operations to this path.
- The DC-003 file `scripts/00-fit.py` estimates work from repeated input IDs **before** routing. This ticket measures actual selections **after** routing. Actual future selections cannot be handed to the current scheduler as a predictor.

### Why an ID array is insufficient for changing routes

The selection output contains `out_ids[row, rank]` and `out_weights[row, rank]`. Packing groups assignments by expert. The offset table describes where each expert's range starts, and `dst2src` maps a packed destination back to its original assignment. Some fused paths also build descriptors for blocks of rows. They occupy storage beyond the ordinary offsets. Read the allocation size and kernel layout together before planning scratch usage.

Consider the following simplified packing exercise with two experts selected per row. The real runner uses eight. Reading packed entries from left to right gives an example mapping, with order within an expert chosen for illustration.

```text
source assignment      0    1    2    3
row                    A    A    B    B
selected expert        2    0    2    1

expert order           0 |  1 |  2    2
packed to source       1 |  3 |  0    2
offsets                0    1    2       4
```

If assignment 2 is changed from expert 2 to expert 1 after packing, the final group still contains both original assignments for expert 2. Weights and matrix products can now disagree with the reported routes. Apply any change to scores before selection and build all dependent metadata from the resulting choices. A post-selection observer has no write access to these arrays.

## Proposed device program interface

DC-004 provides a checked artifact and typed operations. DC-005 supplies maps and event publication. Extend the compiler with a device target for just the operations available in this context. The first example increments a counter for each selected assignment, indexed by layer and expert.

```ts
// Proposed device observer
on("expert_dispatch", r => {
    for (const e of r.selected) {
        hits[r.layer][e.id].add(1)
    }
})
```

The loop covers one row's selected experts. The lowering binds the layer and row to the current invocation, checks the map dimensions and emits a bounded count operation. No user code computes a GPU address. Suppose one expert receives one hit in block A and one hit in block B. The true sum is two groups. Pooling before rounding would report just one. A separate primitive reduces the counts per expert for one layer and block before accumulating the group statistic. Taking a ceiling after pooling many blocks would combine work that could never have shared a group.

```text
admit_device(program, model, backend) -> DevicePlan
bind(plan, buffers, generation)       -> BoundPlan
record_dispatch(bound, layer, rows, stream)
publish_completed(generation)         -> Summary
```

Choose a small set of precompiled CUDA operations with validated operands and bounded expression evaluation. Lower the hook into those operations at attachment. A host callback at every layer would require making every intermediate selection host-visible. A general GPU source compiler accepting arbitrary kernels would require a much larger admission and resource model. The restricted design supports both expert counters and a score adjustment while keeping native pointers under backend control.

### Data lifetime and graph replay

A CUDA stream orders submitted GPU operations. An event records progress on a stream. A capture records launch arguments for reuse, including pointer values. Allocate counters for a program revision before capturing a graph that references them. The current `run_df2_round` key includes width, context regime, head and whether confidence output is bound. Add the identity of the **device binding** when the recorded operations or their addresses change. Apply the same rule to other captured paths that run the modified forward pass, including the ordinary single-token graph.

```text
compute   route -> count -> experts -> mark ready
                                           |
readout                            wait ready -> copy
                                                  |
host                             wait complete -> emit
```

Record a ready event on the compute stream after the last update. Make the readout stream wait on it, copy the summary into pinned host memory and record a completion event there. The host worker waits for that completion before exposing the summary. The inference thread is free to continue. An event at each layer followed immediately by a CPU wait would serialize the work this design is intended to measure. Maintain bounded banks of counters so a copy never reads storage that a later round is clearing. Derive the number of banks from the submission overlap the backend permits and the memory budget. A bank remains owned until its copy finishes. When none is available, report a missed observational interval without blocking inference. A required routing transform cannot be silently skipped under pressure.

When a program is detached, existing requests can still hold a DC-004 snapshot. Stop creating new references to that binding, wait for final writers and readers, retire its captured graphs and then release buffers. A host reference count alone does not tell us when the last kernel finished. Add a test replacing a probe while the preceding copy is pending.

## An experiment that changes routing

Offer `before_route` as an explicit model-changing capability. A minimal program applies an operator-selected finite bias to the score of one configured expert in a named layer. Give the experiment a target revision. First set the bias to zero to test the integration. Then choose a fixture with a known gap between the eighth and ninth scores and use a bias strictly larger than the gap to force a swap. Keep the scores separated enough to identify the change in the executing numeric format. Measure the actual selected set.

```text
for each row in the layer:
    compute the usual gate scores
    apply the admitted score adjustment
    choose eight distinct experts using native ordering
    compute weights under the native routing convention
    build packing and descriptors from these assignments
    count the assignments and execute expert projections
```

Both the fused and split paths must implement this order. If a particular fused specialization cannot yet apply the adjustment, choose the qualified split implementation before starting the request and report its performance separately. A changed router changes hidden activations. Partition or invalidate reusable prompt checkpoints by routing revision, keep the same revision from prefill through decode and tag the traces. Reusing a prompt computed under the previous router would invalidate the experiment.

## Build and review sequence

1. **Recover labels.** Run the historical script. Test a single row, shared experts across eight rows and a ninth assignment to the same expert. Distinguish the grouped-work estimate from measured hardware time.
2. **Ship read-only instrumentation.** Add the planned operations and collect per-layer totals on the submission stream. Check that histogram counts sum to eight times the row count. Compare materialized IDs in a controlled diagnostic run with the reduced counts, including the single-row descriptor specialization.
3. **Qualify lifetime.** Exercise direct dispatch and graph replay with probes off, on, replaced and detached. Verify identical model outputs within each unchanged execution configuration. Force readout backpressure and account for every lost interval.
4. **Enable the named routing experiment.** Verify zero adjustment, forced swap, valid IDs, nonrepeated selections per row, weight association, packing endpoints and coverage of every source assignment exactly once. Compare a fresh prefill against checkpoint reuse after a revision change.
5. **Measure on the Spark.** Use the DC-003 prompt order and warmup procedure. Compare no observer, counting only, counting with streaming and changed routing. Collect timed events around GPU work, callback latency and end-to-end throughput. Test rows on either side of the launcher's 64-row boundary. Report output changes for the altered target separately from instrumentation overhead.

A successful delivery lets an operator answer which layers repeatedly exceed eight assignments per expert, attach the measurement without restarting the server and test a declared routing change against it. The historical fixture supplies an objective check before a new GPU experiment is attempted.

## Later

- Multi-device expert migration requires cross-device ownership and communication accounting.
- Arbitrary GPU programs would need an independent execution and resource-control design.
