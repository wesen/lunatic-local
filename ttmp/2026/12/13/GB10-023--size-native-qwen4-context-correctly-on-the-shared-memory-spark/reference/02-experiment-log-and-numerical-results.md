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
