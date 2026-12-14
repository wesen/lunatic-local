---
Title: Tracing native Inkling activations to the first numerical divergence
Ticket: GB10-048
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_attn.cu
      Note: Fused preparation
    - Path: repo://crates/cuda/cu/inkling2_common.cuh
      Note: Shared vector reduction
    - Path: repo://crates/cuda/cu/inkling2_norm_res.cu
      Note: Standalone clipping
    - Path: repo://crates/cuda/tests/kernels_smoke.rs
      Note: Exact device regression
    - Path: repo://crates/cuda/tests/oracle.rs
      Note: Reference for CUDA tests
    - Path: repo://crates/model/src/inkling.rs
      Note: Independent scalar semantics
ExternalSources: []
Summary: Investigate the 752 of 860 native agreement result in GB10-046 using matching operator inputs and controlled interventions.
LastUpdated: 2026-12-14T14:23:31.26646372-05:00
WhatFor: ""
WhenToUse: ""
---

# Tracing native Inkling activations to the first numerical divergence

## The question at the boundary between model and implementation

The checkpoint defines a distribution over the next token, conditional on the input IDs. Two programs can sample different acceptable answers from the model. They can also implement different mathematical functions and both pass an easy end-to-end task. Our job is to identify which situation applies. The first experiment compares floating-point intermediate values. The second isolates a single tensor operation. The third measures its effect on complete predictions. The fourth asks what happened to observable task results and speed.

[GB10-046](../../GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/reference/02-experiment-log-and-numerical-results.md) evaluates the published mixed-precision weights with FP32 matrix multiplication, with optional BF16 rounding and low-precision expert inputs. GB10-045 fixes histories from two engines. GB10-047 provides answer keys. This investigation uses exactly the same Inkling-2-Mini text model and those short histories on one SM121a GPU. The arithmetic correction concerns the existing Inkling Q and relative-position (R) head clipping functions in CUDA. Both the original safetensors and GGUF loaders supply per-head scale vectors. The comparison tensor capture supports one text slot, TP=1, context 32,768, prompt length 44, four successive forced one-row steps, no draft and the original 24-layer, 48-visit schedule. CUDA engine tests cover additional modes separately. No claims about multi-GPU throughput, large-model generalization or unrelated model families follow from the six histories.

## Read the calculation in order

Each attention layer projects a query Q of width 128 per query head and a relative-position vector R of width 16. The relative projection contributes a learned term to the attention logit for a key at a given distance. Both vectors have learned scale parameters stored per coordinate. For a vector \(x\), scale \(s\), clipping radius \(c\), position multiplier \(\tau\) and existing CUDA stabilizer \(\epsilon=10^{-6}\), compute

$$
u_i = x_i s_i,\qquad
f = \min\left(1,\frac{c}{\sqrt{\sum_i u_i^2}+\epsilon}\right),\qquad
y_i = \operatorname{bf16}(\tau f u_i).
$$

Clipping bounds the scaled vector's L2 norm before the position multiplier. K has its own convolution and clipping without this learned scale. The sink is an additional softmax input. The attention gate multiplies aggregated values after the softmax. They are all outside the change.

```mermaid
flowchart TD
    P["Packed Q, R, gate, sink"] --> U["Split by row and query head"]
    U --> Q["Scale Q by learned vector"]
    U --> R["Scale R by learned vector"]
    Q --> CQ["Block sum of squared coordinates and clip"]
    R --> CR["Warp sum for 16 relative coordinates and clip"]
    CQ --> S["Q times K plus relative logit"]
    CR --> D["R times distance projection"]
    D --> S
    U --> T["Sink and gate"]
    T --> A["Softmax with sink, weighted V, sigmoid gate"]
    S --> A
    A --> O["Output projection, convolution and residual"]
```

Consider the two nonzero coordinates \(x=(1.5,2)\), \(s=(-4,4)\) and \(c=5\). Before scaling the norm is 2.5. After scaling it is 10. A factor computed from 2.5 leaves \((-6,8)\). A factor computed from 10 produces \((-3,4)\) after BF16 rounding. The epsilon changes a value near three by less than \(10^{-6}\), far below the nearest BF16 rounding midpoint. A second head with \(x=(6,8)\) and \(s=(1/2,1/4)\) has scaled norm \(\sqrt{13}\), below five. It should retain \((3,2)\). The examples test expansion, contraction and a sign change.

## Finding the operation

`crates/cuda/src/runner.rs` calls `forward_post_embed_body_ex` on chunks and `step_logits_inner` on forced rows. Both enter `run_layer_gpu`. Every visit has its own cache and reuses scratch allocations. A pointer read after the whole forward pass may observe a different array. The temporary injector reads at the corresponding stage, synchronizes the stream first and saves a named file before the next use. Never time this build.

1. Read `input`, the incoming partial residual, and the three normalized projection sources `xq`, `xk` and `xv`. For shared projection inputs copy from the address the kernel actually reads.
2. After attention, read the clipped Q and R, raw sink and gate and gated output `y`. The prefill and step schedules share the packing contract in `Ink2AttnPrepArgs`.
3. Read post-convolution attention and the normalized expert input. Store selected expert IDs, weights and the FP32 down-projection contribution per selected expert. Sum the eight contributions in CUDA order and round to BF16 for the convolution input.
4. Read the outgoing residual and advance to the next visit. A new pass through the middle layers restores the prelude and uses previous-pass messages.

```text
for visit in the model schedule:
    for observable operation in this visit:
        expected = evaluate_checkpoint_equation(inputs)
        observed = concatenate(prefill_44, step_44, step_45, step_46, step_47)
        record squared norms, squared difference, maximum, exact count and dot
        if localizing:
            continue the calculation using observed
        else:
            continue the calculation using expected
```

The independent equations are reused from `GB10-046/scripts/02-math.py`. In the localized pass, each available native tensor replaces the computed value after measurement. A small error at the next boundary then bounds the difference over the intervening operations under those inputs. Unobserved suboperations such as K/V projection and cache formation remain grouped. A second pass allows errors to accumulate naturally. Its disagreements cannot localize a defect by themselves.

## Why the previous tests passed

`crates/model/src/inkling.rs::l2_clip` and the separately distributed [vLLM implementation](https://github.com/vllm-project/vllm/blob/main/vllm/models/inkling2/nvidia/ops/norm.py) compute the norm of the scaled vector. The scalar CPU model omits the CUDA epsilon. The pre-change `crates/cuda/tests/oracle.rs::qk_l2_clip_heads` measured the raw norm, mirroring both CUDA kernels. The CUDA fixtures generate scales close to one. A test with no scale or a vector below both thresholds cannot distinguish the two orders. The new case uses the independent scalar model and analytically chosen inputs far from BF16 rounding midpoints, so it can compare every BF16 word exactly.

## Implementation choices

- Correcting only `ink2_attn_prep_fused` is the smallest change to the active path. It would leave the standalone `ink2_qk_l2_clip` kernel with the other definition. Both already share `inkling2_common.cuh`. One inline `ink2_clip_head` routine covers the two call sites, using `lf_warp_sum` for R of width at most a warp and `ink2_block_sum` otherwise. The caller uses the first warp only in the former case. All block members participate in the latter.
- A separate preprocessing kernel would add a launch and another read and write per tensor. Keeping the first scaled coordinate in a register uses the existing one-coordinate-per-thread layout for the published head sizes. The strided loop preserves the existing wider-vector behavior. A null scale means multiplication by one.
- A comparison using the test oracle alone would preserve the original common error. The repaired oracle keeps its FP64 accumulation and the original epsilon and temperature. The device regression test instead consults the scalar model on deliberately exact inputs.
- Editing model files or re-quantizing weights would prevent isolation of the operator. The tensors, context budget, histories, prompt renderer and precision switches remain fixed.

The change introduces no dependency, API, tensor shape, loader or cache format. The same kernel serves prefill, eager decode and speculative verification, including graph dispatch. The test launch includes only the two query head blocks for each row. The independent KV subgrid has no shared state with those blocks. Width 16 exercises the deployed relative head. Width 64 is a two-warp test of the existing larger branch. Two rows with log floor one cover both unit and non-unit positional scaling. A full 128-thread block follows the launch in `run_layer_gpu`.

## Later

- Multi-GPU hardware validation would require a second device. The trace is scoped to a single Spark.
- Long-context position scaling and conversion boundaries can be investigated separately if a residual discrepancy depends on position.
- Model-level task rankings require more than the short deterministic answer panel. Use the checked predictions as regression data.
