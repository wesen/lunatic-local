---
Title: Investigation diary
Ticket: GB10-026
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Establish whether the 5684th token differs due to logits, randomness or sampling filters."
LastUpdated: 2026-12-14T00:01:59.960191184-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Separate changing logits from incorrect candidate selection

The first sampled mismatch had two plausible causes. Capturing the inputs to the sampler ruled out a random-seed mismatch for the observed token. Synthetic rows then exposed a second, independent defect in the sampler. I committed the ranking fix in d439739 and a measured refinement in c0c10d9.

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

**Assistant interpretation** — Require agreement with ordinary seeded decoding while tuning the GPU path.

**Inferred user intent** — Verify that a high speed does not come from a change in the output distribution on the public settings.

### What I did

I saved both BF16 head inputs, the two score arrays and the effective sampling arguments. I reconstructed the ordinary and speculative draws in Python, then exercised synthetic maxima, crowded bins and ties. I measured each implementation with CUDA events and ran three Compute Sanitizer tools on a test spanning both refinement paths.

### Why

If the incoming logits disagree, correcting the sampler alone cannot restore complete history equivalence. Dense and tied score distributions can still reveal bugs invisible on one particular model trace.

### What worked

The independent draw calculation returned the observed 15 and 24. The new kernel chooses 248319 in the broad synthetic top-two case, where the old implementation returned 1. The final median for 16 top-20 rows improved from 155.974 to 90.009 µs. The five-row regression passed without reported sanitizer errors or hazards.

### What didn't work

The first corrected implementation slowed the measured broad-distribution case to 724.676 µs. Measuring the candidate counts led to a bounded index list that reduced it to 135.650 µs. The full-vocabulary fallback still has to scan large sets of ties.

### What I learned

The block argmax result and the first value in its shared scratch have different meanings. Publishing the true maximum is necessary before using it for exponentiation and min-p filtering.

### What was tricky to build

An approximate lower bound can safely prune candidates when it is no larger than the real kth score. The remaining tie rule must also be deterministic. An ID suffix makes the key unique and lets radix refinement terminate.

### What warrants a second pair of eyes

Review the remaining 256-candidate sampler contract for k=0 or k>256. Also inspect normalization of signed zero and both paths for more than 256 survivors. The public workload uses k=20.

### What should be done in the future

Use the long regression in GB10-027 and the optimized drafter in GB10-029 to repeat token parity. Keep the full probability-tail question separate from the top-20 comparison.

### Code review instructions

Compare d439739 and c0c10d9 in inkling2_mtp.cu and qwen4_kernels.rs. Run 00-compare.py, 04-count.py and 05-sanitize.sh as documented. Read 03-before.txt through 04-faster.txt before drawing conclusions about the timing change.

### Technical details

Public inputs only. R01 records seed 12929778519495673272 and variate 0.7772482633590698. R03 uses nine groups of 32 launches, each with the stated width. No Nsight profiling during these event tests.
