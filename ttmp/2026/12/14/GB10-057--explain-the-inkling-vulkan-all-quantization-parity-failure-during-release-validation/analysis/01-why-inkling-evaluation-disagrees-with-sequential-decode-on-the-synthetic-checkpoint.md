---
Title: Why Inkling evaluation disagrees with sequential decode on the synthetic checkpoint
Ticket: GB10-057
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/kernels/src/inkling.rs
      Note: Sparse shader IDs
    - Path: repo://crates/kernels/tests/inkling_ops.rs
      Note: NaN tail sentinel
    - Path: repo://crates/model/tests/all_models_23_quants.rs
      Note: Mixed model parity fixture
    - Path: repo://crates/vk/shaders/gemv_q8.comp
      Note: Rows per subgroup
    - Path: repo://crates/vk/src/pipe.rs
      Note: Shader specialization map construction
ExternalSources: []
Summary: Audit Inkling's CPU, sequential, batched and prefill arithmetic after the clean workspace test exposed low cosine agreement.
LastUpdated: 2026-12-14T18:08:43.270789085-05:00
WhatFor: ""
WhenToUse: ""
---

# Why a Vulkan specialization offset changed the tokens produced by Inkling

> [!summary]
> A two-position Inkling evaluation selected token 99 on an Intel GPU. Both an independent CPU implementation and the same GPU processing one position at a time selected 38. The first differing activation occupied exactly half of an attention gate. The Vulkan pipeline builder had used a shader constant's numeric ID to address a packed array of values. Correcting the offset restored agreement at 140 intermediate comparisons and ten output positions.

## Establish what the test measures

The default host build of `lunatic-local` includes a model-level test named `inkling_all_23_quants_decode_batch_and_prefill_parity`. It creates a small model with deterministic tensors spanning the supported quantization formats, serializes the tensors as GGUF, builds the runtime's sidecar and executes several paths over the same six tokens. The use of many formats is significant. If a single projection is wrong, the final logits can change enough to obscure which operator first diverged.

The [fixture](https://github.com/wesen/lunatic-local/blob/b9400908278560c352a0470f38b26450b6fc4c0e/crates/model/tests/all_models_23_quants.rs) uses the prompt IDs `[3, 7, 11, 5, 19, 2]`, a context of 128 positions and a two-position batch. A logit is the model's score for one vocabulary element before the next token is sampled. For a deterministic greedy choice, the decision is the index of the largest logit. The test also measures the cosine between two complete vectors of scores.

$$
  \operatorname{cos}(u,v)=
  \frac{\sum_i u_i v_i}{\sqrt{\sum_i u_i^2}\sqrt{\sum_i v_i^2}} .
$$

These measurements answer different questions. A small change can reorder two nearly equal leading scores. Larger changes distributed over many dimensions can leave a particular leading index intact. The test already required cosine greater than 0.985 and independently checked the chosen tokens. The investigation preserved both conditions.

| Evaluation of the final position | Before | After |
|---|---:|---:|
| CPU reference | 38 | 38 |
| Sequential GPU, `step` | 38 | 38 |
| GPU prompt ingestion, `prefill` | 38 | 38 |
| GPU evaluation, `eval_logits` | 99 | 38 |
| Final pair, `step_batch` | 99 | 38 |
| Cosine of evaluation against CPU | 0.516975 | 0.993466 |

The original release `9ce565ee` and the integrated code `f208b4c` reproduced the same failure. The development GPU was an Intel Iris Xe TGL GT2 with Vulkan 1.4.318 and a 32-lane subgroup. This result concerns the Vulkan backend. The experimental CUDA path for Inkling on the DGX Spark has a separate implementation.

## Fix the history before comparing different execution shapes

A free-running comparison becomes ambiguous after the first disagreement. A decoder that continues from token 99 has a different next input from one that continues from 38. The two traces may then diverge even when every later computation is correct for its own history. Instead, the diagnostic injects the same prompt into every trial.

The first step calls `InklingGpu::step` in increasing position order and saves a complete vector of scores at each position. The second step examines every adjacent pair of tokens. To compare a pair beginning at $s$, it resets the engine, evaluates the first $s$ tokens sequentially and sends positions $s$ and $s+1$ to `step_batch`. The device returns one predicted index per position. The test reads the corresponding buffer through `read_softcapped_logits_slot` and verifies the index again.

```text
sequential = score_every_position(prompt)
for start in 0 .. length(prompt) - 1:
    engine.reset_state()
    replay prompt[0:start] one position at a time
    chosen = engine.step_batch(prompt[start:start + 2], start)
    for slot in [0, 1]:
        vector = read_logits(slot)
        assert argmax(vector) == chosen[slot]
        compare vector with sequential[start + slot]
```

Five starting positions give ten comparisons. Before the repair the returned indices and buffer readbacks always agreed with one another, yet only one matched the corresponding sequential choice. The cosine between GPU execution shapes ranged from 0.418731742 to 0.829250247. The worst discrepancy occurred on the first row with an empty history. This observation removed accumulated recurrent error from the list of explanations required to reproduce the problem.

## Identify the first differing intermediate value

The implementation in [inkling_gpu.rs](https://github.com/wesen/lunatic-local/blob/b9400908278560c352a0470f38b26450b6fc4c0e/crates/model/src/inkling_gpu.rs) constructs a sequence of device operations for each supported shape. The diagnostic marks boundaries at which an intermediate value has been computed and its storage has yet to be reused. It runs groups of the original operations, stops at a mark and reads the initialized part of the first position's buffer as 32-bit words. Comparing words preserves the exact bits of integers, floats and packed quantization data.

The first row of the two-position computation cannot depend on the token in the second row if the operator is causal. This makes it possible to compare the first row to a one-position computation. A difference can also arise from legitimate choices of reduction order. Its location, size and pattern help determine which control to try next.

```mermaid
flowchart TD
  X["Identical input and Q8 activation"] --> Q["Query, key and value projections agree"]
  X --> G["Gate projection differs at 1024 of 2048 values"]
  Q --> A["Gated attention"]
  G --> A
  A --> P["256 of 512 packed words differ"]
  P --> O["Output projection and later layers diverge"]
```

The first trace identified 256 consecutive unequal words in the 512-word packed attention output. An expanded trace examined the gate and the first key and value cache writes separately. Both 128-word cache checks agreed. The gate was identical for indices 0 through 1,023. Its two values at index 1,024 were 5.1255283 and 1.6806087. The entire remaining half differed. At this point an error in output coverage became a testable explanation.

The Q8 projection offers a control called `LUNATIC_Q8_TWO_ROWS`. With the setting disabled, all 140 marked comparisons agreed. With the setting enabled, 129 differed, beginning at the same gate. The test runs in separate processes because the runtime remembers the selected policy.

## Derive the coverage of a workgroup

The [Q8 matrix-vector shader](https://github.com/wesen/lunatic-local/blob/b9400908278560c352a0470f38b26450b6fc4c0e/crates/vk/shaders/gemv_q8.comp) uses 256 invocations per workgroup. At the subgroup size in this test that gives eight subgroups. In the ordinary layout one subgroup computes a single matrix row. A second layout lets each subgroup compute two adjacent rows while reusing the activation. The input batch dimension $M$ counts token positions. The output row count $R$ counts matrix rows. Confusing these dimensions would lead to different launch calculations.

For the two-row layout and the ordinary layout respectively, the host selects
$$
G_2 = \lceil R / 16 \rceil,\qquad G_1 = \lceil R / 8 \rceil.
$$
For $R=2048$, the two-row launch contains 128 workgroups. If each of these computes eight rows, the last written index is 1,023. This reproduces the boundary observed at the gate without making any assumption about the values of the weights.

The two-row test therefore needs a grid selected the same way as the application. A test that always launches the larger grid can conceal the problem. We added a 17-row case because 17 is the first row count that requires a second group after a full group of 16. It also exercises the shader's guard for an unpaired last row.

## Follow the shader constant to the packed byte array

A Vulkan specialization constant lets a shader declare a default value that the host may replace when it creates a pipeline. In this shader ID 0 selects $M$, ID 1 selects a separate cooperative single-row layout, and ID 2 enables two rows per subgroup. The [Inkling kernel constructor](https://github.com/wesen/lunatic-local/blob/b9400908278560c352a0470f38b26450b6fc4c0e/crates/kernels/src/inkling.rs) sends the pairs `[(0, M), (2, two_rows)]` to `Gpu::new_pipe`. Leaving ID 1 unspecified is intentional.

The shared [Vulkan pipeline builder](https://github.com/wesen/lunatic-local/blob/b9400908278560c352a0470f38b26450b6fc4c0e/crates/vk/src/pipe.rs) creates an array of map entries and an array containing the values. A [VkSpecializationMapEntry](https://docs.vulkan.org/refpages/latest/refpages/source/VkSpecializationMapEntry.html) associates a shader ID with a byte range in the supplied data. The data here contain two consecutive unsigned 32-bit values, eight bytes in total.

| Shader ID | Meaning | Position in packed values | Old byte offset | Correct byte offset |
|---|---|---:|---:|---:|
| 0 | Token positions | 0 | 0 | 0 |
| 1 | Cooperative single row | Omitted | — | — |
| 2 | Two rows per subgroup | 1 | 8 | 4 |

```mermaid
flowchart LR
  M["Constant ID 0"] --> A["Bytes 0 to 3 contain M"]
  D["Constant ID 1"] --> E["Use shader default"]
  T["Constant ID 2"] --> B["Bytes 4 to 7 contain two_rows"]
  T -. "Former offset" .-> C["Byte 8 lies outside data"]
```

The [valid usage conditions for VkSpecializationInfo](https://docs.vulkan.org/refpages/latest/refpages/source/VkSpecializationInfo.html) require every offset to fall inside the provided data. Offset eight already lies beyond this array. The original implementation happened to work for ordered, contiguous IDs starting at zero. In that special case the numeric ID equals the position in the value array. The observed half coverage is consistent with the two-row flag being inactive on this device. Invalid input to the driver offers no basis for predicting how another implementation will behave.

The narrowest reusable repair is to enumerate the pairs in packed order, preserve each declared ID, and set the byte offset to the position times the size of a value. Adding a placeholder pair for ID 1 at this caller would make the two indices coincide again, but other callers could still omit a constant or change the order of the pairs.

## Verify the local and model-level effects

The [kernel regression](https://github.com/wesen/lunatic-local/blob/b9400908278560c352a0470f38b26450b6fc4c0e/crates/kernels/tests/inkling_ops.rs) initializes outputs to NaN and rejects any nonfinite element before comparing against the existing CPU reference. This explicitly tests whether each row was written. The old code left index 16 untouched for $M=2,R=17$. The repaired version passed the 17-row test and the existing 32-row cases at $M=3$ and $M=4$, with both layouts.

Taking only the changed pipeline source into the original instrumented checkout restored bitwise agreement at all 140 marked comparisons. All ten paired output decisions agreed with sequential evaluation, and their cosines printed as 1.000000000. The instrumented test changes command submission boundaries, so the final verification repeated the ordinary model target without the extra reads. All four enabled tests passed. A separate clean host build then passed 134 workspace tests.

For reproduction, start with the [experimental record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-057--explain-the-inkling-vulkan-all-quantization-parity-failure-during-release-validation/reference/02-experiment-log-and-numerical-results.md), inspect the [missing-row failure](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-057--explain-the-inkling-vulkan-all-quantization-parity-failure-during-release-validation/scripts/03-red.txt) and run the [trace comparison program](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-057--explain-the-inkling-vulkan-all-quantization-parity-failure-during-release-validation/scripts/04-check.py) against the retained logs. Its [output](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-057--explain-the-inkling-vulkan-all-quantization-parity-failure-during-release-validation/scripts/04-check.txt) includes the input hashes. The [[PROJECT REPORT - GB10-056 - Restoring a shared Qwen4 prompt on devices without cooperative matrix prefill|Qwen4 checkpoint study]] explains the other failure exposed by the same host build.

## Later

- Exercise the sparse-ID case on a second Vulkan implementation to verify portability of the repaired map.
- Keep the CUDA model comparison independent. Agreement here uses a small mixed-format fixture and does not estimate model quality or decoding speed on the Spark.
