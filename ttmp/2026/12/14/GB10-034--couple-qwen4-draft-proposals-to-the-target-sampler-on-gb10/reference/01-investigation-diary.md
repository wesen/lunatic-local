---
Title: Investigation diary
Ticket: GB10-034
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Estimate how much of the sampled throughput gap comes from a greedy draft and test shared random draws while preserving target outputs."
LastUpdated: 2026-12-14T11:45:23.418186752-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Separate draft uncertainty from target sampling

I compared the candidate walk and the target sampler while the serialized jobs were queued. They use the same accepted prefix and different decision rules.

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

**Assistant interpretation** — Test whether matching more sampled positions can narrow the full public workload gap.

**Inferred user intent** — Find useful speed improvements without quietly redefining the requested generation.

### What I did

I registered a test on fixed public fixtures. I wrote a private build overlay for one consumer of the optional confidence output and an analysis that stops at the first changed predecessor.

### Why

Comparing only top-1 agreement cannot distinguish poor candidates from a high-confidence token that legitimately lost a random draw.

### What worked

The Rust overlay parsed and a small NumPy test confirmed the binary format. The offline analysis passed the deterministic and counterfactual examples.

### What didn't work

Replay cannot score a changed prefix from the original log. This excludes a simple simulation that chooses a different winner at every row.

### What I learned

The sampler increments the golden-ratio constant in the kernel as well as adding the output offset on the host. Position zero uses one increment.

### What was tricky to build

The first and last proposal must use the correct absolute output index. A position at the QSA boundary can have fewer valid rows. The reader reconstructs the exact emitted stream and verifies each accepted prefix.

### What warrants a second pair of eyes

Inspect the host allocation and step offsets. Ensure no other consumer can run against the diagnostic kernel. It is a Qwen4-only disposable build.

### What should be done in the future

Read the hardware traces and select the rule on the first seed only. Check the held-out seed before any speed claim.

### Code review instructions

Review `00-trace.py` against `q4_df2_selector_walk`. Then check `01-choices.py` functions `draw`, `check` and `effect` against the corresponding Rust and CUDA sources.

### Technical details

Trace bytes are never copied into production. The GPU stores 224 additional floats and the worker saves 1,024 bytes per round. Use a clean binary for release timing.
