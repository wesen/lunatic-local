---
Title: Investigation diary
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
Summary: "Bring Qwen3.6-35B-A3B into the GB10 matrix. Check dense and routed Qwen paths independently using one device and the pinned model."
LastUpdated: 2026-12-13T22:15:45.542109886-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Recover the routed model contract and share expert execution with Flint

The architecture parser stopped before the first upload. A parallel check against the CPU configuration and an independent CUDA server established an implementation gap and supplied a benchmark.

### Prompt Context

**User prompts (verbatim)**

> how does this compare to internet benchmarks ?
>
> do you think we can beat them?
>
> how does that compare to lunaroute's advantage on other hardwares? are we making the project proud?
>
> (yet)?
>
> ok, thn go for it.
>
> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> how far are we currently? big picture
>
> what do you think makes the difference? is it just the test dataset?
>
> you can also just clone the repos in ~/code/others/llms
>
> how are things going?
>
> big picture, where are we?
>
> before we can do a PR, what would you do? other models? what's next?
>
> what about other models, if we do want to do broad feature coverage? do you think we're at diminishing returns for Inkling rn?
>
> ok, continue keeping regular vault reports, and make sure we document our work so that we can benefit from the knowledge gained down the road for more models (and potentially coming back to inkling as we work on other models and find some promising avenues). ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Test a routed model with the same attention stack as Qwen3.5 and preserve evidence of the missing path.

**Inferred user intent** — Retain the reasons behind the implementation so other model families can reuse it.

**Subsequent questions (verbatim)**

> why is cuda loader blocked?
>
> so it's actually just supporting qwen35?

### What I did

I counted tensors and active dimensions in the public GGUF. I ran the matching llama.cpp direct and HTTP measurements. I extracted the router scratch and execution sequence from Flint into the existing QSC module. I extended the residual combination kernel to evaluate the optional scalar gate on the normalized input.

### Why

The two real users of this path differ in how the shared expert contributes. The quantized expert dispatch and the grouping of token/expert pairs are common. A separate implementation would duplicate the delicate indexing of the sorted pairs.

### What worked

The first model inspection exposed the architecture check unambiguously. The independent server reproduced both long answers. The shared primitive and Flint regression suites passed all 14 tests after compilation was fixed.

### What didn't work

The initial Rust initializer omitted the fields now assigned during launch. The compiler reported E0063. I retained the diagnostic and source fingerprint. Default initialization is sufficient before the router writes its pointers.

### What I learned

Global quantization labels hide IQ3_S gate and up tensors, three Q6_K down tensors and 37 IQ4_XS down tensors. This matters for selecting kernels and estimating traffic.

### What was tricky to build

The shared sigmoid must be applied before adding weighted routed contributions. The current normalized input can be reused only after the gate reduction has finished in all eight warps.

### What warrants a second pair of eyes

Review the argument layout and compare `fl_moe_shexp_combine` in both TP modes. Check that the unweighted Flint path still multiplies by one. Compare the router limits with its fixed shared arrays.

### What should be done in the future

Wire in the Qwen parser, uploader and residual path. Compare teacher-forced logits before drawing any inference performance conclusion.

### Code review instructions

Use E01–E03 in the experiment log. Review `qsc_cuda.rs` and `flint.rs` together and match the C++ and Rust parameter declarations. Run `03-shared.sh moe`.

### Technical details

The reference HTTP median was 67.173134 tokens/s. All 14 shared tests passed with CUDA required. No physical multi-GPU performance claim follows from these tests.

## Step 2: Execute Qwen3.6 on the original 35B weights

The routed network now completes direct and HTTP inference on GB10. I kept the first failing comparison along with a stronger physical-layout check and isolated the remaining prefix and output-format issues.

### Prompt Context

**User prompts (verbatim)**

> how does this compare to internet benchmarks ?
>
> do you think we can beat them?
>
> how does that compare to lunaroute's advantage on other hardwares? are we making the project proud?
>
> (yet)?
>
> ok, thn go for it.
>
> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> how far are we currently? big picture
>
> what do you think makes the difference? is it just the test dataset?
>
> you can also just clone the repos in ~/code/others/llms
>
> how are things going?
>
> big picture, where are we?
>
> before we can do a PR, what would you do? other models? what's next?
>
> what about other models, if we do want to do broad feature coverage? do you think we're at diminishing returns for Inkling rn?
>
> ok, continue keeping regular vault reports, and make sure we document our work so that we can benefit from the knowledge gained down the road for more models (and potentially coming back to inkling as we work on other models and find some promising avenues). ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Extend coverage through a native CUDA implementation of the routed model.

**Inferred user intent** — Get a measured answer for a previously unsupported checkpoint with quantifiable fidelity.

### What I did

I reused the GGUF model configuration and the expert code from `84a2c47`. I implemented the upload, rank-local scratch and shared sigmoid gate. I enabled the server and benchmark selector, built the real sidecar and ran separate CPU, GPU and HTTP checks.

### Why

The dense runner already provides attention, recurrent state, normalization, decoding and the tokenizer. Each routed layer changes the feed-forward part of that contract.

### What worked

Batched and single-token inference worked, both layouts returned equal test logits and all four tests passed. The model found a specific string in 3,961 tokens and completed the long chat.

### What didn't work

One initially generated model changed its sixth decision after simulated sharding. Holding inputs constant explained the small margin. The 1,043-token cache hit reproduced only ten of sixteen IDs and one response contained an extra closing tag.

### What I learned

A layout test must preserve parameter values across layouts. High logit cosine alone cannot determine the winning token.

### What was tricky to build

The router must read the same normalized activations as the shared expert. The FP32 shared down values fit the attention buffer after its last read, and the expert sum feeds the existing residual operation.

### What warrants a second pair of eyes

Review `DevQ35Routed::upload` dimensions, Q8 shard alignment, per-expert fused ordering, the `d_qkv` lifetime and partial reductions. Real two-card behavior remains unmeasured.

### What should be done in the future

Compare release performance, correct the cache behavior under GB10-021 and determine whether the stray reasoning marker comes from rendering, sampling or model output.

### Code review instructions

Review E04–E06 and compare `05-fixture.rs` with the tracked test. Then use `04-build.sh`, `05-parity.sh` and `06-model.sh` on the Spark. Inspect the canary text in `09-summary.txt`.

### Technical details

An optional CUDA feature dependency selects the existing model config. A rank handles every router choice and a slice of the intermediate columns. The dev benchmark used 8,192 positions, a single slot and no draft.
