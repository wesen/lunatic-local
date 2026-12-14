---
Title: Experiment log and numerical results
Ticket: GB10-040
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
LastUpdated: 2026-12-14T12:30:52.794005322-05:00
WhatFor: ""
WhenToUse: ""
---

## N01 · 2026-12-14 17:30–17:32 UTC · Identify a same-machine control

The paper comparison in [GB10-022](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/reference/02-experiment-log-and-numerical-results.md) mixes engine, hardware load, CUDA, quantization, context policies and client clocks. Use the [public campaign](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md), its [source commit](https://github.com/Neroued/ninfer/tree/c64a4600f9603ab41c2455845907d754b33c495b) and the [model history](https://huggingface.co/neroued/Qwen4-35B-A3B-NInfer/commits/main) to remove three variables. Hold the Spark, driver and client fixed. Native and packed models remain different. The supported comparison is one single-user text-only Qwen4-35B-A3B service with adaptive DFlash2, a seven-token proposal limit in NInfer, one process at a time on GB10, and the GB10-022 pinned corpus. Avoid a separate load generator and reuse its existing clocks.

From the repository root with the GB10-022 NInfer clone at `../ninfer` run `bash ttmp/2026/12/14/GB10-040--run-the-published-ninfer-qwen4-configuration-on-the-same-dgx-spark/scripts/01-source.sh`. A small public API probe returned six commits with an `id` field. [01-source.txt](../scripts/01-source.txt) contains the seven vendored dependency hashes, source and data identifiers. Two public weights have almost the same size.

| Hugging Face revision | Bytes | SHA-256 | Comparison |
|---|---:|---|---|
| `1aecb886299af09513dd714caf5c608ea836c24c` | 34,205,684,228 | `7bc003cc38e087cd948caba1e297236577c14c076fbd853503aee3589530c072` | Newer MTP update |
| `3250bca609af3575a8f22f775171453effb5d897` | 34,205,682,944 | `e9a56be3a40a0976a3cb1a6fe9d9bffcd8da44afcf72d96daeed51f5e1854d85` | Matches `c64a4600f` and the performance publication's manifest |

The exact public [file metadata](../scripts/sources/ninfer.json) are retained. A manifest match identifies the declared artifact. The publication itself gives a local path and does not prove what was loaded there. No executable model code is fetched.

## N02 · 17:31–17:34 UTC · Compile outside the system installation

Copy this ticket's scripts and the GB10-011 `02-fetch.py` to their matching paths in the existing Spark checkout. Set `d=repo/ttmp/2026/12/14/GB10-040--run-the-published-ninfer-qwen4-configuration-on-the-same-dgx-spark/scripts` from the isolated parent. Run each step in tmux, saving stdout and stderr. No root actions.

```sh
bash "$d/00-probe.sh"
bash "$d/00-packages.sh"
bash "$d/02-prepare.sh"
bash "$d/03-configure.sh"
```

The [first inventory](../scripts/00-probe.txt) found AArch64, NVCC 13.0.88, CMake 3.28.3, Ninja 1.11.1, GCC 13.3, 981,370,445,824 free storage bytes and zero of the eight required development modules in pkg-config. The [package inventory](../scripts/00-packages.txt) found installed JPEG, FFmpeg and curl runtimes. To avoid changing system packages, [02-deps.py](../scripts/02-deps.py) uses the installed Ubuntu package index and verifies the SHA-256 of each public arm64 package before extracting into a ticket-local prefix. Its first probe located the versioned loader target `liburing.so.2`. It then staged eleven packages, including two missing runtime libraries, and linked the installed runtime sonames into the temporary prefix. No package hooks ran. The [log](../scripts/02-prepare.txt) retains versions, URLs, sizes and hashes. The clone was detached at the published source and its vendored hashes matched the local source.

`cmake --list-presets` located `dgx-spark-release`. [Configuration](../scripts/03-configure.txt) detected `sm_121a`, found all dependencies and finished in 2.2 s plus 0.1 s generation. A Ninja dry run counted 1,090 steps to `ninfer-serve`. `getconf _NPROCESSORS_ONLN` returned 20, `free -b` reported 130,660,978,688 physical bytes, and `ldd /usr/bin/ninja` resolved libstdc++ successfully. The build uses half the CPU count so concurrent translation units leave space for shared memory. No full build entered the GPU timing interval. Small metadata transfers, the package inventory, source preparation and CMake compiler identification ran during the GB10-022 corpus and are possible host-load confounds.

## N03 · 17:34–17:36 UTC · Register measurement conditions

In the same directory run `bash "$d/03-fetch.sh"` and `bash "$d/04-build.sh"`. They are queued together after GPU measurements and can overlap one another. The listing probe with GB10-011's fetcher printed exactly one file and 34,205,682,944 bytes. The real transfer is resumable and verifies the stored SHA. The release target is the server alone. The source must be clean at the pinned revision. Geometry and HTTP checks follow in a fresh tmux session with `bash "$d/05-run.sh" smoke initial`. The shell parser succeeded locally. Keep both servers off the loopback port until their respective run.

Use port 18671, model alias `q4`, FP8 KV, FP32 linear state, automatic PLE, 4,096-token prefill chunks, graph capture, GPU timing, optimized Q4 proposal head, adaptive K=7, no vision, no host cache, and no prefix reuse. The [client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/03-run.py) is unchanged. Use the 16,384 logical limit for the structured test and 131,072 for the mixed corpus. The published automatic pool would try to occupy the available memory on a shared Spark. Its stated 79.67 GiB for 5,466,794 token equivalents gives about 1.91 GiB for the full logical limit, rounded up to a 2 GiB device pool for both runs. Inspect capacity stops, cached tokens and placement. Keep the published 1 GiB planning headroom. This difference must accompany the result. The throughput numerator is the sum of completion tokens minus one per measured request. The denominator begins after warmup and ends at final client completion. Server decode time is separate.

The first `git diff --cached --check` flagged twelve trailing spaces in the pkg-config and CMake diagnostics. [03-raw.sha256](../scripts/03-raw.sha256) records the two untouched logs. The checked-in text versions strip end-of-line spaces. No numerical values changed.

## N04. Reserve an independent arithmetic check during the build

At 19:11 UTC `05-run.sh` gained a wait on the single tmux session `gb46-math` before any model access. The run reads Inkling weights during the NInfer CPU build and network transfer. Only the NInfer GPU launch waits. The launcher passed `bash -n` before transfer. The command line and performance configuration of the benchmark remain unchanged.

### Additional sequencing

At 19:17 UTC I appended the four GB10-047 groups to the readiness check in `05-run.sh`. The two native arms may run during the host build. Both vLLM arms wait for the build and download. No timing result in the NInfer experiment includes these checks.

GB10-036’s follow-up repeats use the same serial GPU interval after GB10-047 and before server launch. The readiness list includes `gb36-repeat`.
