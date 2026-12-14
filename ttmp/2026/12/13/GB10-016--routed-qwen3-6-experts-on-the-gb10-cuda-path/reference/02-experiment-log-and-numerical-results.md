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
