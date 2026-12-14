---
Title: Designing and verifying CUDA inference for Qwen35MoE GGUF
Ticket: GB10-016
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/flint_ops.cu
      Note: Selection, sigmoid gate and residual sum
    - Path: repo://crates/cuda/src/qsc_cuda.rs
      Note: Routing scratch and expert dispatch
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Shared and routed CUDA execution
    - Path: repo://crates/cuda/tests/tp2_qwen35_parity.rs
      Note: Oracle, storage and sharding checks
    - Path: repo://crates/model/src/qwen35.rs
      Note: |-
        Shared configuration and CPU reference
        Shared GGUF config and CPU reference
ExternalSources: []
Summary: Bring Qwen3.6-35B-A3B into the GB10 matrix. Check dense and routed Qwen paths independently using one device and the pinned model.
LastUpdated: 2026-12-13T22:15:45.63960664-05:00
WhatFor: ""
WhenToUse: ""
---

# Routing quantized Qwen3.6 experts on a single DGX Spark

> [!summary] A real Qwen3.6-35B-A3B checkpoint reached 73.15 generation tokens/s on one GB10 in the controlled streaming comparison. The same file under llama.cpp reached 65.34. Making the checkpoint execute required implementing the routed feed-forward layer in the Qwen CUDA runner. The low-level quantized expert machinery already existed for Flint. One application-level issue remains visible in the benchmark. A direct arithmetic request produced the right number twice, separated by a reasoning marker.

## What an architecture string tells the loader

A GGUF file carries metadata and a directory of named tensors. Each tensor has a shape, a storage type and a byte offset. An inference runtime uses the architecture field to select a program for these tensors. An account of model support needs to cover the parser, the device storage, the program and the output exposed by the server.

The file in this experiment, `Qwen3.6-35B-A3B-UD-IQ4_XS.gguf`, reports `qwen35moe`. The repository could identify it, read its configuration and estimate a 17.20 GiB working set for 8,192 positions. The CUDA configuration reader stopped at an equality check for `qwen35`. The simplest possible change would accept both strings. Inspecting the directory explains why that change alone would fail.

The dense program expects three matrices per feed-forward layer, with a possible fused gate and up projection. In the routed file, each token contributes to the computation of eight selected experts from a population of 256. An additional shared expert processes every token. A learned scalar modulates its contribution. All 40 layers contain these parameters. The attention and recurrent layers follow the same general arrangement used by the dense runner, with 30 recurrent blocks and ten attention blocks in this checkpoint. The result is a good reason to extend the existing program at the feed-forward boundary.

This report concerns single-device text inference, the GGUF plus its lossless QSC sidecar and the observed mixture of quantizations. The measured checkpoint has no routed multi-token prediction head. The experiment covers one real model, both supported gate storage layouts in small tests and simulated two-rank arithmetic. The general package's inventory of architectures does not establish a hardware-specific support matrix.

## A mathematical specification for one token

Let $x$ be the normalized column vector entering a feed-forward block, with $H=2048$ entries. Write the projection matrices in mathematical output-by-input order. GGUF lists the contiguous dimension first. This difference matters when checking dimensions in code.

For expert $e$ define

$$
F_e(x) = D_e \left[\operatorname{SiLU}(G_e x)\odot U_e x\right].
$$

Both $G_e$ and $U_e$ have shape $512 \times 2048$. The down projection $D_e$ has shape $2048 \times 512$. A router $R$ produces 256 logits. Let $p=\operatorname{softmax}(Rx)$, and let $S$ contain the eight indices with greatest probability. The selected probabilities are normalized again. With $g$ the shared expert gate and $F_s$ the independent shared feed-forward operation, the block contributes

$$
y=\sigma(g^\top x)F_s(x)+
\sum_{e\in S}\frac{p_e}{\sum_{j\in S}p_j}F_e(x).
$$

The sigmoid uses the normalized input. Applying it to the shared output, moving it into the routing softmax or treating the shared expert as a ninth selected expert changes this equation. The CPU implementation in `crates/model/src/qwen35.rs` supplies an independent reference. The GPU implementation quantizes intermediate activations, so numerical comparison also needs the margins between candidate scores.

## Following one input through the CUDA implementation

`DevQ35Routed::upload` in `crates/cuda/src/qwen35.rs` reads the router and shared gate. It checks the sidecar's actual tensor dimensions against the metadata before slicing by expert. A combined gate and up tensor has dimensions `[2048, 1024, 256]`. Separate gate and up tensors each have `[2048, 512, 256]`. The down tensor has `[512, 2048, 256]`. The uploader selects `QscMoeExperts::upload` or `upload_split_gate_up` accordingly. The ordinary projection code can evaluate the shared expert.

The quantization label on the filename gives an incomplete description of the work. Across the 40 layers, gate and up projections each occupy 4,613,734,400 bytes in IQ3_S. Thirty-seven down projections use IQ4_XS, the remaining three use Q6_K. Shared expert projections use Q8_0. Router weights and the shared scalar gates use F32. A plan that assumes four bits for every parameter will predict both the wrong memory traffic and the wrong decoder.

```mermaid
flowchart TD
  X["Normalized rows"] --> R["F32 router logits"]
  R --> K["Select eight expert IDs and normalize weights"]
  K --> P["Group row and expert pairs by expert"]
  X --> Q["Quantized activation rows"]
  Q --> E["Gate, up and down on selected experts"]
  P --> E
  E --> W["Weighted partials in token order"]
  X --> S["Shared expert"]
  X --> G["Scalar gate and sigmoid"]
  W --> C["Combine and update residual"]
  S --> C
  G --> C
```

For $M$ input rows the router creates $8M$ row-expert pairs. With several rows the same expert can appear at multiple positions. Grouping pairs by expert allows a kernel to use one expert's weights across its input group. An offset array identifies the range of pairs for each expert. A second array maps each grouped position to the source pair. The final operation needs token order because all eight contributions for a row must be combined with that row's shared output.

The new `QscMoeScratch` in `crates/cuda/src/qsc_cuda.rs` owns the routing logits, indices, weights, offsets, grouped mapping, intermediate quantization and partial results. Flint and Qwen use these same operations. Keeping a second Qwen-specific allocator and dispatcher would require maintaining the offsets and single-row conventions twice. The shared allocator reserves extra entries following the offsets for selected IDs in the single-token case.

```text
for each layer in the existing trunk
    x = normalized input after the attention or recurrent update
    if the layer has routed weights
        compute router logits for all rows of x
        choose and group the row-expert pairs
        compute selected expert outputs and apply route weights
        compute the shared feed-forward output
        combine the weighted partials and gated shared output
    else
        execute the dense feed-forward operation
    pass the result to the existing residual calculation
```

`QscMoeScratch::launch_routed` preserves the existing router's two launch configurations. A 256-thread block contains eight warps. The short path handles up to eight input rows in a single block. More rows use `fl_router_topk_stage1` and `fl_router_topk_stage2`. The kernels in `crates/cuda/cu/flint_ops.cu` already implement the selection and grouping. Two pointers added to `FlintMoeArgs` carry the scalar gate and corresponding input into `fl_moe_shexp_combine`. The argument structure grows from 168 to 184 bytes. Review the Rust and CUDA layout checks together. Flint leaves the optional gate absent.

## Why one test changed its sixth token

The first test passed separate gate and up storage and failed the fused case. The initial test generated random tensors independently along two different code paths. This made a failed comparison ambiguous. Forcing the same five previous tokens through the failing case produced these logits at the next decision.

| Execution | Token 105 | Token 14 | Token 55 |
|---|---:|---:|---:|
| CPU | 2.6737354 | 2.6243274 | 2.5839374 |
| CUDA, one rank | 2.6463284 | 2.6394503 | 2.551856 |
| CUDA, two simulated ranks | 2.6301777 | 2.6522179 | 2.5680835 |

The CPU winner leads by 0.049408. In single-rank CUDA its lead is 0.006878. The maximum absolute difference from one rank to two simulated ranks is 0.080016. Cosine similarity is 0.999712 between these two GPU results. A high cosine similarity can coexist with a different winning token.

The retained fixture constructs one set of weights, changes the storage order within each expert and requires identical returned logits across layouts. It keeps the CPU and generation checks. All four tests in `crates/cuda/tests/tp2_qwen35_parity.rs` passed. The original divergent example and the forced replay remain available in [the experimental transcript](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/07-force.txt). They bound what we can claim about sharding.

## Estimating speed on a shared machine

The release benchmark used a single slot, an 8,192-position context and loopback streaming. Each server handled the same three questions on code, structured data and prose. Each appeared three times in rotating order. Both engines generated 128 tokens per measured response. A warm-up and arithmetic check preceded the measured requests. The rate for generation excludes the first token and divides the remaining count by elapsed time from the first content event to the last. Complete request throughput includes the first token and the time before it.

An isolated release trial put the native runner at 65.92 tokens/s and llama.cpp at 67.17. An earlier development run had given 75.93. Choosing a winner from these runs would confound the implementation with the time of measurement. We started fresh servers in A, B, B, A order. Both engines had the same average position in this sequence. That controls linear drift. It cannot eliminate changing contention on a shared host.

| Release server | First trial | Second trial | Median across 18 requests | First event |
|---|---:|---:|---:|---:|
| lunatic-local | 72.74 | 73.56 | 73.15 tok/s | 75.11 ms |
| llama.cpp at `afe77e1` | 65.22 | 65.65 | 65.34 tok/s | 94.10 ms |

The ratio of generation medians favors the native runner by 11.96%. The median ratio after pairing requests is 1.1267. All 18 pairs favor the native runner. Complete request medians are 70.74 and 62.85 tokens/s. The 18 pairs cover three distinct prompts, so their agreement provides evidence for repeatability within this workload. Extending that conclusion to arbitrary prompts would require a larger collection. The [paired reduction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/15-summary.txt) and [raw telemetry](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/14-paired.txt) permit a fresh calculation.

## Application behavior and reproduction

The first real load converted 733 tensors in 61.5 seconds. Subsequent tests retained the 17,720,000,512-byte sidecar. The first generation of a short Paris answer and a longer retrieval both reached the expected answer and end marker. A follow-up test revealed only 10 matching tokens out of 16 after restoring a prefix. [The prefix investigation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/scripts/04-results.txt) measured 16 out of 16 after the repair. The plain arithmetic check still returned `408\n</think>\n\n408`. A consumer expecting an integer would reject it. Keep this failure distinct from the routing test.

To repeat the controlled result, use the changes in `84a2c47` and `7774301` with the model and setup recorded in [experiments E01 through E08](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/reference/02-experiment-log-and-numerical-results.md). Check `lunatic-local info` with the intended context. Build with [the release script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/10-release.sh), then use the [paired server procedure](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/14-paired.sh) and [reducer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts/15-compare.py). Preserve the sidecar, binary hashes and ordering. [[PROJECT REPORT - GB10-014 - Loading Qwen3.5 tied embeddings as a quantized CUDA output projection|The tied embedding study]] explains a separate failure at the dense output projection. It is useful to distinguish that load-time issue from the routed execution problem examined here.

## Later

- Compare the rendered chat tokens and terminal delimiters for the arithmetic case before changing how the API returns text.
- Validate two physical GPUs separately. Local rank simulation exercises slicing and summation without exercising device communication.
- Measure wider prefill batches by selected expert occupancy. The short streaming result does not identify which grouped projection limits prefill.
