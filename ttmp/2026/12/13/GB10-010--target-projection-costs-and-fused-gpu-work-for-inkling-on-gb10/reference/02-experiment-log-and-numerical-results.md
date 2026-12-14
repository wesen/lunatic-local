---
Title: Experiment log and numerical results
Ticket: GB10-010
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Chronological test inputs, raw artifacts, controls, numerical results and limits."
LastUpdated: 2026-12-13T21:40:02.143665335-05:00
WhatFor: ""
WhenToUse: ""
---

# Target projection work on the GB10

All times 2026-12-14 UTC. Work from the GB10-002 Spark parent. The controller variants are research artifacts. No branch in the shipping runner was added by this ticket.

## K01 · Price the projections using the existing graph trace

In the ticket scripts directory run `python3 00-budget.py`. Compare the [retained result](../scripts/00-budget.txt) with GB10-007 `01-nodes.json.gz`, which supplies 113 graphs including 5,424 calls to `ink2_ctrl_up_rows8_fp8`. The program reuses the earlier nonoverlapping interval accounting. Each graph has 24 one-module and 24 three-module controller calls.

At 235.77 decimal GB/s, the full projection (463,963,392 bytes) takes a modeled 1.967864 ms for one read. The measured target head occupied 2.0417 ms. Bounding two dense input projections by their tile dimensions gives 793,313,280 bytes in 3.551002 ms (223.405 GB/s) for the 40 local visits and 159,842,304 bytes in 0.690597 ms (231.455 GB/s) for the eight global visits. These are estimates from tile counts that include unused tail lanes and omit scale loads. Do not interpret the rates as measured traffic counters.

The rank-64 controller has 30,081,024 distinct weight and scale bytes across visits and about 150,671,324 nominal requested bytes including token-row reuse. Its observed 1.081896 ms per graph is 2.613585% of total graph span. Complete elimination of that time at fixed progress would give 1.02684×. Choose this test because it offers arithmetic-preserving work consolidation. Better compression of the target requires a separate accuracy study.

## K02 · 02:52:30–02:52:42 and 02:57:02–02:57:10 · Generate, compile and measure grouped tiles

Run `bash repo/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/scripts/02-ctrl.sh slim build` for the [compile probe](../scripts/02-compile.txt) and replace `build` with `run` for the [measured invocation](../scripts/02-ctrl.txt). The script regenerates from `crates/cuda/cu/inkling2_norm_res.cu` each time. Generated source SHA-256 `6c1f6beb747ba3d64cadfb4899a1d16bc7907e5b7c357b02c9293d5541204bd6` is identical across both builds. The binary hashes differ between compilations, so the timed executable is identified separately.

Use the stock controller twice, once with its ordinary grid (mode 0) and once with its existing weight-once grid (mode 1). New modes 2 and 4 compute adjacent groups of 16 output channels in a single 256-thread block. These are divisors of the 144 original tiles. All modes use rank 64, hidden width 2,304, deterministic C++ input seeded with 2409, one or three modules, widths 1 through 8 plus 12 and 16. These cover single-token work and all the graph widths seen in GB10-007. Preserve the original sums of squares at every 16-channel boundary. Compare FP32 mixes and BF16 normalized outputs after sentinel fill. Use four alternating sweeps of 128 launches per CUDA event pair to amortize timer quantization and reverse the order twice. The warm measurement is a screen for full-model work.

From this directory run `python3 03-summary.py`. The [summary](../scripts/03-summary.txt) weights each grid median by its call count in the trace and divides by 113. This uses the measured width histogram, not a uniform mixture.

| Mode | FP32 unequal | BF16 unequal | Values checked in each precision | Weighted warm µs per graph |
|---|---:|---:|---:|---:|
| Existing | 0 | 0 | 589,824 | 938.8913 |
| Existing weight once | 0 | 1 | 589,824 | 876.0176 |
| Two tiles | 0 | 0 | 589,824 | 525.4394 |
| Four tiles | 0 | 0 | 589,824 | 521.0322 |

Taking the best of 0, 2 and 4 per grid gives 517.6734 µs. Its estimated 3.36 µs advantage per 41.4 ms graph over the four-tile version did not justify an additional runtime policy. Choose four for a separate device test. The single BF16 discrepancy in the weight-once mode excludes it from this exactness experiment.

## K03 · 03:04–03:05:07 · Insert the candidate in an isolated binary

From an empty `ctrl` tree based on 3b3fc97 and the GB10-011 overlay at 0a595a0, include the intermediate GB10-012 CLI benchmark source. Recreate it with the GB10-012 `02-initial.py` tool on the final benchmark from that ticket, SHA-256 `5201fbcd893d76a3efd49b9ce2f7af2d8b492480acf0838f553cfb9652b54c29`. The [generator](../scripts/04-apply.py) edits only the isolated CUDA tree. Only the controller launches and device source change the inference path. Run `bash ctrl/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/scripts/04-build.sh ctrl` once. The [compiler log](../scripts/04-build.txt) records pre/post digests and generated binaries. The script adds the four-tile symbol to the same programmatic dependent launch list as the original. The selected grid is [T,36,modules]. The experiment is restricted to the exact dimensions of K02. Set `GB10_ORIGINAL_CTRL=1` before graph creation for the original launch. This switch exists only in the generated tree.

## K04 · 03:05:53–03:08:51 · Observe the complete effect in alternating server processes

Run `bash repo/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/scripts/05-http.sh ctrl ctrl10` with the native Inco drafter and the GB10-004 driver available as siblings. The [parity and process log](../scripts/05-http.txt) contains 5/5 exact direct sequences and source log hashes. Retain the four output files replacing `ctrl10-` by `05-`. From the repository root set `D=ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10` and run the following to recompute [the aggregate](../scripts/06-check.txt).

```bash
python3 ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/21-verify.py old="$PWD/$D/scripts/05-1-old.txt" four="$PWD/$D/scripts/05-2-four.txt" four="$PWD/$D/scripts/05-3-four.txt" old="$PWD/$D/scripts/05-4-old.txt"
```

| Mode | Launch medians | Pooled tokens/s | Code | Prose | Math | Rounds | Guesses | Accepted | Verification ms | ms per round |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Original | 73.8315, 74.8548 | 74.47003 | 74.4700 | 71.8629 | 105.9725 | 846 | 3,687 | 2,016 | 35,101.6 | 41.4913 |
| Four tiles | 74.7226, 74.4301 | 74.60077 | 74.6008 | 72.8220 | 105.6403 | 849 | 3,708 | 2,013 | 34,879.5 | 41.0830 |

All 36 digests match plain. No cached prompts. Median first event was 144.1715 vs 141.8797 ms. The isolated saving of 417.86 µs per graph predicted the direction and approximate size of the measured 408.21 µs reduction per round. Scheduling changed and added three rounds. Pooled throughput increased only 0.176%, within the 1.0233 tokens/s range of the two control process medians. The grouped version did reduce the sum of verification time by 222.1 ms (0.63%). These measurements do not establish a repeatable whole-request gain. Retain the experiment, leave production unchanged. Revisit for a width distribution or architecture with a larger controller share.
