---
Title: Experiment log and numerical results
Ticket: GB10-011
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
LastUpdated: 2026-12-13T21:44:44.181292722-05:00
WhatFor: ""
WhenToUse: ""
---

# CUDA coverage and shared evidence

All experiments below start on 14 December 2026 UTC. Native builds use the Spark in the separate trees documented under GB10-002. The local workstation is x86_64 and does not supply a CUDA compiler. One Spark can test the single-GPU paths and the contents of additional compiled modules. It cannot test the physical links or peer synchronization of a two-GPU configuration.

## M01 · 02:44–02:47 · Inventory and reproducible downloads

Use [00-inventory.sh](../scripts/00-inventory.sh) to refresh upstream metadata, or use the [archived manifests](../scripts/sources/) to reproduce these exact revisions. Querying current metadata can change the returned commit. The [listing](../scripts/00-inventory.txt) shows the model sources, licenses as recorded upstream, sizes and object hashes. No Qwen4, Qwen3.5/3.6 or Flint weights were found in the inspected model and Hugging Face caches. The checked GGUF directory contained Inkling variants. Disk availability was about 1.1 TiB. Choose one representative data format per family with preference for the project's existing recipes. Reserve disk for persistent sidecars on the GGUF paths.

| Input | Pinned commit | Selected bytes | Motivation |
|---|---|---:|---|
| unsloth/Qwen3.5-4B-GGUF | e87f176479d0855a907a41277aca2f8ee7a09523 | 2,740,937,888 | Dense Q4_K_M with modest transfer cost |
| RadixArk/Qwen4-35B-A3B-Dflash2 | 162f0a55c9d0649a91eaf7d4514df15f6c5c95c8 | 790,328,424 | Shared CUDA proposer |
| RadixArk/Qwen4-35B-A3B-NVFP4 | b5e5f103d0413640b83981af5b9cb932fd0e6d53 | 46,909,818,878 | Same native NVFP4 format as the 5090 recipe, including tokenizer and all eleven shards |
| unsloth/Qwen3.6-35B-A3B-GGUF | a483e9e6cbd595906af30beda3187c2663a1118c | 17,730,509,792 | Routed experts with UD-IQ4_XS |
| ggml-org/Flint-v1.1-GGUF | 1b02bc87634fcb7d93250afdd9f4303f7aa118c8 | 22,624,090,944 | Separate native NVFP4 implementation with attention sinks |

The Qwen4 GGUF manifest is retained for comparison. The target and draft directories in the Qwen4 CUDA recipe use safetensors. The [data-only downloader](../scripts/02-fetch.py) selects the required model files and avoids executing external repository code. Check the plan with `python3 scripts/02-fetch.py --list` and compare [02-list.txt](../scripts/02-list.txt). A four-byte range request to the selected dense file returned `GGUF`. An initial `--max-filesize 4` probe rejected the redirect response, so the subsequent probe requested a byte range and read the first four bytes of the data stream. Run `bash repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/02-fetch.sh dense draft q4 moe flint` from the parent after the timed Inkling runs. All data go under `weights/<key>` there. Resume partial downloads, verify SHA-256 for LFS objects and Git blob IDs for small files, and retain the completed checkpoints for future runs.

## M02 · 02:47–02:48 · Find architecture-specific assumptions

The [initial run](../scripts/04-pre.txt) of `bash repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/04-tests.sh compact embedding` failed six symbol checks. The tests looked up `sm_86` and `sm_120a` directly even when the build contained a single `sm_121a` table. This occurred in Flint (one), quantized sidecars (four) and tensor-parallel communication symbols (one). The failure occurs without a GPU launch.

Follow the working Qwen4 test in `crates/cuda/tests/qwen4_kernels.rs`. Require a nonempty `cuda::CUBIN_TABLES`, then use every architecture and ELF table actually emitted. The independent `embedded_cubins_match_the_build_targets` in `kernels_smoke.rs` checks the architecture list itself. This keeps all symbol checks and handles single-architecture, mixed and desktop defaults. The [repeat](../scripts/04-post.txt) passed 1 + 4 + 1 = 6/6. The timing is compilation and test execution only. The changes are test-only. The `05-arch.sh` experiment repeats compilation for both desktop architectures separately.

## M03 · 02:47:36–02:57:02 · Compile and run the regression matrix

From the source checkout run `bash ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/03-host.sh +1.90.0 --offline`. The [first attempt](../scripts/03-host-offline.txt) stopped because the Cargo registry cache lacked `cudarc`. Removing `--offline` permitted the locked dependency resolution. [Host results](../scripts/03-host.txt) on x86_64 were 18 passed, two ignored across the CUDA, GGUF, sidecar and tokenizer crates without default features. This tests code paths available without NVCC. It supplies no GPU evidence.

On the Spark run `bash repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/04-tests.sh compact all` using the GB10-008 tree with the GB10-011 test changes. The [native CUDA suite](../scripts/04-all.txt) recorded 79 passing tests from 02:55:35 to 02:57:02, zero ignored. This was a normal test invocation. Some tests can return early on missing hardware, so a second run requiring the device is appropriate for final review. In parallel, in a separate tree, [05-arch.sh](../scripts/05-arch.sh) used `CUDA_ARCHS=sm_120a,sm_86`. It [compiled the tests and passed nine checks](../scripts/05-arch.txt) on the embedded tables between 02:55:35 and 02:56:08. These tests check the other binaries from an ARM build host. They do not execute code on an RTX 5090 or Ampere GPU. Each program records the selected file digests and Cargo switches.

## M04 · 02:55:36–03:19:15 · Stage the public checkpoints

The [fetch record](../scripts/02-fetch.txt) covers the five M01 inputs in sequence, with checks of every retrieved object. Available bytes on the volume went from 1,138,226,946,048 to 1,041,178,488,832 over this interval. Other work, including compilation and sidecar creation, shared the disk. Use the M01 sizes for checkpoint footprints. [01-bins.txt](../scripts/01-bins.txt) captures the early release tools. Repeat builds use [06-multi.sh](../scripts/06-multi.sh) with one named release tree prepared using GB10-002. All timing runs name their tree and binary SHA-256.

## M05 · 03:16–03:27 · Build a common streaming client and verify the first responses

[07-stream.py](../scripts/07-stream.py) uses only the standard library. Run `python3 repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/07-stream.py 0 probe` from the parent to check the pinned README and the two-worker barrier without opening a socket. The [probe](../scripts/07-probe.txt) returned the expected barrier ordinals 0 and 1. The public technical passage plus question is 16,820 characters with SHA-256 `35e921bfe8cc05985eb39de0ceb6f86c66869f4873a4d3b133ab259683c7fb81`. A direct `statistics.median(json.loads("[1.0,2.0]"))` probe returned 1.5 on the analysis host. The first paired replay, in GB10-012, parsed all six records including the two nonstreaming controls.

```bash
bash repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh slim/target/release ink plain 32768 1 long
bash repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh slim/target/release ink df2 32768 1 long
```

Run each separately under tmux. Capture stdout and stderr together. The script checks the available flags, uses `info` before serving GGUF, binds a loopback socket to check port availability, starts the process, checks `/v1/models` and terminates only its child. Directory checkpoints have no GGUF estimate. Their prerequisite is a successful native load. The comparative server is the already installed llama.cpp at `afe77e18fadc2e673c6a6299495a443e17378ce4` with flash attention, reasoning disabled and prompt caching requested off. Select `llama` for that arm. It is a separate process and each run captures its binary digest.

- `single` sends arithmetic and warmup controls, then three public questions taken from `perf_qwen4_cuda` in cyclic order. Each occupies each of the three positions exactly once. The nine timed responses have a limit of 128 generated tokens, matching the direct tool. Report per-question and pooled medians.
- `features` checks unwrapped JSON by parsing it, repeats a seeded sampling request to test consistency, and sends a stop string. A hidden delimiter is meaningful only if the model reached that sequence. The stop test needs the actual answer and finish reason for interpretation.
- `long` asks for the six digits 485217 embedded in project text and then asks for the reverse using the complete previous answer. This tests history handling on real text. Prompt and completion counts depend on tokenizer and template.
- `parallel` runs one pair serially and then starts those two questions together. Each pair is timed by an enclosing clock. Distinguish overlapping client connections from actual GPU batching.

The [reducer](../scripts/09-reduce.py) accepts the reference log followed by comparison logs. It checks the measured rate against raw event timestamps and records missing cache fields as unknown. It tests the response digest across reasoning and text, question history, lengths and finish reason separately. `tps` divides completion length minus one by the first-to-last nonempty event interval. `wall_tps` uses all completion tokens and total request time. `first_ms` includes the request and first nonempty output. A stream event may contain more than one token. Inspect wall time for short replies. Equality of prompt lengths alone cannot establish equality of the rendered token IDs. See GB10-009.

## M06 · 03:13:44–03:29:47 · Release cross-model build

Run `bash multi/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/06-multi.sh multi` from the isolated parent. Recreate the source overlay from `c1e77d6` on the clean tree, including the source lists recorded by the script. The [locked release build](../scripts/06-multi.txt) completed in 16m02.614s. It emitted six tools, including `perf_qwen4_cuda` for native directories and `perf_qwen4` for GGUF. An unused mutable `cached` in the CUDA-only server is consistent with the missing CUDA telemetry discovered in GB10-012. Retain this release as a control while testing the fix.

[10-direct.py](../scripts/10-direct.py) extracts the two distinct benchmark formats without combining clocks. In a ticket's scripts directory pass a perf log and the corresponding `llama-bench` log (containing `llama` in its filename). A probe on GB10-013 read the two 512 and two 4,096 results, yielding generation medians of 72.395 and 68.69. The independent JSON contained five values per configuration with generation median 63.5975 and reported mean 63.425026. The generation controls there start with zero prompt positions. Use the separate chat test for comparable prompt text.

## M07 · December 14, 04:45 UTC · Exact retrieval and workload-specific clients

The pre-change `07-stream.py` and `08-serve.sh` in `530b6ee` used a substring retrieval check. An answer could include the requested digits in a truncated reasoning trace and still be marked true. Require an exact stripped answer with a natural stop on both turns. Retain the actual text and finish reason. The previous numbers remain valid as timings. Review answers from earlier logs by reading their REPLY objects. The Flint v1.1 trace in GB10-017 prompted this change.

The shared `send` now accepts a per-client timeout. Existing tests retain their previous value. The GB10-022 client uses the one-day experiment horizon for requests that may run to 65,536 tokens. The wrapper accepts `--client file.py args...` and records the script hash before invoking it with the loopback port. The original suite invocation is unchanged. `bash -n 08-serve.sh` passed and the [two-request test](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/04-smoke.txt) verified the new call path with a 150-token English structured prompt and a 198-token AIME prompt. The paired procedures keep their original binary and input hashes.

## M08 · December 15 · Matching the external baseline

[11-gguf.sh](../scripts/11-gguf.sh) stages the same GB10-016 two-order comparison for the three single-file models. [12-gguf.py](../scripts/12-gguf.py) verifies the input history and calls the original reducer. The [probe](../scripts/12-probe.txt) reproduced 73.152319 versus 65.340641 tokens/s on the stored Qwen3.6 log. All nine paired input lengths agreed and six outputs matched per pair. The new runs were canceled before launch when the Spark was reassigned to interactive chat. The earlier Qwen3.5 and Flint measurements remain separate from release tests.

The December 15 check of [veloGB10's Flint table](https://github.com/sf-stav/veloGB10/blob/main/docs/usage-guides/FLINT_V11_SETUP.md) found 116.05 plain and 165.11 speculative math tokens/s on a single GB10 at temperature 1. [sxuff's Inkling results](https://github.com/sxuff/inkling-2-mini-spark) give 83.34 median for three questions repeated three times. Local corrected Inco gave 83.35 on that protocol. Different generated outputs and sampling settings limit performance attribution.
