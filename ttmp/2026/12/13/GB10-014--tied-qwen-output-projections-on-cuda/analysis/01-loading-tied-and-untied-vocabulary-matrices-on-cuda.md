---
Title: Loading tied and untied vocabulary matrices on CUDA
Ticket: GB10-014
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Select the original GGUF tensor before loading either vocabulary layout
    - Path: repo://crates/cuda/tests/tp2_qwen35_parity.rs
      Note: Shared oracle exercise for both layouts
    - Path: repo://crates/model/src/qwen35.rs
      Note: CPU contract and output_weight_name
ExternalSources: []
Summary: Fix the missing output tensor on dense Qwen checkpoints whose vocabulary projection uses the input table.
LastUpdated: 2026-12-13T22:02:36.723401255-05:00
WhatFor: ""
WhenToUse: ""
---

# Loading Qwen3.5 tied embeddings as a quantized CUDA output projection

> [!summary] An architecture decision at load time
> A public Qwen3.5-4B Q4_K_M file carries its input embedding and vocabulary projection in one tensor. The original CUDA loader required a separate output tensor. Choosing the projection from the GGUF directory fixed all seven load failures without converting the checkpoint or modifying the sidecar format. The test suite now covers both layouts.

## Two uses of a vocabulary matrix

A causal language model begins with an integer token and ends with a vector of scores for the next token. Let $V$ be vocabulary size, $d$ the hidden width and $E$ a matrix with $V$ rows and $d$ columns. At input, the model retrieves one row $E_i$ for token ID $i$. At output, it normalizes a hidden vector $h$ and computes a logit for each candidate token. A model with a separate output matrix $W$ computes $z_j=W_j\cdot h$. A model with tied weights uses $z_j=E_j\cdot h$.

Tying is a statement about parameter values. The execution requirements of the two operations are different. Input lookup uses a small number of selected rows. Output projection reads a substantial fraction of the matrix. An implementation can keep a convenient representation for indexing and a packed one for the projection while still respecting the same learned weights. Requiring one physical allocation for both operations would introduce a change in CUDA access patterns.

The experimental input was [Unsloth’s Qwen3.5-4B GGUF](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/e87f176479d0855a907a41277aca2f8ee7a09523), file `Qwen3.5-4B-Q4_K_M.gguf`. Its digest starts with `00fe7986ff5f6b46`. The file has 32 blocks, eight using full attention and 24 using a recurrent linear attention calculation. The width is 2,560. This study concerns the boundary before and after that stack. The loader must resolve the correct parameter names before any prompt reaches the device.

## Separating a valid omission from a missing cache entry

A GGUF file contains a directory of named tensors, element types and dimensions. The runtime also uses a `.qsc` sidecar. The sidecar stores quantized codes and scales in layouts chosen for the kernels. It is derived from the source file. On the Spark the first build wrote 426 tensors in 7.7 seconds. Every one of the seven initial benchmark commands subsequently ended with `missing .qsc tensor output.weight`.

Three hypotheses fit the initial message. The source might be incomplete. The sidecar builder might have lost a tensor. The CUDA loader might be asking for an optional tensor. Rebuilding the same sidecar would test little about these alternatives. The inspection program reads both directories and asks the existing CPU configuration what a valid graph would use.

| Parameter | Source GGUF dimensions | Bytes | Sidecar representation |
|---|---|---:|---|
| `token_embd.weight` | [2560, 248320] | 521,472,000 | Q6K |
| `output.weight` | Absent | — | Absent |
| `output_norm.weight` | [2560] | 10,240 | F32 |

The dimension order in the GGUF directory puts the contiguous hidden width first. For the mathematical convention above, there are 248,320 rows. The file’s Q4_K_M label describes a quantization mix. This matrix is specifically Q6_K. Each group of 256 weights occupies 210 bytes. The measured size follows directly.

$$
248320 \times \frac{2560}{256} \times 210 = 521472000\ \text{bytes}.
$$

`Sidecar::needs_rebuild` reported that the cache was current. `model::qwen35::Qwen35Config::from_gguf` recognized the tied layout and `output_weight_name()` selected the embedding. The CPU graph already had the required interpretation. The independent runtime used in GB10-013 also loaded the file. The next step was to test the corresponding branch in CUDA.

```mermaid
flowchart TD
    G[Open GGUF and the corresponding QSC] --> E[Input lookup from token embedding]
    G --> D{Source has output.weight}
    D -->|Yes| O[Select output.weight]
    D -->|No| T[Select token_embd.weight]
    O --> Q[Find selected projection in the sidecar]
    T --> Q
    Q --> V{Vocabulary split}
    V -->|One rank| A[Upload full matrix]
    V -->|Two ranks| S[Upload local rows]
    A --> H[Existing output head execution]
    S --> H
```

## Keeping the selection in the right layer

The repair in `crates/cuda/src/qwen35.rs` changes `Qwen35Weights::load`. It resolves one tensor name from the GGUF directory before entering either output upload branch. The input path already decodes the embedding into BF16 for indexing and uses `MemBuffer::upload_host_mapped_or_device` or an existing shared representation. The output projection uses the existing quantized `QscLinear` implementation. The normalized output vector still uses the separate `output_norm.weight`.

```text
if the source has a dedicated output.weight:
    name = output.weight
else:
    name = token_embd.weight

if the existing vocabulary partition is active:
    upload the rank's rows of name from QSC
else:
    upload the full matrix of name from QSC
```

There is an important distinction between this rule and trying an alternative name after a sidecar lookup fails. If the source explicitly contains separate learned matrices, substituting the embedding when a sidecar entry is absent changes the function computed by the model. The source declares the layout. A missing required entry still reaches the ordinary sidecar lookup. Another possible implementation would duplicate the embedding under a synthetic output name during conversion. That would consume storage and make a model-level choice part of a format shared across architectures. The source selection requires no format change.

At this revision the CUDA crate only used the CPU model crate in tests. The production condition duplicates the already implemented `Qwen35Config::output_weight_name` decision in a small local expression. This avoids adding a runtime dependency for a single name. When adding routed experts in GB10-016, the need to share configuration rules extends to layer dimensions and routing metadata. That work is an opportunity to use a common parser for both decisions.

### Single and split vocabulary projections

On one GPU, `QscLinear::upload_full` receives the selected name. A two-rank execution uses `upload_submatrix`, retaining every hidden column and dividing the vocabulary rows at a multiple of sixteen in the existing implementation. For 248,320 rows this gives 124,160 per rank. The second rank retains the correct global ID offset. A hard-coded name in either branch would leave one configuration unusable.

The output path can also pack suitable Q6_K heads for screened greedy selection. That optimization computes a winner without necessarily materializing all scores. A successful greedy test is insufficient evidence for sampling from a distribution, which needs the logits. The subsequent service tests in GB10-013 exercise that boundary separately. The tied-embedding change itself leaves the selection kernels untouched.

## Proving the failure and testing the correction

`crates/cuda/tests/tp2_qwen35_parity.rs` already builds a small checkpoint. It has three recurrent layers, one full attention layer and a next-token prediction block. Each recurrent group has three value heads per key group, exercising the nontrivial rank mapping. The original test emitted a floating-point embedding and a separate quantized output. The new case emits a quantized Q8_0 embedding and omits the output. Both use the CPU model’s output selector for the reference calculation.

The existing separate case passed before the fix and the new case failed at the expected sidecar lookup. The same test pair passed after the fix. Each exercise includes the following independent observations.

- Compare the full next-token score vector from the CPU reference and the one-rank CUDA run. Retain the existing cosine bound above 0.999 and maximum absolute difference below 0.1.
- Compare the one-rank and split results with the existing cosine bound above 0.9995 and the same absolute bound.
- Compare greedy token IDs from ordinary execution with single-rank and split multi-token prediction.
- Restore the saved prefix, compare with fresh evaluation and then repeat after an early callback stop.

The tolerances are the project’s pre-existing synthetic regression criteria. No additional tolerance was introduced to accept the new case. The Spark has one GPU, so the two-rank test uses `open_qwen35_tp2_simulated_on_single_gpu`. This checks row selection and numerical combination. It cannot validate physical peer communication across PCIe.

## Results on the pinned checkpoint

The development run used one GPU, 8,192 context positions and a 1,024-token prefill chunk. The first answer to a 19-token question began with Paris. The prefix experiment restored 1,043 of 1,063 input tokens. Prompt evaluation fell from 242.1 to 38.0 ms, with all sixteen output tokens matching fresh execution. Retrieval from a 3,961-token prompt yielded the exact archive passphrase. Those runs provided an early functional check.

The release run repeated the same test with the sidecar retained. Prompt evaluation took 241.2 ms cold and 37.0 ms after restoration. This measures prefill time inside the process. A complete HTTP first-event latency also includes request parsing, dispatch and delivery. The first two direct 512-token prompt runs gave 72.42 and 72.37 generated tokens/s under the harness’s 128-token convention. The independent comparison and the remaining service observations belong to GB10-013.

## A checklist for another checkpoint

Inspect the source directory, the derived sidecar and the CPU model configuration together. Compare quantization at individual tensor granularity. Construct a minimized input that retains the optional layout and verify that it fails before changing the loader. Run the existing separate-weight case after every change. Include an actual load of the public file because the toy checkpoint and the model can select different specialized kernels.

### Later

- Exercise the split layout on physical dual-device equipment when available.
- Validate the large Q6_K head under sampling and graph replay in GB10-019.
- Consolidate the configuration decision with expert metadata when implementing the routed family.

## Evidence and entry points

Implementation commit `a9b2bdd` contains the paired regression test and loader change. Read the [H01–H02 experiment log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-014--tied-qwen-output-projections-on-cuda/reference/02-experiment-log-and-numerical-results.md), [directory inspector](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-014--tied-qwen-output-projections-on-cuda/scripts/00-inspect.rs), [initial failure](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-014--tied-qwen-output-projections-on-cuda/scripts/00-before.txt), [post-fix device checks](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-014--tied-qwen-output-projections-on-cuda/scripts/01-dense.txt) and [release repetition](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-013--qwen3-5-dense-gguf-on-gb10/scripts/03-release.txt). The original seven failures are in [the dense baseline](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-013--qwen3-5-dense-gguf-on-gb10/scripts/01-baseline.txt). The durable contract is in `crates/model/src/qwen35.rs`, with the CUDA upload and output kernels reached through `crates/cuda/src/qwen35.rs` and `crates/cuda/src/qsc_cuda.rs`.
