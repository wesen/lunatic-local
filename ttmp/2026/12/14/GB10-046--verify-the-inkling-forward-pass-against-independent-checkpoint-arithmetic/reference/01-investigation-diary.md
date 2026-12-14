---
Title: Investigation diary
Ticket: GB10-046
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Use the published checkpoint and explicit numerical operations to evaluate disagreements independently of either fast decoder."
LastUpdated: 2026-12-14T13:39:54.097241478-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Build a calculation independent of both serving engines

A disagreement between two greedy outputs does not identify a more faithful implementation. I set up a third calculation with a declared numerical contract and fixed histories. The calculation keeps the checkpoint’s actual quantized representation.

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
>
> what's the bench  / specs
>
> compared to OSTA
>
> what about the other models?
>
> why is cuda loader blocked?
>
> so it's actually just supporting qwen35?
>
> how much is ahead of us?
>
> what are current benchmarks against SOTA, and what's ahead of us?
>
> what's ahead of us?
>
> when do you think would you decide to stop?
>
> ok, continue
>
> ok where are we standing right now? bench wise / work wise?
>
> what's the current specs?
>
> give spencs rundown
>
> why do you think ninfer is so much faster?
>
> why does inkling not match? that seems like... maybe a problem (not sure?)
>
> also write a detailed analysis doc as a vault report about the ninfer architecture and how it works and how they are so fast.  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).
>
> which one is better, it's not necessarily vllm, right

**Assistant interpretation** — Check each runtime against the underlying arithmetic while keeping output quality a separate question.

**Inferred user intent** — Avoid tuning for token agreement with a comparison server by default.

### What I did

I inspected the published checkpoint, probed the installed Transformers implementation, inspected the native loader and both operator implementations and developed a teacher-forced PyTorch calculation. I tested synthetic layers locally before sending it to the Spark.

### Why

The simplest test is an independent Transformers forward. This image does not support the loop checkpoint. The existing Rust reference takes GGUF. I needed to avoid changing the input weights during the comparison.

### What worked

The pinned image parsed all 1,244 tensors. CPU tests covered both expert formats, both tap conventions, normalized mixing and five representative layer and pass combinations. The scheduled Spark job repeats the device probe.

### What didn't work

AutoConfig rejected the loop type. An early synthetic MXFP8 signal rounded to zero because of the test’s out-of-range mantissa. Encoding the intended value through the stored block exponent fixed the fixture.

### What I learned

The serialized weights, optional weight conversions and runtime activation quantization are three distinct sources of error. Comparing all BF16 options in the engine still leaves mixed-precision expert computation.

### What was tricky to build

Every core pass restarts from the prelude, reading its predecessor’s block bank. The KV convolution layout changes at global attention layers. Expert gate and up rows are interleaved. I verified each detail against two implementations.

### What warrants a second pair of eyes

Review the routing weight insertion point before mid-activation quantization, the controller norm and the suffix-independent row index at the first difference. Pay particular attention to the explicitly modeled rounding boundaries.

### What should be done in the future

Reduce all six histories, test the shared-prefix predictions, compare per-position distributions and use a layer trace for large residuals.

### Code review instructions

Read C01–C03. Run `python3 scripts/02-test.py` from this ticket, then inspect `scripts/02-math.py` in the order schedule, mix, layer, experts and evaluate.

### Technical details

The launcher uses the same offline image as the comparison with no serving runtime imports. Decode at most eight experts’ matrices per group to avoid a full 24-layer FP32 allocation.
