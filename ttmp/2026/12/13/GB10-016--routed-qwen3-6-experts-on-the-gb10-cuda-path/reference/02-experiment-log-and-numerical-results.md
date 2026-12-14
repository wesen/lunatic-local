---
Title: Experiment log and numerical results
Ticket: GB10-016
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
LastUpdated: 2026-12-13T22:15:47.048959073-05:00
WhatFor: ""
WhenToUse: ""
---

# CUDA execution of the public routed Qwen3.6 GGUF

Dates are UTC on December 14, 2026. The commands below start in the GB10-002 parent on bling, one GB10 at compute capability 12.1. Use the `weights/moe` file pinned in GB10-011 M01 and M04 with SHA-256 `649d7508507b84638732c4f52c24c8b15843c6dca2f3ff793ae07c14a67ebbb3`. The tree `moe` starts from the same upstream archive as `compact`. All test wrappers use the locked Cargo dependency set. The development profile is debug without symbols, optimized at level 1. CUDA kernels still come from the repository build script.

## E01 · 03:16:25–38 · Locate the loading failure

Run `bash compact/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/00-probe.sh compact` with [00-inspect.rs](../scripts/00-inspect.rs) next to [00-probe.sh](../scripts/00-probe.sh). The wrapper registers a disposable integration test, prints only checkpoint structure and moves it back to the ticket directory afterward. The [complete trace](../scripts/00-probe.txt) shows a 17.20 GiB estimate for 8,192 positions, a 121.69 GiB GPU heap, a valid shared model configuration, and the CUDA error `Qwen35CudaConfig: expected architecture 'qwen35', got 'qwen35moe'`.

The model has 40 trunk layers, 30 recurrent and ten full attention, no multi-token prediction block, 2,048 hidden values and two KV heads. In every block, a 2,048 by 256 F32 router selects eight experts. Each has 512 intermediate values. The independent shared expert has width 512 and its own F32 scalar gate. The per-tensor inventory below is measured over the whole file.

| Part | GGUF element formats | Tensor count | Bytes in input |
|---|---|---:|---:|
| Routed gate or up, each | IQ3_S | 40 | 4,613,734,400 |
| Routed down | IQ4_XS | 37 | 5,276,434,432 |
| Routed down | Q6_K | 3 | 660,602,880 |
| Router | F32 | 40 | 83,886,080 |
| Shared expert scalar gate | F32 | 40 | 327,680 |
| Shared gate, up or down, each | Q8_0 | 40 | 44,564,480 |

The ordinary dense names `ffn_gate.weight`, `ffn_up.weight` and `ffn_down.weight` are absent. The actual tensors include a third expert dimension. Merely accepting a second tag would fail at weight upload and would omit routing semantics.

## E02 · 03:31:34–03:32:39 · Independent CUDA reference

Run [01-llama.sh](../scripts/01-llama.sh) from the parent. [Direct benchmark](../scripts/01-llama.txt) used llama.cpp `afe77e1`, offline, flash attention on. The averages were 2,733.863816 for pp512, 2,699.541330 for pp4096 and 68.417745 for tg128 without a prompt. The reference packed size is 17,719,519,744 bytes for 34,660,610,688 parameters. Direct rate denominators differ from streaming.

Run GB10-011 `08-serve.sh multi/target/release moe llama 8192 1 single features long` to reproduce [HTTP output](../scripts/02-llama-http.txt). From the scripts folder run `python3 ../../GB10-011--gb10-validation-across-cuda-model-families/scripts/09-reduce.py 02-llama-http.txt` for [the summary](../scripts/02-summary.txt). Nine 128-token requests gave median generation 67.173134 tokens/s, complete request 64.560106 tokens/s and first event 94.230841 ms. Code, structured and prose medians were 67.365510, 66.633768 and 67.173134. Arithmetic, JSON, two fixed-seed replies and a stop check passed. The 6,805-token retrieval and 6,837-token follow-up returned exactly 485217 and 712584, taking 2,826.655 and 2,879.723 ms. The reference server had prompt caching disabled. These results prove the input is usable on the device.

## E03 · 04:03:20–04:04:54 · Share the routed calculation with Flint

Inspect `model::qwen35::qwen35_cpu_step` for the mathematical contract. The existing Flint router implements softmax over up to 256 candidates via eight values per warp lane, keeps at most eight choices, renormalizes their weights and can multiply the selected weights by a route scale. The expert uploader supports both combined and split gate/up data, and a distinct down quantization. Reuse both through `QscMoeScratch` in `crates/cuda/src/qsc_cuda.rs`. The new optional shared sigmoid gate is evaluated in the final combine kernel. Two additional pointers increase `FlintMoeArgs` from 168 to 184 bytes. Match the Rust and CUDA static assertions.

From the parent use `bash moe/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/03-shared.sh moe`. The [first compile](../scripts/03-compile.txt) failed at `flint.rs:1246` with E0063. The constructor needed defaults for six fields that the new shared helper fills before routing. Removing the two explicit null pointers and setting `..Default::default()` fixed it. To reproduce that failed revision from E03, replace the default at the shared expert initializer with explicit `sh_gate_w: 0` and `sh_input: 0` before `sh_down` and verify the recorded source digest. The [second run](../scripts/03-shared.txt) passed two Flint primitive tests, eleven QSC tests including mixed and all 23 canonical expert formats, and one end-to-end Flint TP1 / simulated TP2 test. On this one physical GPU the TP2 checks exercise local sharding and recombination only.

## E04 · 04:06:12–04:15:15 UTC · Routed CUDA upload, scheduling and CPU check

Use [04-build.sh](../scripts/04-build.sh) with argument `moe` from the experiment parent. It builds the CUDA-only CLI, Qwen and Flint probes using the dev profile with opt-level 1 and no debug information. The [first build](../scripts/04-build.txt) still printed a hardcoded qwen35 banner. The [second](../scripts/04-build2.txt) at 04:11:18 uses the detected architecture in the engine and CLI. The optional model dependency uses the existing GGUF config reader. A missing attention value width defaults to the key width, as in the old CUDA parser. Validate head size, state size, convolution width, expert layout, shape, rank slicing and activation blocks before dispatch. The benchmark input has no routed next-token head. Dense MTP remains available.

To repeat the initial [failing test](../scripts/05-parity.txt), use the archived [05-fixture.rs](../scripts/05-fixture.rs) as `crates/cuda/tests/tp2_qwen35_parity.rs` in an isolated tree and run `bash …/05-parity.sh moe`. Three tests passed. The separate gate/up tensors passed the same comparison that failed for the fused fixture. The original generator advanced the random state differently on the two branches. It created two different models, so it could not measure a pure storage-layout effect.

At 04:09:30, [07-force.sh](../scripts/07-force.sh) and [07-force.py](../scripts/07-force.py) rebuilt that failing input and forced five matching decisions at the disagreement. The [sixth decision](../scripts/07-force.txt) saw the following logits.

| Runner | Token 105 | Token 14 | Token 55 | Winning margin |
|---|---:|---:|---:|---:|
| CPU | 2.6737354 | 2.6243274 | 2.5839374 | 0.04940796 |
| TP1 | 2.6463284 | 2.6394503 | 2.551856 | 0.0068781376 |
| Simulated TP2 | 2.6301777 | 2.6522179 | 2.5680835 | 0.022040129 |

CPU versus TP2 cosine 0.9996820422990301, maximum absolute error 0.070478916. TP1 versus TP2 cosine 0.9997116644753969, maximum 0.08001596. Both differences exceed the winning margin. This is a real example of cross-rank greedy variation and remains in the record. The retained test draws the same tensors for both layouts, rearranges bytes per expert, applies the original oracle and generation assertions and adds an equality check on every returned logit. Rerun [05-parity.sh](../scripts/05-parity.sh) on the tracked test. The [result](../scripts/08-parity.txt) is 4/4. Both layouts give CPU-to-TP1 cosine 0.99991608 and maximum 0.039885, TP1-to-TP2 cosine 0.99990321 and maximum 0.054696. One physical GPU was used throughout.

## E05 · 04:07:44–04:09:29 UTC · Real Qwen3.6 checkpoint

Run [06-model.sh](../scripts/06-model.sh) with `moe debug`. The [transcript](../scripts/06-model.txt) includes the model and binary hashes, memory estimate, and clocks. First load converted 733 tensors in 61.5 s. The sidecar occupies 17,720,000,512 bytes. The raw 19-token prompt produced Paris and the end marker. Its fixed count of 16 also includes post-stop tokens. Rate 75.55 tokens/s. The 3,961-token retrieval produced `AMBER-QUARTZ-94812` and the end marker, prefill 3,875.5 tokens/s and generation 66.90. The prefix example had 1,043 hits out of 1,063 but only 10/16 output IDs agreed. GB10-021 compares restores to a fresh execution partitioned at the same offset.

## E06 · 04:15:16–04:15:57 UTC · First server result

Run GB10-011 `08-serve.sh moe/target/debug moe plain 8192 1 single features long` and reduce [09-local.txt](../scripts/09-local.txt) with `09-reduce.py 09-local.txt 02-llama-http.txt`. The [paired summary](../scripts/09-summary.txt) reports 75.927667 vs 67.173134 tokens/s for the median of nine generations (+13.03%), 73.259078 vs 64.560106 tokens/s for the complete request and 75.430271 vs 94.230841 ms to the first event. All nine reached 128 tokens on both servers. Six of the eleven short outputs including controls matched by digest. JSON, stop and repeated seed passed. The native answer to the arithmetic check was `408\n</think>\n\n408`, which fails the exact contract. The two long queries returned exactly 485217 and 712584 in 2,002.087 and 2,006.530 ms, both without reuse. Do not equate these timings with equivalent replies or a release-build result.

At 04:19:50 create a fresh `routed` tree with GB10-002 `01-tree.sh` and overlay the files enumerated by [10-release.sh](../scripts/10-release.sh). This isolates the pre-cache version from ongoing development.

## E07 · 04:19:57–04:38:13 · Independent release

[10-release.sh](../scripts/10-release.sh) with `routed` built the six listed programs using the checked-in release profile and [recorded hashes](../scripts/10-release.txt). This tree predates GB10-021. [11-direct.sh](../scripts/11-direct.sh) with `routed` runs fixed lengths in the order 512, 4096, 4096, 512. GB10-011 `10-direct.py 11-direct.txt 01-llama.txt` reduces the [output](../scripts/11-direct.txt) to [11-summary.txt](../scripts/11-summary.txt). Generation after 512 prompt tokens measured 64.56 and 57.48 tokens/s. After 4,096, 70.51 and 60.66. Prefill measured 3,367.0 and 3,320.6 tokens/s at 512, 4,177.9 and 2,057.4 at 4,096. The 3,961-token retrieval run found the exact expected string at 3,982.9 prefill and 57.90 generation tokens/s. The release also reproduced the 10/16 prefix disagreement. See [the subsequent fix and both real-model controls](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/scripts/04-results.txt) at `b44b49f` for the repaired 16/16 comparison.

Use GB10-011 `08-serve.sh routed/target/release moe plain 8192 1 single features long` from prior to the GB10-022 client extension. Reduce [12-http.txt](../scripts/12-http.txt) via `09-reduce.py 12-http.txt 02-llama-http.txt`. The [summary](../scripts/12-summary.txt) gave 65.924488 vs 67.173134 tokens/s across nine streams, reversing the ranking from E06. First-event medians were 75.066311 vs 94.230841 ms. The arithmetic response still contains the extra tag. The isolated result warranted a balanced comparison.

## E08 · 04:39:01 and 04:42:04–04:44:20 · Alternate the two servers

[13-observe.sh](../scripts/13-observe.sh) confirmed the availability of SM clock, temperature, power and allocation fields. [Raw telemetry](../scripts/13-observe.txt) showed memory clock unavailable on this platform. [14-paired.sh](../scripts/14-paired.sh) with `routed` takes one sample approximately every second while alternating A, B, B, A. This gives equal average test order. A denotes the release CUDA runner and B llama.cpp. Tests use one slot, 8,192 context, three questions rotated through each of the three positions with 128 completion tokens. Each fresh server performs the arithmetic canary and warm-up before these timed generations. No other benchmark from this investigation ran concurrently.

Run `python3 15-compare.py 14-paired.txt` on the [complete transcript](../scripts/14-paired.txt). The [reducer](../scripts/15-compare.py) pairs by name and repetition, asserts equal history hashes and length, and excludes warm-up. [Detailed results](../scripts/15-summary.txt) include the following values.

| Trial | Generation tokens/s | Whole tokens/s | First event ms | CPU busy across process lifetime |
|---|---:|---:|---:|---:|
| A1 | 72.738855 | 70.250173 | 74.931115 | 48.427% |
| B1 | 65.217729 | 62.661582 | 95.923170 | 51.315% |
| B2 | 65.654730 | 62.923132 | 92.281727 | 52.673% |
| A2 | 73.559456 | 71.221808 | 76.155727 | 63.124% |

Across 18 replies per engine, medians were 73.152319 vs 65.340641 (+11.96%), 70.735990 vs 62.845759 (+12.55%), 75.109260 vs 94.102448 ms. The median of the 18 paired generation ratios was 1.126693 and all favored A. Nine digests repeated within each engine. Cross-engine text may differ. A printed the extra tag twice. SM clocks ranged 2,405–2,411 MHz. Two existing allocations (26,138 and 172 MiB) were present at each launch. CPU values span the whole startup and request sequence, from `/proc/stat`. These data cannot attribute the isolated slow E07 run to any particular process. The rotation repeats only three questions. Treat these as within-workload results.

The last interrupted telemetry line contained only the word `GPU` and a trailing space. Removed that space only for Git whitespace checks. Incoming SHA-256 `0c3bd186430bdc91ff0bb67a0147c2423908feba00f83f92cf931807e0ae74ae`. The reducer output stayed byte-identical.
