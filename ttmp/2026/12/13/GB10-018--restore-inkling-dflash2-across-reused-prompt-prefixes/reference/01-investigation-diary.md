---
Title: Investigation diary
Ticket: GB10-018
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Reduce repeated long-prompt cost without changing the native draft or accepted tokens."
LastUpdated: 2026-12-13T22:28:32.984140761-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Complete the Inkling prefix snapshot and expose the hit length

The larger model study exposed a missing state region. I returned to Inkling to test that case before interpreting the follow-up timing.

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

**Assistant interpretation** — Revisit a concrete multi-turn gap in the Inkling implementation and retain the procedures other models can reuse.

**Inferred user intent** — Measure the state that changed and check the user-visible turn against an independent reconstruction.

### What I did

I traced the plain and drafted paths through `reset`, `prefill`, `generate_stream` and `eval_logits`. I added an iterator over saved regions, used it in both directions on the same CUDA stream, and added counters to the existing return path. I extended the checked-in toy regression and retained a private full-model test with the ticket.

### Why

The sliding keys and values are overwritten by subsequent tokens. Reusing the target prefix without restoring those rings changes later proposals even if a greedy verifier still produces the right output.

### What worked

The final development test matched all 41,943,040 draft bytes, output IDs, positions and counters in three comparisons. The real HTTP follow-up returned 712584 with a hit of 6,144 IDs. The twelve checks passed twice.

### What didn't work

The previous 2,463.764 ms and the new 506.182 ms are from different builds. I queued a same-build control with both orders before estimating the effect.

### What I learned

A hit counter has to be captured before the cursor advances. The eligibility rule must still reject a target-only snapshot for a speculative turn.

### What was tricky to build

The target arena is independent of the draft allocations. The iterator borrows only draft buffers and copies the already-resolved address and length for the arena. A single lazy host allocation covers every region in a fixed order.

### What warrants a second pair of eyes

Check the direction of each asynchronous copy and the eligibility flags when a sampled or logits-only request is followed by speculative generation. Verify the memory budget under the largest configured context.

### What should be done in the future

Re-run the HTTP study in both orders with identical release binaries, then record overhead on the first request and latency of the next.

### Code review instructions

Inspect `crates/cuda/src/runner.rs` and `crates/cuda/tests/mtp_spec.rs`. Use I01–I03, then compare the three `RINGS` lines and the `CACHE` information in each HTTP reply.

### Technical details

The runner used 885,342,208 bytes for the snapshot, allocated only on a long prompt with Inco. `INK_NO_PREFIX_CACHE=1` retains a direct way to disable it. A source reconstruction probe verified the original development digest.
