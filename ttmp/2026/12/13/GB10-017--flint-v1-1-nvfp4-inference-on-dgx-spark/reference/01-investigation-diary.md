---
Title: Investigation diary
Ticket: GB10-017
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Verify Flint inference on one GB10 and preserve a regression baseline for shared expert kernels."
LastUpdated: 2026-12-13T22:26:04.828931354-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Separate model generation, response parsing and numerical comparisons

The same public Flint checkpoint exercised a very different path from native Qwen4. The existing CUDA loader ran immediately. Two tests that reported success concealed mismatches, so I retained their exact outputs and added a stricter analysis.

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

**Assistant interpretation** — Expand the Spark study to Flint and check whether its routed kernels and API preserve observable behavior.

**Inferred user intent** — Measure a distinct model family and carry forward verification techniques that also help Qwen.

### What I did

I ran direct generation, grouped and stepped checks, a prefix restore and a retrieval. I compared local and llama.cpp service traces and repeated the document tasks with a 1,024-token budget. I retroactively tied the saved UTC timestamps to F01–04 and added a full-output checker and aligned-logit probe.

### Why

Counting the presence of the target digits inside an unfinished response can incorrectly mark retrieval successful. Autoregressive comparisons can also overcount numerical disagreements once an early ID changes.

### What worked

Native generation reached a median 115.926923 tokens/s across nine short streams. Cached and cold direct outputs matched in the prefix test. With sufficient space all three extracted answers matched on both engines.

### What didn't work

The original grouped comparison returned 9/16. Flint included reasoning in the content field. The 32-output document response never closed its reasoning segment.

### What I learned

The role of the tokenizer, stop delimiters and server response channels must be checked independently of the CUDA kernels.

### What was tricky to build

The historical helper echoed a success flag based on an overly broad predicate. I kept it in the trace, then recomputed stricter outcomes by requiring a complete stop and literal text.

### What warrants a second pair of eyes

Review the conditional attention dispatch, the alignment between raw and generated IDs and whether a completed reasoning segment belongs in the visible assistant history.

### What should be done in the future

Compare the forced logits after a common continuation and add a separate ticket for the HTTP reasoning field.

### Code review instructions

Read F01–06, compare `00-baseline.txt` with `04-outcomes.txt` and inspect `perf_flint.rs`, `flint.rs` and `flint_ops.cu`.

### Technical details

The fixed 16-token continuation follows the existing harness. The timed HTTP generation cap is 128. The separate completeness check uses the agent guide's 1,024-token budget.
