---
Title: Experiment log and numerical results
Ticket: GB10-026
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
LastUpdated: 2026-12-14T00:02:02.6781793-05:00
WhatFor: ""
WhenToUse: ""
---

# Determinism and candidate coverage in the shared CUDA sampler

## R01 · 2026-12-14 05:02:55 UTC · Reconstruct the first different token

The GB10-024 8,192-token replay on the JSONL prompt failed after 5,683 equal IDs. In the pre-penalty `budget` tree at `71ef538`, run [00-dump.sh](../scripts/00-dump.sh) with `budget` from the experiment root. This temporarily inserts [00-dump.rs](../scripts/00-dump.rs) and uses the GB10-024 harness to build [probe-trace](../scripts/00-build.txt). Run [00-run.sh](../scripts/00-run.sh) with the same argument. It stops at output 5,684. [The intentional failure](../scripts/00-dump.txt) gave these records.

| Source | Outputs already emitted at launch | Width | Row in launch | Seed handed to kernel | Selected |
|---|---:|---:|---:|---:|---:|
| Verification | 5673 | 16 | 10 | 12929778519495673272 | 15 |
| Ordinary | 5683 | 1 | 0 | 12929778519495673272 | 24 |

Both used `[0.6, 0.95, 0, 20]` for temperature, top-p, min-p and top-k. In scripts, run `python3 00-compare.py` against the persisted `00-{draft,plain}.bf16` and `00-{draft,plain}.f32`. These are raw little-endian 2,048-element head inputs and 248,320-element logit arrays on the public input. [The reduction and hashes](../scripts/00-compare.txt) establish that 2,036 hidden components and all 248,320 logits differ. Both distributions prefer token 15. The Python estimate for its top-20 probability changes from 0.8254783 to 0.5607100. Both nuclei contain two entries. The same SplitMix draw 0.7772482633590698 yields the observed IDs after renormalization. A sampler change alone cannot repair this mismatch. See [the layer replay](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/reference/02-experiment-log-and-numerical-results.md) for the earlier activation divergence and the fix.

## R02 · 05:06:39–05:11:46 UTC · Establish an independent kernel failure

Compare the production CUDA source from `f0225f3` with the test introduced in `d439739`. [01-test.sh](../scripts/01-test.sh) with argument `penalty` uses `LUNATIC_REQUIRE_GPU=1` and a CUDA integration test. The first 1,024-column fixture gives [observed IDs](../scripts/01-before.txt) `[1,1,1,1]` versus expected `[1023,1023,1,1023]`. The rows put both winners outside warp zero, place almost every logit in the same coarse bin, exercise an exact cutoff tie and retain only one min-p survivor. With seed zero the uniform variate exceeds the mass of the first candidate in each two-way case.

The input to `ink2_cta_argmax` is per-thread best. The shared value array retains per-warp maxima after the reduction. Its first element cannot serve as the global maximum without publishing the winning value again. A second issue arises when more than 256 values survive the histogram cut. Atomic arrival order does not select the largest 256. In `d439739` the global winner is explicitly broadcast. The kth greatest thread maximum is a lower bound on the kth greatest logit, since each such maximum represents a distinct element. Apply min-p and that bound, then refine overfull sets by high-order bytes of monotone float keys and inverse token IDs. Each key is unique, including equal logits. Sort the final at most 256 values with the existing comparison logic. [02-first.txt](../scripts/02-first.txt) passes all four expectations.

## R03 · 05:15:50–05:16:04 UTC · Time real rows and counterexamples

[03-replay.sh](../scripts/03-replay.sh) with `budget` or `penalty` temporarily appends [03-replay.rs](../scripts/03-replay.rs). Place both captured F32 arrays beside it. The event clock covers groups of 32 launches, repeated nine times after warm-up, as in our kernel timing procedure. Times are median microseconds per launch. The raw data retain every sorted group and the set of observed output IDs for 1, 4, 8 and 16 rows. The same row is repeated, so the measurement includes cache reuse. Each row has the full vocabulary width. The shift of 896 relocates the high scores into the final warp's input lanes. The flat control has one logit 1, another at 0.99 and a background of 0.75.

| 16 equivalent rows | [Original µs](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/03-before.txt) | [First correction µs](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/03-after.txt) | [Staged IDs µs](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/04-faster.txt) | Final ID |
|---|---:|---:|---:|---:|
| Ordinary top-20 | 155.974 | 88.093 | 90.009 | 24 |
| Speculative top-20 | 155.708 | 88.086 | 90.018 | 15 |
| Shifted top-20 | 159.611 | 88.088 | 90.050 | 911 |
| Flat background top-2 | 155.706 | 88.078 | 89.920 | 248319 |
| Ordinary top-k disabled | 159.329 | 724.676 | 135.650 | 24 |

The original flat control returned ID 1. The second highest logit belongs to 248319. The capture also shows that fixing the sampler does not make the two different real distributions equal. The large regression with top-k disabled motivated R04. The sampler's existing limit of 256 sorted candidates remains. The disabled setting uses the full filtered mass in the top-p denominator, then draws from at most 256 entries. This is a bounded implementation for wide distributions. The public top-20 setting fits completely.

## R04 · 05:19–05:25:35 UTC · Avoid repeated vocabulary scans

Run `python3 04-count.py` in scripts. [Survivor counts](../scripts/04-count.txt) were 29 and 27 for k=20, rising to 1,492 and 1,069 at k=256. Six groups of 256 indices hold the largest observed set using 6,144 shared bytes. For overflow, rescan the original row. Exact selection is independent of this performance choice. The CUDA change in `c0c10d9` stages indices, then reads candidate logits on demand. Repeat R02 and R03 using the new source. [04-test.txt](../scripts/04-test.txt) used the original four cases. R03's last timing column gives the event results. The top-k-disabled median dropped from 724.676 to 135.650 µs and the specific public setting stayed below the original 155.974 µs.

## R05 · 05:32:08–05:32:13 UTC · Force both overflow paths

Run [05-sanitize.sh](../scripts/05-sanitize.sh) with `penalty` and the test in `c0c10d9`. This increases the width to 2,048 to exceed the 1,536-entry staging space and includes 1,024 ties around signed zero to take the compact branch. NVIDIA Compute Sanitizer `--version` returned 2025.3.1.0 on the Spark. The script resolves the exact executable from Cargo's Running line. [Sanitizer output](../scripts/05-sanitize.txt) records the ordinary test followed by memcheck, racecheck and synccheck. All four executions passed. Zero memory errors, zero reported hazards or warnings and zero synchronization errors for this test.

The shared kernel's corrected behavior is exercised across contexts in GB10-027 QSA04. The subsequent DFlash2 attention comparison in GB10-029 uses the staged version. All CUDA timings in this record are event times for the operation only.

For Git whitespace checking, removed the trailing blank from the interrupted test line at line 9 of `01-before.txt`. Its pre-cleanup SHA-256 was `60c69d9e5b78fa70219a83c3882ebbb3ff656f482e659d1c783584bd57c42d22`.
