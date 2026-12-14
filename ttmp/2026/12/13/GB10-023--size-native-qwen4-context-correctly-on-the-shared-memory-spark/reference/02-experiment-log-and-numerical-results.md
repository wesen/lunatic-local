---
Title: Experiment log and numerical results
Ticket: GB10-023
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
LastUpdated: 2026-12-13T22:58:14.157693371-05:00
WhatFor: ""
WhenToUse: ""
---

# Capacity selection on unified memory

Times UTC on 2026-12-14. The real service failure and recovery are in [the failing first run](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/05-df2.txt) and [the restart](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/05-long2.txt). Both request 32,768. The first reports `max_model_len=2048` and returns two empty replies. The second reports 32,768 and answers both questions. Neither trace includes the exact free-memory counter at the first failure. Retain this distinction from the controlled measurements below.

## A01 · 04:13:24–04:17:06 · Probe the live admission point

Use [00-build.sh](../scripts/00-build.sh) with `qnative before` followed by [01-sample.sh](../scripts/01-sample.sh) with `before plain df2 df2`. [00-observe.py](../scripts/00-observe.py) temporarily adds a CUDA device attribute and logs `cuMemGetInfo`, `MemFree` and `MemAvailable` at load boundaries. The [build](../scripts/00-build.txt) and [samples](../scripts/01-before.txt) establish that `CU_DEVICE_ATTRIBUTE_INTEGRATED` returns 1 on this GB10. At the admission point the raw CUDA free values matched `MemFree` byte for byte.

| Mode | Free bytes | Available bytes | Reported fit | Admitted |
|---|---:|---:|---:|---:|
| Plain | 4,135,100,416 | 64,131,706,880 | 241,088 | 32,768 |
| DFlash2 | 7,165,739,008 | 65,481,936,896 | 525,376 | 32,768 |
| DFlash2 | 7,965,192,192 | 64,896,479,232 | 600,384 | 32,768 |

The native Qwen4 budget on this checkpoint reserves 1,500,000,000 bytes and 64,700,416 fixed bytes per slot with 10,660 bytes/token. For one slot, the existing low-memory branch returns 2,048 when the estimate is at most 1,564,700,416. The other branch rounds down in 64-token steps. A requested 32,768 therefore needs an estimated 1,914,007,296 bytes. These are the runner's estimates and the actual allocator remains authoritative. [NVIDIA's Spark note](https://nvidia.custhelp.com/app/answers/detail/a_id/5728/kw/device%20settings) and [NVIDIA's troubleshooting guide](https://github.com/NVIDIA/xr-ai/blob/main/docs/source/guides/troubleshooting.md) describe the filesystem cache accounting.

## A02 · 04:32:30 · Determine the scope

[02-memory.sh](../scripts/02-memory.sh) reads only numeric memory telemetry and the kernel release. [The host](../scripts/02-memory.txt) reports 7,723,668 KiB free, 62,050,720 KiB available, and unlimited `memory.max` at the three visible levels. The new code reuses one reader for both existing PLE warming policies, preserves raw CUDA telemetry and limits the alternative slot budget to integrated SM 12.1 with an unbounded visible cgroup v2 hierarchy. The budget cannot exceed device total. The two clients are native Qwen4 and Inkling multi-slot. Device memory reported by `vram_used_bytes` remains system-wide on this machine.

## A03 · 04:35:03–04:40:00 · Alternate model reads

Use GB10-002 `01-tree.sh budget` and overlay the source manifest from [04-build.sh](../scripts/04-build.sh) with argument `budget after`. The [build](../scripts/04-build.txt) produced an uninstrumented service and a separate [instrumented probe](../scripts/04-observe.py) with independent raw and effective readings. [03-page-cache.sh](../scripts/03-page-cache.sh) uses ordinary sequential reads of the previously verified MoE and Flint files. Run with `before` in qnative then `after` in budget. Preserve the OS cache and all sidecars. The [original](../scripts/03-before.txt) free counters were 6,480,146,432 and 5,386,735,616. The [patched](../scripts/04-after.txt) free counters were 5,955,186,688 and 11,712,675,840 and the selected budgets were 59,009,806,336 and 62,055,448,576. All four admitted 32,768. This workload did not force the original failure.

## A04 · 04:40:00–04:40:57 · Service

Run GB10-011 `08-serve.sh budget/target/debug q4 df2 32768 1 single features long`. [07-q4.txt](../scripts/07-q4.txt) and its [summary](../scripts/07-summary.txt) from GB10-011 `09-reduce.py 07-q4.txt` show 32,768 admitted, 19 completed replies and the two exact document answers. The first document took 16,056.836 ms and the follow-up 2,214.911 ms. Both reported zero prefix hits. A [two-slot Inkling DFlash2 attempt](../scripts/07-ink.txt) hit the existing single-slot restriction at startup. Test the actual multi-slot allocator with plain decoding.

## A05 · Controlled low counter

[05-limited.sh](../scripts/05-limited.sh) with argument `budget` compiles three temporary variants with an injected free estimate of exactly 1,500,000,000, the existing scratch reserve. [Compilation](../scripts/05-limited.txt) records source hashes. [06-limited.sh](../scripts/06-limited.sh) runs each with native Qwen4, DFlash2, 32,768 context and 512 prefill. This is an input substitution to the estimator. It does not allocate dummy memory, modify cgroups or flush caches.

## A06 · 04:44:20–04:45:11 UTC · Verify all three branches at the same low input

Run A05. [06-controls.txt](../scripts/06-controls.txt) records each actual and substituted reading. All binaries load the same checkpoint and attempt 512-token prefill. The restricted variant makes the visible memory-control check fail in the test binary. No system limit was changed.

| Case | Actual free B | Supplied free B | Selected B | Computed fit | Admitted |
|---|---:|---:|---:|---:|---:|
| Original | 5,698,908,160 | 1,500,000,000 | 1,500,000,000 | 2,048 | 2,048 |
| Integrated | 6,429,257,728 | 1,500,000,000 | 57,428,086,784 | 5,240,448 | 32,768 |
| Restricted | 6,771,384,320 | 1,500,000,000 | 1,500,000,000 | 2,048 | 2,048 |

At small free estimates the legacy fallback selects 2,048. This deliberately constructed condition reproduces the symptom. The actual first failure lacks a pressure trace. These results demonstrate the mechanism without proving the exact free count on that occasion. The computed fit can exceed the configured model limit. The runner caps it by both the request and the architecture.

## A07 · 04:45:11–04:45:49 UTC · Exercise the other consumer with plain Inkling

Run GB10-011 `08-serve.sh budget/target/debug ink plain 8192 2 parallel long`. The service SHA-256 begins `99d13877`. Apply GB10-011 `09-reduce.py 08-inkplain.txt` to [08-inkplain.txt](../scripts/08-inkplain.txt). The [summary](../scripts/08-summary.txt) shows eight completed responses. The 6,935-token prompt returned 485217 in 2,309.088 ms. The 6,956-token follow-up returned 712584 after 6,144 cached positions in 441.633 ms. Both stop naturally. The pair of 128-token completions took 5.680155748 s serially (45.069187 aggregate output tokens/s) and 3.932416768 s in parallel (65.099916 aggregate). Both parallel texts differ from their serial controls. This supports allocation and execution only. GB10-031 M01 records both first unequal character offsets from this input.

## A08 · 16:19 UTC · Cross-check service restarts and the subsequent indexer change

Run `python3 09-verify.py >09-verify.txt` with [the script](../scripts/09-verify.py) in this directory. The [result](../scripts/09-verify.txt) checks A06 and recomputes the old and new fixed estimate. It validates the advertised context, the count of completed replies and both exact long answers in A04, A07, and two additional releases [ordinary](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/03-plain.txt) and [speculative](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/03-df2.txt). The three Qwen4 starts advertise 32,768 and complete 19 replies each. The plain two-slot Inkling start advertises 8,192 and completes eight replies. Regeneration of 08-summary.txt matches byte for byte.

The calculation in A01 is scoped to `db46631`. At `4c71f2f`, for this single-slot shape, the fixed term changes to 85,771,780 bytes because ten raw indexer tails are charged at 4,099 rows instead of the previous estimate of 32. The 248,320-entry presence array and one float are also counted. The revised threshold is 1,935,078,660 bytes for the 32,768-token request. These are capacities estimated from the source. They do not include every transient allocation in the process.
