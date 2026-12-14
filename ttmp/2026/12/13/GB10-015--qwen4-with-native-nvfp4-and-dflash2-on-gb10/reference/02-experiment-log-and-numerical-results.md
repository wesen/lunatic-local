---
Title: Experiment log and numerical results
Ticket: GB10-015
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
LastUpdated: 2026-12-13T22:09:29.970974945-05:00
WhatFor: ""
WhenToUse: ""
---

# Native Qwen4 on the Spark

Times are 14 December 2026 UTC. Run the scripts from the isolated GB10-002 Spark parent. The pinned target `RadixArk/Qwen4-35B-A3B-NVFP4` and `RadixArk/Qwen4-35B-A3B-Dflash2` are the `weights/q4` and `weights/draft` directories listed in GB10-011 M01. They occupy 46,909,818,878 and 790,328,424 bytes including metadata and tokenizer. The native loader uses safetensors. The CUDA benchmark is `perf_qwen4_cuda`. The similarly named `perf_qwen4` reads GGUF.

## Q01 · 03:18:51–03:19:53 · Establish the unmodified device behavior

Run `bash repo/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/00-native.sh slim`. The [original probe](../scripts/00-native.txt) records both binary digests, the config hashes and checkpoint index, and the first load on GB10. The GGUF `info` tool reported `No such device (os error 19)` on the native directory. This established the need for a direct native load before any server process. Use one GPU, one slot, 32,768 context and 2,048 chunk as specified by the existing runner. The first load took 46.96 s. The VRAM value of 117.05 GiB is device-wide occupancy during the initial file loads. It is unsuitable as an incremental memory estimate for this model.

With FP8 dense conversion, FP8 KV and the native DFlash2, greedy arithmetic and code matched plain inference on all emitted IDs. The 64-token prose answers first diverged after the statement about Rayleigh scattering. One continued with “When” and the other with “As”. The harness exited 1 with `DFlash2 greedy parity mismatch`. Its subsequent timed loops did not run. Treat every rate printed in the parity section as diagnostic because those include graph setup, the very short arithmetic case and a different first-token convention.

## Q02 · 03:32:39–03:34:32 · Isolate conversion and cache settings

Run `bash repo/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/01-controls.sh slim`. The [results](../scripts/01-controls.txt) retain the child status of every invocation even though the wrapper runs through the matrix. Fresh runner pairs load the same settings with and without a draft. The NVFP4 expert tensors remain in their checkpoint format. `--bf16` invokes `CudaOpts::disable_fp8_weights`. It changes multiple flags, including dense and output projection precision. These rows cannot identify which particular projection is responsible.

| UTC end | Dense conversion | KV | Math | Code | Prose | Exact | Child exit |
|---|---|---|---|---|---|---:|---:|
| 03:33:23 | FP8 | BF16 | Yes | No | No | 1/3 | 1 |
| 03:33:47 | BF16 | FP8 | Yes | Yes | Yes | 3/3 | 0 |
| 03:34:11 | BF16 | BF16 | Yes | Yes | Yes | 3/3 | 0 |
| 03:34:32 | FP8 | FP8 | Yes | Yes | No | 2/3 | 1 |

The repeated default control failed on the same question. The successful BF16-weights, FP8-KV setting printed 29.8 and 30.2 tokens/s for the plain code and prose checks, compared with 59.9 and 59.0 for the default. Preferring BF16 globally on this basis would be premature. Compare projection algorithms individually and include the three longer throughput questions in GB10-020.

## Q03 · 04:12:53–04:15:10 UTC · Recheck greedy parity and direct rates

After the one-row reduction change, run [00-native.sh](../scripts/00-native.sh) with `inknext` from the parent of the Spark trees. This uses the [GB10-020 V04 release](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/04-release.txt). [02-native.txt](../scripts/02-native.txt) records the CLI SHA-256 `8c50fc93aa6062f92f2e8d6105e9bbb9623357031dd3c9374a67f4d79a26a0ee`, target 46,909,818,878 directory bytes, draft 790,328,424 directory bytes and the checkpoint configuration digests. All three original greedy cases matched with FP8 dense weights and FP8 KV. The earlier prose failure is preserved in Q01–02. The direct harness uses `--ctx 32768 --chunk 2048` and stops on EOS or an extra stop ID. Its timed runs warm on 24 tokens and generate 128 outputs per prompt. Decode rate uses output count minus one over the worker's decode timer. Times in the parity subsection use a different convention.

| Mode and order | Code | Structured | Prose | Units |
|---|---:|---:|---:|---|
| Ordinary 1 | 47.2 | 49.2 | 44.6 | tokens/s |
| DFlash2 1 | 90.1 | 171.3 | 45.7 | tokens/s |
| DFlash2 2 | 125.3 | 193.5 | 67.2 | tokens/s |
| Ordinary 2 | 59.4 | 59.3 | 59.4 | tokens/s |
| Accepted / proposed in either DFlash2 run | 100 / 210 | 108 / 176 | 52 / 233 | IDs |
| Mean produced each verification | 3.94 | 6.40 | 1.69 | IDs/round |

Fresh plain processes reported 1,326.9 tokens/s at pp512 and 3,618.4 at pp4096. The initial load took 45.47 seconds. Subsequent loads were about 6–9 seconds. The large combined differences between the first and second timings are preserved. No steady-state ratio is inferred solely from these four launches.

## Q04 · 05:35:44–05:37:39 UTC · Compare identical streaming API histories on a later release

Use the [GB10-027 release at d439739](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/04-release.txt). Its service SHA-256 is `e29e9984c77533e2f5868d7a6780a8af76a47e6b4af1235b90c022a959d57a1f`. Run GB10-011 `08-serve.sh sampled/target/release q4 plain 32768 1 single features long`, then substitute `df2`. This release includes sampled verification, the generated-token penalty and the attention-boundary repair. Capture [ordinary](../scripts/03-plain.txt) and [speculative](../scripts/03-df2.txt) and reduce with GB10-011 `09-reduce.py 03-plain.txt 03-df2.txt >03-summary.txt`. The [summary](../scripts/03-summary.txt) matched all 19 response digests, finish reasons, message histories and input and output token counts. Three questions each occurred in three rotation positions, reached 128 outputs with no reported cache hits and gave stable hashes. Both servers passed the arithmetic, JSON, repeated seed, stop and two retrieval checks.

| Mode | Code tokens/s | Structured | Prose | Median of nine | Whole output/s | First event ms |
|---|---:|---:|---:|---:|---:|---:|
| Ordinary | 58.413430 | 58.554004 | 58.622173 | 58.554004 | 57.424654 | 61.562416 |
| DFlash2 | 132.206677 | 202.408182 | 69.218451 | 132.206677 | 125.149514 | 61.138798 |

The long 6,816-token question returned `485217` in 16,084.303 and 2,233.252 ms. The 6,846-token follow-up returned `712584` in 2,157.932 and 2,128.532 ms. All four reported zero cache hits. The first plain launch began with a 96 percent GPU utilization reading while the next showed zero. This is a single prelaunch sample. The 16-second request also occurred on a speculative service in [GB10-023 A04](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/scripts/07-summary.txt). The two graphs have no controlled latency ratio on this long first request.

## Q05 · 16:26–16:28 UTC · Prepare process-level I/O controls

A minimal Python probe read the numerical process counters for its own test process on the Spark. It reported 1,394 minor faults, zero major faults and zero storage read bytes. The same code locally observed 3,995 minor faults, zero major and 344,064 bytes. The counters themselves are process-specific. `bash -n` checked both scripts. The common service wrapper gained an optional `--with-server-pid` after the custom client filename to pass the owned server PID as an argument.

From the Spark experiment parent, run `bash sampled/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/04-service.sh sampled` after staging [04-service.sh](../scripts/04-service.sh), [04-memory.py](../scripts/04-memory.py) and the GB10-011 client and wrapper in their corresponding directories under `sampled`. The wrapper uses the service binary from Q04. The public background still reads the pinned README in `repo`. This job waits in tmux as `gb15-io` behind the active corpus and the slot-state tests.

Run ordinary, DFlash2, DFlash2, ordinary. For each fresh service, perform the original short controls, then repeat the identical first and follow-up prompts twice within that process. Log the differences of its numerical fault and read counters across each call. Minor faults can occur when mapping resident pages. Storage read bytes and major faults provide a separate indication of filesystem involvement. Kernel caches, graph capture and I/O can change simultaneously. This procedure deliberately does not drop the host filesystem cache.

## Q06 · 2026-12-14 17:38 UTC · Verify the I/O comparison against the original requests

Run `python3 05-service.py` in this ticket's scripts directory for a [dry comparison](../scripts/05-probe.txt). It reused GB10-011 `09-reduce.py` and matched all 19 ordinary and DFlash2 requests in Q04 on serialized request SHA-256, response digest, token accounting and finish reason. To add new observations use `python3 05-service.py 04-io.txt`. The [script](../scripts/05-service.py) requires each of four trial headers in the recorded order. Each trial includes the original 19 requests and two in-process repeats. Require exact matches with the original first and follow-up answers for both repeats. Print first event, overall response time, minor faults, major faults and read bytes. Counters cover one process for the interval around a request. They cannot attribute an individual fault to a specific mapping.

## Q07 · 17:57:30–18:01:14 UTC · Compare faults, transferred bytes and response times

The four fresh servers finished at 18:00:00 UTC with exit status 0. [Full trace](../scripts/04-io.txt) SHA-256 `391a935f50f475f3196d0060ac830ee678acb5d331a42d62278439c53e4ccb7c`. The first reduction correctly rejected five long-suite records against the original three-record contract. Keep the [partial output](../scripts/05-initial.txt) and [exception](../scripts/05-initial.err). The existing GB10-011 reader now accepts `long_count` with its original default three. Only this trial requests five. The old 03-summary and 05-probe reproduced exactly via `diff -q`. Recompute the [four-run summary](../scripts/05-summary.txt) in this ticket's scripts directory with `python3 05-service.py 04-io.txt >05-summary.txt`. It checks all 21 records in each run against the corresponding 19 requests in Q04, mapping the second long pair to the original first pair. All 84 passed, including request bytes, response digest, finish reason and the complete usage object.

| Process | Nine short median intervals/s | Long first event ms | On repeat ms | Minor faults first | Major faults first | Read bytes first |
|---|---:|---:|---:|---:|---:|---:|
| a1 plain | 56.090196 | 2874.284618 | 2064.735012 | 46,619 | 2,332 | 268,267,520 |
| b1 df2 | 124.010219 | 2134.745308 | 2055.250286 | 47,889 | 9 | 897,024 |
| b2 df2 | 129.209839 | 2137.968460 | 2025.840750 | 47,901 | 0 | 0 |
| a2 plain | 57.415449 | 2175.665868 | 2023.565106 | 48,677 | 0 | 0 |

Short median ratios in the first and reverse-order pairs are 2.210907 and 2.250437. They do not measure concurrent traffic. The initial long input contains 6,816 tokens. Every repeated first question reported zero read bytes, zero major faults and zero prefix tokens served from the application cache. The medians of the two repeats by mode are 2,044.150059 ms plain and 2,040.545518 ms with DFlash2. Both follow-up medians are also within 21 ms on repeat. The launch with 268,267,520 read bytes took 809.550 ms longer to the first event than its own repeat. This establishes an association on a single request. It cannot identify an individual mapping or diagnose the earlier 16-second response. Deliberately clearing the shared machine's page cache was unnecessary.
