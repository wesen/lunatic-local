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

## Step 2: Time both requests in a controlled release comparison

The release run makes it possible to distinguish time saved by reuse from differences between development and release builds.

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

**Assistant interpretation** — Retain both the overhead and the latency gain when bringing a model-specific result into a shared checklist.

**Inferred user intent** — Help future reviewers determine whether restoration is appropriate for their own workloads.

### What I did

I kept the single binary, model inputs, client, context and drafter fixed. I started fresh processes in off, on, on, off order. I reduced the raw JSON twice and checked the final strings and stop reasons separately from token throughput.

### Why

Four launches are the shortest balanced sequence containing both orders. A cache can shift cost to the initial request. Comparing only the second turn would overstate the effect on a complete conversation.

### What worked

The repeated request averaged 528.174 ms with the snapshot and 2,414.167 ms without it. Whole two-turn time fell from 4,828.433 to 3,008.248 ms. All 14 histories and response digests matched across the four launches.

### What didn't work

The two cold results varied by more than the average first-request difference. Two pairs cannot identify a small change in initial cost or single-request throughput.

### What I learned

The measured benefit is in avoiding repeated prompt processing. The short one-turn rates were effectively equal.

### What was tricky to build

I kept the case labels, turn index and exact token counts when comparing the logs, so that the identical canary question in two suites could be checked independently.

### What warrants a second pair of eyes

Review the first-event formula in GB10-011, the complete-string assertion in `04-compare.py` and all four output file digests. Confirm that the flag is set only in the two control arms.

### What should be done in the future

Publish the precise scope and include the state-selection rules in the reusable model checklist.

### Code review instructions

Review implementation `9243e64`, then reproduce I04 from `03-latency.sh` and `04-compare.py`. No additional server changes were required.

### Technical details

The fixed release binary hash begins `916fc251`. Each arm ran with 32,768 context positions, one slot and the 61,440-row Inco draft projection. The count of restored input tokens was always exactly 6,144 or zero as expected.

## Step 3: Publish the Inkling draft cache study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Inkling draft cache investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I documented the exact per-layer copies, attention windows, rollback boundaries, the strict state test, and a cache-on/off paired latency experiment.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-018 - Restoring the complete Inkling draft state for a second turn.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `e1abbda738afc83099c6c07b3ae5968b4b766022` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

The draft needs its own persistent ring history. The initial request now pays for a snapshot of 844.33 MiB, and cost recovery depends on how many tokens can be reused.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the ownership of the draft snapshot and verify the offset calculation for each layer. Repeat with different long documents before estimating a production hit rate.

### What should be done in the future

Profile multi-slot resident memory and the time spent making the initial snapshot before extending to concurrent requests.

### Code review instructions

Start with `analysis/01-recovering-target-and-draft-attention-history-for-long-inkling-conversations.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show e1abbda73`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
