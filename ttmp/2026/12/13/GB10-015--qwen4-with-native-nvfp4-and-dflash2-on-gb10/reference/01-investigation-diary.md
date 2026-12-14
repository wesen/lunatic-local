---
Title: Investigation diary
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
Summary: "Verify the shared DFlash2 implementation against its original CUDA model family. Measure prompt, generation, acceptance and exactness independently."
LastUpdated: 2026-12-13T22:09:27.903373426-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Test the native Qwen4 checkpoint before quoting throughput

The native loader and draft both worked on the GB10. Two of three default greedy comparisons matched. I stopped the timing loop at the failing assertion and ran a precision matrix.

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

**Assistant interpretation** — Use the project's current Qwen4 path with its own speculative driver and retain the exactness checks when porting it.

**Inferred user intent** — Investigate differences that may transfer back to the Inkling proposer or verifier.

### What I did

I validated the staged safetensors files and used the CUDA tool with an explicit drafter. I compared the native target with and without conversion of dense weights and changed KV storage independently.

### Why

The project has distinct GGUF and safetensors paths. The native test directly covers the shared CUDA proposer under a different target graph.

### What worked

The model opened on SM121a. Disabling FP8 weight conversion matched all three responses with both cache settings.

### What didn't work

The GGUF memory estimator could not open the directory. Repeating the FP8 default gave 2/3 exact and disabling FP8 KV alone gave 1/3.

### What I learned

A precision change can change the target itself. Exactness must be evaluated against plain execution using the same settings, and three cases are too few to select a general policy.

### What was tricky to build

The prompt comparison and timing loops share an executable. I preserved its original early failure and used a second independent script to keep the remaining controls.

### What warrants a second pair of eyes

Check `CudaOpts::disable_fp8_weights` and inspect the full mismatch text. Plain rate about halved in the BF16 configurations. Device-wide occupied memory includes other resident pages.

### What should be done in the future

Use GB10-020 to isolate hyper-connection, output and attention paths, then return to the full HTTP study.

### Code review instructions

Inspect Q01 and Q02, verify the child exit codes in `01-controls.txt`, then read the parity block of `crates/cli/src/bin/perf_qwen4_cuda.rs`.

### Technical details

The two visible answer continuations differ immediately after the first sentence. The launch parameters were ctx 32768 and chunk 2048 on one GB10.
