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
