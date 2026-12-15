---
Title: Experiment log and numerical results
Ticket: GB10-059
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
LastUpdated: 2026-12-14T18:54:54.037889279-05:00
WhatFor: ""
WhenToUse: ""
---

## P01 · December 14, 23:50–23:55 UTC · Observe a stopped test

The first complete trace starts in [GB10-054 A07](../../GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/reference/02-experiment-log-and-numerical-results.md). `pp_qwen4_parity::qwen38_flash_next_pp_tp_end_to_end_parity` stalled after the correct logits at PP=4, TP=1 on a single physical GB10. It had logged two completed evaluation comparisons for PP=2, TP=1. The harness uses the first observed CUDA device repeatedly when it cannot find as many GPUs as ranks. This tests communication on one CUDA device. No conclusion about a physical multi-GPU installation follows from it.

The test creates a two-shard GGUF fixture with 16 embedding heads. The context is 512 tokens. Prefill divides a 96-token prompt into two 48-token chunks. The 152-token second turn exercises prefix reuse. A DMA threshold of 16,384 elements is forced in the test. The reference uses one stage and one rank. Subsequent configurations are two stages with a sharded GPU table, two with CPU file reads, four with a sharded GPU table and two with two ranks per stage. Each checks logits, plain greedy generation, external multi-token prediction, a second turn and two seeded sampled calls. Only the optional physical six-device configuration lies outside the test on the Spark.

From the checkout root run `python3 $D/scripts/00-compare.py >$D/scripts/00-compare.txt`. [Source comparison](../scripts/00-compare.txt) pins `9ce565e` and `43ed07d`. The stream and buffer implementations, asynchronous PLE launcher, sampled prefill, pipeline workers, TP support and communication kernels in the selected regions match. So does the integration test after removing the added zero presence penalty for text comparison. The upstream target lacks that initializer. The device dispatcher also differs. This comparison explains provenance and does not claim that an unmodified upstream binary ran on SM121a.

## P02 · December 15 00:09:24–00:11:15 UTC · Mark the phase boundaries

[00-run.sh](../scripts/00-run.sh) takes `fix54` as its only argument from the Spark parent. Use the restored archive with `.probe-root` containing `43ed07de0896ae25f42db94ab35f48ac8664dfef`. [00-trace.py](../scripts/00-trace.py) inserts phase names and identifies stage, rank, message and completion at the worker loop. It preserves the assertions. Both launchers restore files before exiting. The installed debugger first ran `/usr/bin/true`. A separate one-second interrupt of a three-second sleep emitted three frames. These were debugger checks only.

[Raw phase log](../scripts/00-phase.txt.gz) shows both bounded runs. The 45-second diagnostic deadline was five times the approximately nine seconds previously needed for the first two configurations. It distinguishes extended lack of progress and has no role in the model contract.

| NO_GRAPH | Started UTC | Stopped UTC | Last observed progress | Child exit |
| ---: | --- | --- | --- | ---: |
| 0 | 00:09:45 | 00:10:30 | Four-stage completion, shutdown commands, then opening PP2 × TP2 | 124 |
| 1 | 00:10:30 | 00:11:15 | PP4 plain generation after reset. Workers 0, 1, 2 began Prefill | 124 |

The first run reached the next configuration. Its final marker cannot identify the blocked CUDA call. The second run reproduces the four-stage symptom without graph capture. Phase logging alone perturbs host timing. Keep the untouched binary as another control.

## P03 · December 15 00:11:16–00:12:05 UTC · Inspect the uninstrumented worker stacks

Run [01-stack.sh](../scripts/01-stack.sh) on the restored `fix54` archive. GDB ran the test as its child with argument printing disabled. A 45-second SIGINT after launch stopped only that process. The [complete backtrace](../scripts/01-stack.txt) identifies the binary by `f27f365dc6e5bc3a051155eca7745414f7bafba2540e05930cf22953a30f61d0`. The outer controller finished normally after recording child exit 124. A controller exit of zero does not imply that the test passed.

- Worker threads 218, 219 and 220 are in `Qwen4Cuda::prefill_sampled_with_mtp → Stream::synchronize → cuStreamSynchronize`.
- The lead generation thread is in `prefill_sampled_with_mtp → launch_async_ple_prefill → DeviceBuffer::write → cuStreamSynchronize`.
- `runtime.rs` issues `cuMemcpyHtoD_v2` and then `cuStreamSynchronize(NULL)` inside `write`. `qwen4.rs` launches the local gathers and scatters only **after** this function returns. The owner waits in `pp_ple_pull_bf16` until all ranks have published the sequence. The main streams also wait for upstream activations. Withholding a scatter can prevent all of these streams from finishing.

The blocked host location is directly observed. The CUDA driver's internal scheduling reason is not. NVIDIA documents the [blocking behavior of memory transfers](https://docs.nvidia.com/cuda/cuda-driver-api/api-sync-behavior.html) and [the exception for nonblocking streams](https://docs.nvidia.com/cuda/cuda-driver-api/stream-sync-behavior.html). `Stream::new` in this repository requests `CU_STREAM_NON_BLOCKING`. It would be inaccurate to explain this run by saying every legacy-stream call must serialize all CUDA streams.

## P04 · December 15 00:13–00:16 UTC · Pre-register two interventions

Run `bash fix54/$D/scripts/02-run.sh fix54 async` and then the same command with `scratch`. [02-async.py](../scripts/02-async.py) uses the same per-prompt allocations as upstream and enqueues the copy on `ple_stream`. The returned pair keeps host and device storage live through normal completion. The [second candidate](../scripts/03-scratch.patch.gz) reuses the existing host and device row buffers for alternate bulk staging on non-owner ranks and the ordinary per-chunk path. The 16-head test takes 8 local heads at PP=2 and 4 at PP=4. The maximum host or device row array at 512 tokens is 16,384 or 8,192 bytes respectively before accounting for the existing per-chunk requirement. Other ranks keep the old capacity. Each caller waits for the embedding stream before returning. Profiled prefill also skips a second scatter when the bulk upload has already been launched.

Both probe sources passed Rustfmt parsing. The temporary transfer-only source hashed to `6ae0b632d89153204c8c5027e5f8a17cf18ebf6c78743189257a5d72e006d13f` and the initial scratch source to `66eb82f20a2b545fe530c3329ec2c9a913e434938e5a2893dd7d6268132bce6b`. The pre-change file starts with SHA-256 `5e015407`. The budget doubles to 90 seconds for each isolated call because the first marked run reached the last topology near the earlier cap. The combined target receives a second such interval to allow its three additional enabled tests to finish. Every child exit and the final test count must be inspected.

## P05 · December 15 00:22:44–00:31:52 UTC · Reject the transfer and allocation hypotheses as sufficient fixes

| Candidate | Graph mode | UTC start | UTC stop | Exit |
| --- | --- | --- | --- | ---: |
| Local allocation, async copy with lifetime guard | Enabled | 00:22:47 | 00:24:18 | 124 |
| Same | Disabled | 00:24:18 | 00:25:48 | 124 |
| Preallocated pinned and device staging, async copy | Enabled | 00:25:51 | 00:27:21 | 124 |
| Same | Disabled | 00:27:21 | 00:28:52 | 124 |
| Same, full target | Default | 00:28:52 | About 00:31:52 | 124 |

[First transcript](../scripts/02-async.txt), [scratch transcript](../scripts/03-scratch.txt), [scratch exit](../scripts/03-scratch.rc). Both transfers compiled cleanly. The complete target ran one exact-shape test, ignored the profile and then stopped making progress in the four-stage run. The observed host wait in P03 was a symptom. Removing that operation and even both per-request allocations failed to resolve it. Verified the SHA-256 of the experimental file and compared its diff byte-for-byte to the saved patch, then applied only the inverse experimental diff in the working tree. The file SHA-256 is again `5e0154079dd4e7c7a3417e1c75f8fb1610f239fad359a570f44c6bb004f2998a`. Neither candidate is part of the production branch.

## P06 · Preregister queue and progress tests

The [NVIDIA programming guide for CUDA 13.4](https://docs.nvidia.com/cuda/archive/13.4.3/cuda-programming-guide/05-appendices/environment-variables.html) describes a possible serialization when independent streams share a work queue. The documented non-MPS default is eight connections. The upper bound is 32. Each simulated rank creates a main, auxiliary and embedding stream on the same primary context. Four ranks create twelve streams. The owner's embedding stream may be idle. The queue count on a particular run cannot be inferred from the documentation alone.

1. [03-stack.sh](../scripts/03-stack.sh) inspects the two altered programs with the same debugger as P03. Use the last several frames in application code to locate host-side synchronization.
2. [04-queues.sh](../scripts/04-queues.sh) runs the original uninstrumented integration code, explicitly setting both compute and copy connection limits before the process starts. Test 32, 12 and 8 to compare the documented upper limit, the number of created rank streams and the documented default. Keep the original 90-second diagnostic deadline.
3. [05-watch.py](../scripts/05-watch.py) retains shared ownership of only the fixture's coherent host flag arrays and records samples every 50 ms. It reads no activation data. This cadence supplies twenty progress checks in one second, much shorter than the repeated 90-second stalls. The first source transformation mistook the suffix of `_dma_ready` for a second field named `_ready`. Anchoring the declaration to its indentation fixed the count check. Rustfmt then parsed the resulting source. The flag values are independent observations, not a simultaneous device snapshot. Only persistent patterns can be interpreted.
4. [05-record.sh](../scripts/05-record.sh) runs regular eight-connection processing, no auxiliary overlap at eight, full connections, then the kernel copy control at eight. In the last private build the DMA threshold becomes 491,521 elements, one above the largest activation in the test, 48 × 2,560 × 4. The mapped fallback is sized by the same threshold. The end-to-end assertions remain intact. A sixty-second interrupt here allows time for the previously observed four-stage transition while keeping the diagnostic bounded. The normal uncovered test remains the primary acceptance check.

From the original Spark parent, use `fix54` as the first argument to each script. For `03-stack.sh` use `async` and `scratch` in separate launches. Do not run tests concurrently.

## P07 · December 15 00:36–00:46 UTC · Bounded diagnostics

[Async stack](../scripts/03-asyncbt.txt), [preallocated stack](../scripts/03-scratchbt.txt), [queue sweep](../scripts/04-queues.txt), [phase and flag traces](../scripts/05-flags.txt). Both debugger runs timed out. In the first a worker was freeing a device buffer. Removing that allocation still left workers waiting in prefill. All three uninstrumented limits (32, 12, 8) timed out. In all four instrumented runs the four-stage section completed, then the last printed stage was opening PP=2 TP=2 before the 60-second timeout. Even forcing mapped transfers did not complete the test. Instrumentation changes scheduling. These observations do not isolate the cause. Leave this issue open and outside the one-GPU chat deployment.
