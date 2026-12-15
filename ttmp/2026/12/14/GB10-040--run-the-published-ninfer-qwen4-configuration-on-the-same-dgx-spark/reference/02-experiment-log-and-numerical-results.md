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

## N05. Reproduce the compiler errors instead of changing a kernel

The transfer and isolated build began at 19:20:37 UTC. This table uses the Spark's clock and retains the errors from unsuccessful commands. Compressed logs are the original byte streams. The two source integrity checks are `git diff --exit-code --stat` and the equivalent cached check against `c64a4600f9603ab41c2455845907d754b33c495b`.

| Step | Elapsed or time | Observation and next control |
|---|---|---|
| [First build](../scripts/04-initial.txt.gz) | 13.198 s | Compilation of system.cpp could not find `hwloc/autogen/config.h`. The development package provides it under `include/aarch64-linux-gnu`. A minimal C++20 syntax check including `hwloc.h` and requiring the v2 API worked after adding the target include directory. |
| [Installed compiler](../scripts/04-assembler.txt.gz) | 19:22:12, 395.983 s | CUDA 13.0.88 assembled other shapes, then rejected the BF16-pair conversions from E2M1 and E4M3 in `h2048_i512_e256_k8.cu`. The final diagnostic was a PTX assembler abort. |
| [Isolated probe](../scripts/04-cuda.txt) | 19:30 | With `-arch=sm_121a` the extra target was ordinary `sm_121`. The new assembler recognized both instructions but rejected the non-architecture-specific target. |
| [Exact code generation](../scripts/04-ccprobe.txt) | 19:32 | Passing the build's exact `--generate-code=arch=compute_121a,code=[compute_121a,sm_121a]` failed for both instructions on 13.0 and passed both on 13.4. |
| [Fresh 13.4 build](../scripts/04-profiler.txt.gz) | 19:32:34, 590.758 s | Compilation reached `src/runtime/executor/measurement.cpp` and required `cuda_profiler_api.h`. The installed header belongs to `cuda-profiler-api-13-0`. Add the 13.4 counterpart to the scratch toolkit. |
| [Complete dependency probe](../scripts/04-final-probe.txt) | 19:43:11–19:43:21 | Driver stubs, runtime, compiler, profiler and NVTX headers all present. The 13.4 conversion probe including the profiler header passed. |
| [Final link](../scripts/04-release.txt) | 19:43:21–19:44:46, 83.582 s build | CMake reused the completed products. All 54 remaining Ninja steps succeeded. The help command executed and the dynamic library inspection found no missing objects. |
| [Pinned replay](../scripts/04-pinned.txt) | through 19:47:16 | Repeated the conversion probe with the package versions fixed to the successful run. Same outcomes for 13.0 and 13.4. |

The original build remains under `build/dgx-spark-release`. The successful binary is `build/dgx-spark-134/apps/ninfer-serve` with SHA-256 `7041f0acaaab5273b7d50ff9f94e95c7e2415fdc07ec7b40a9a0d486fee03598`. A clean rerun uses `bash "$d/04-cuda.sh"` followed by `bash "$d/04-build.sh"` after N01–N02. The toolkit [extractor](../scripts/04-cuda.sh) verifies every downloaded file against the package index and uses `dpkg-deb -x` under the ticket. Ten packages use 13.4.92-1 and CCCL uses 13.3.4.3.1-1. No package was installed. The [builder](../scripts/04-build.sh) uses the upstream Spark release preset with a new build directory and paths to the temporary toolkit. The system driver stays at 580.178.04. A working help command establishes neither successful GPU execution nor model compatibility.

## N06. Separate the download from GPU measurements

At 19:40 the tmux session for `gb40-fetch` was renamed `gb40-transfer`, retaining `gb40-fetch.log`, `gb40-fetch.rc` and the original resumable part file. At 19:47:44 the part file contained 8,580,403,200 bytes of 34,205,682,944. The rename allowed GB10-047's untimed answer checks to start after GB10-048's corrected replay. The server launcher requires a finished transfer, matching model SHA-256, a successful compiler status and the earlier GPU runs to have exited. The release timings in GB10-036 are serialized with the held-out GB10-049 tests. The synthetic inputs used for quality experiments never count toward NInfer throughput.

## N07. Verify the completed model

The [transfer log](../scripts/03-download.txt) and [exit status](../scripts/03-download.rc) establish completion on 2026-12-14 at 21:24:56.407210 UTC. Revision `3250bca609af3575a8f22f775171453effb5d897` of `neroued/Qwen4-35B-A3B-NInfer` supplied `qwen4_35b_a3b.ninfer`, size 34,205,682,944 bytes. SHA-256 matched `e9a56be3a40a0976a3cb1a6fe9d9bffcd8da44afcf72d96daeed51f5e1854d85`. The download and validation took 7,459.056 seconds. The final free-space check was 909,935,468,544 bytes. Model bytes stay on the Spark. The manifest and the exact loader are in this ticket.

To keep only one measured workload active while the download was completing, the session also contained waiting tmux windows. Each used `while tmux has-session -t =NAME 2>/dev/null; do sleep 1; done` for one of `gb48-cost`, `gb39-test`, `gb52-pdl`, `gb50-api`, `gb51-trial`, `gb52-check` and `gb52-verify`. These had no GPU work of their own. Their only function was to defer the already queued `05-run.sh smoke` until the release checks completed. An exit-zero hash validation measures artifact integrity only.

## N08. Exercise the public runtime via the existing local client

2026-12-14, on the Spark. The extra tmux windows `wait-gb38-stripes` and `wait-gb50-resident` extended the exclusive queue described in N07. The GB10-011 host wrapper ran its last internal process at 22:03:07 UTC. At 22:03:08–22:03:20 UTC `bash "$d/05-run.sh" smoke initial` launched the NInfer build at `c64a4600f`. A second tmux window used [05-after-smoke.sh](../scripts/05-after-smoke.sh) to launch `bash "$d/05-run.sh" saturation sat` after the first exit status became zero. It ran from 22:03:21 to 22:04:09 UTC. The wrapper stores raw server data in the ignored isolated build tree. It copies measured result, timing and speculation records into the returned transcript. No server survives the trial.

The [smoke](../scripts/05-smoke.txt) and [structured](../scripts/05-sat.txt) transcripts contain the command line, launcher and client hashes, model length, request IDs, payload digests, answers, usage and service telemetry. Run `python3 ../../../13/GB10-022--*/scripts/07-reduce.py 05-smoke.txt 05-sat.txt >05-summary.txt` in the ticket scripts directory. The [original reducer](../scripts/05-summary.txt) worked without modification. The warmup answer was 42. Over the two 128-token smoke cases we observed 348 prompt tokens, 256 output tokens, 254 decode intervals and 1.600074437 s (158.742615 intervals/s). The math prompt was deliberately truncated. It is a transport test only.

## N09. Compare the full one-request clock and useful records

Same script directory, `python3 06-paired.py 05-sat.txt ../../GB10-038--*/scripts/03-wave.txt.gz >06-initial.txt`. The [reducer](../scripts/06-paired.py) calls the GB10-022 reducer on each arm in a temporary child directory, verifies the exact request and history hashes and checks strict JSON one line at a time. It accepts different output texts from the two implementations. [Initial results](../scripts/06-initial.txt) compare a single NInfer launch with the two `hc38` arms from GB10-038 W06. Each received the same 150-token prompt, seed `7632647173703958409`, 16,384-token capacity and 8,192-token budget. Both reached the budget with no cached prompt usage. We did not interleave these initial trials.

| Quantity | NInfer | lunatic-local hc38 |
| --- | ---: | ---: |
| Wave intervals/s | 213.546653 | 313.441069, 313.669748 |
| Rounds | 1,217 | 630, 630 |
| Drafted / accepted | 8,514 / 6,974 | 9,339 / 7,569 twice |
| Visible intervals/round | 6.730485 | 13.001587 |
| Reported internal ms/round | 31.421190 | 41.251587, 41.236190 |
| Whole JSON objects | 129 | 130 twice |
| Valid objects per wall second | 3.363145 | 4.974648, 4.978277 |

The local runtime pair averaged 313.555408, or +46.832275% against the independent process. The NInfer server recorded 0.109257 s to first token, 38.239589 s decode, 38.355274 s total, and the external clock recorded 38.356957967 s. The publication reports 32.72 s entire wave, 1,157 full-batch steps and 251.3 in complete steady intervals. The comparable external reference is 8,191/32.72 = 250.336186. Our local execution of that stack was 14.696051% slower. The test used a bounded server memory policy and a shared machine. The comparison does not isolate a compiler or kernel cause. Internal verification counters use different stop accounting. Use 8,191 visible intervals in both numerators.

Each implementation returned an incomplete final line. The prompt calls for 160 objects. All whole objects had the expected fields, ordinal ID, alternating model and tags. The two status counts were 107/22 and 108/22 for ok/warn, inconsistent with an exact 4:1 pattern. Input counts, output counts and nominal decode fields each followed one constant increment within a response. The synthetic acceptance field used nine distinct increments in the NInfer output and two in the lunatic-local output. The numerical values inside the answers are placeholders.

Queue `bash "$d/05-run.sh" corpus baseline` with the original 75-request schedule, then `bash "$d/06-pair.sh" hc38b control`. The latter uses fresh NInfer, local, local and NInfer servers to check order bias. Its local build restores the unmodified width-one kernel. The new full candidate has separate qualification in GB10-053.

## N10 · December 15 00:46:51–00:55:43 UTC · Partial NInfer run

[Interrupted log](../scripts/07-interrupted.txt.gz). The user requested a switch to interactive use. Stopped the client and the server after 11 of 75 complete responses. The first 35,461 intervals took 289.634845266 s, or 122.433 intervals/s. The first long math request was in progress. Exclude the partial run from all full-corpus comparisons. No final release corpus result was collected.
