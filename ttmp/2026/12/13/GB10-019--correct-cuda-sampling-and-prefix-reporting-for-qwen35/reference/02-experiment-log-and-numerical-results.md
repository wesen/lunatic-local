---
Title: Experiment log and numerical results
Ticket: GB10-019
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
LastUpdated: 2026-12-13T22:32:41.076788093-05:00
WhatFor: ""
WhenToUse: ""
---

# Screened output sampling and graph replay

Times UTC 14 December 2026. Single GB10, TP1 for the real model. Retain the release in GB10-013 D04 as the original comparator. The isolated `compact` development tree uses the GB10-014 tied-head change. Use `CARGO_PROFILE_DEV_DEBUG=0` and `CARGO_PROFILE_DEV_OPT_LEVEL=1` as set in the scripts. All GPU test programs were executed serially.

## S01 · 03:30:36–03:31:05 · Reproduce and localize the observed failure

In GB10-013 `04-local.txt`, both `seed` requests had temperature 0.7, top-p 0.9, seed 37 and a 64-token cap. Both followed greedy requests that had already captured a one-token graph. They returned repeated fragments of the opening word until truncated. The reference engine gave one complete sentence. Repetition of a deterministic digest is therefore insufficient as a quality check.

The tied output is Q6_K, width 2,560 and vocabulary 248,320. `QscLinear::enable_q6kp_screen` repacks large Q6_K matrices with at least 16,384 rows and columns divisible by 256. Greedy generation can return a screened winner. Sampling uses `Qwen35Cuda::read_local_logits` to regenerate scores across the vocabulary from the normalized activation. The previous implementation stored `last_head_row0` inside `launch_trunk_body`. A graph replay executes captured device commands without executing Rust statements that ran at capture. A multi-row prefill thus left a positive row index behind after a subsequent graph replay wrote only row zero.

## S02 · 03:34:52–53 and 03:41:42–43 · Freeze a failing numerical regression

In `crates/cuda/tests/tp2_qwen35_parity.rs` use a separate screened output tensor, 16,384 rows by 256 columns. These are the minimum screened dimensions. Move the existing `finite_quant_blocks` fixture from `qsc_parity.rs` into `tests/common/mod.rs` for this second use. The two one-token calls deliberately warm and capture the graph. Reset and prefill [5, 7, 9] to leave the final activation in row 2. Evaluate the first predicted token with `step_logits`. Compare the screened winner with the argmax over the full returned score vector for that same step. No tolerance is required.

Stage the new test files over the original engine. For the exact original test file before the later telemetry assertions use `python3 04-red.py <path-to-GB10-019-tp2_qwen35_parity.rs>`. A local check reconstructed SHA-256 `f1d8c71192acef9ccd4ed8e7aab2a1200c20b4d585c91c5aced48fbc4f457861`. From the Spark parent execute `bash compact/ttmp/2026/12/13/GB10-019--correct-cuda-sampling-and-prefix-reporting-for-qwen35/scripts/00-freeze.sh compact before`, then `bash compact/ttmp/2026/12/13/GB10-019--correct-cuda-sampling-and-prefix-reporting-for-qwen35/scripts/01-control.sh compact before`. Cargo's JSON output in the [first build](../scripts/00-before.txt) supplied both executable paths. Running the copied test program with `--list` found three tests. The [control run](../scripts/01-first.txt) retains child statuses, including the expected failed assertion.

| Configuration | Before | After |
|---|---|---|
| `Q35_NO_GRAPH=1` | Pass | Pass |
| `LUNATIC_NO_Q6KP=1` | Pass | Pass |
| Both optimizations enabled | Fail, winner 14420 vs full-logit argmax 61 | Pass |

## S03 · 03:38:07–21 and 03:41:43–49 · Update host state at the executing entry points

Set the row index to the final input row on prefill and to zero on each one-token and multi-row verification execution. Use an ordinary `usize` under the existing mutable request methods. No device command changes. In `CudaEngine::chat_stream` capture the already determined restored prefix length in `CudaSpecStats::cached_tokens`. The CUDA arm of `chat_tokens_with_opts` forwards it to the existing service response path. The full and tied synthetic cases exercise a genuine 18-ID chat hit, compare the answer with the existing cold TP2 oracle and check zero on the subsequent miss.

Run `02-after.sh compact` with the changed files. [Compilation and hashes](../scripts/02-build.txt) include the initial service patch whose mutable default was redundant in a CUDA-only build. Run `01-control.sh compact after`. The [new results](../scripts/02-tests.txt) pass the three isolated controls, then all three Qwen35 tests and eleven sidecar tests under `LUNATIC_REQUIRE_GPU=1`. Compilation happened before both tests were run. The old and new executables were frozen separately and the evidence identifies each digest.

## S04 · 03:41:49–03:42:17 · Repeat the actual HTTP requests

Use GB10-011 `08-serve.sh compact/ttmp/2026/12/13/GB10-019--correct-cuda-sampling-and-prefix-reporting-for-qwen35/scripts/build dense plain 8192 1 single features long`. The [repaired HTTP test](../scripts/03-http.txt) comes from the development executable. In the ticket scripts directory run GB10-011 `09-reduce.py ../../GB10-013--qwen3-5-dense-gguf-on-gb10/scripts/04-local.txt 03-http.txt`. The [comparison](../scripts/03-summary.txt) matched all 17 responses outside the two sampling tests. Both seed runs returned “Three common database indexes are B-tree, hash, and full-text indexes.” in 15 completion tokens and finished by stop. Their total times were 303.642 and 291.635 ms. The earlier 64-token loops took 1,085.264 and 1,071.349 ms. These elapsed times cover different amounts of output.

The nine greedy streams had a pooled median 71.523537 tokens/s, compared with the release's 72.325598. This is a cross-profile functional control. The fenced JSON still fails a strict plain-JSON check. The stop request produced “1, 2, 3, 4, ” with the delimiter suppressed. The two retrieval answers remained correct. The second prompt produced zero cache hits even with the new reporting and took 1,603.981 ms. In `Engine::render_chat_effort`, a new assistant message with reasoning off begins with empty thinking markers. The completed assistant message contains only its visible content in the next request. A cache saved at the entire prompt or generated answer is too late to reuse this shared beginning. A separate prefix experiment can save the existing chunk boundary before the end of the prompt.

## S05 · 03:44:21–23 · Compile without the redundant initialization

The CUDA-only compiler reported a redundant initial assignment. Return the count from the backend match and keep the initialized local only in the Vulkan branch, which has several model paths. [05-build.sh](../scripts/05-build.sh) with argument `compact` [compiled the updated service](../scripts/05-build.txt). The retained S04 server used the equivalent preceding assignment. Recheck the final version as part of the multi-family regression pass.

## S06 · 04:17:15–04:17:42 · Final service binary

GB10-020 V04 produced the CUDA release binary `916fc251ababc84eca1a98fa5def6f4fc7630a1e9c856d1e28c5d684f421b8f7`. Run GB10-011 `08-serve.sh inknext/target/release dense plain 8192 1 single features long`. The [complete HTTP transcript](../scripts/06-release.txt) was reduced by GB10-011 `09-reduce.py 03-http.txt 06-release.txt` into [06-summary.txt](../scripts/06-summary.txt). All 11 short, five feature and three long responses match the preceding development build by digest, finish and both token counts. Seed 37 completed 15 tokens twice, finishing by stop in 296.898 and 285.481 ms. The nine greedy 128-token requests produced median 72.298662 tokens/s, whole request 71.269570 tokens/s and first event at 39.174518 ms. The older release was 72.325598 tokens/s. The difference is −0.0372%. No speed claim follows from that difference. The 6,833-token follow-up again reported a genuine zero-token hit.
