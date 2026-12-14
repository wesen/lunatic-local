---
Title: Investigation diary
Ticket: GB10-041
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure whether current proposal confidence adds information beyond the recent number of accepted tokens on a single GB10."
LastUpdated: 2026-12-14T12:43:13.506424476-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Define a confidence experiment and make the existing speculative counters observable

Today the native Qwen4 path can select four positions solely because the previous rounds were difficult. It receives seven proposals before making that choice. I used measured graph spans to specify a direct test for how much information the current block adds.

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

**Assistant interpretation** — Measure the remaining single-user performance gap on the mixed workload.

**Inferred user intent** — Find further speed through useful committed tokens and accurate per-stage measurement.

### What I did

Compared the NInfer controller with the current single-sequence loop. Registered two signals and a refitted history control. Added the optional `INK_LOG_SPEC` report for the native Qwen4 path in `3ac1cd0df526f23b5020886a84bf35251897cfc9` and queued the ordinary, quiet and logged smoke tests in `gb41-diag`.

### Why

The service exposed client duration but the CUDA runner returned the aggregate counters only to its Rust caller. Sharing the existing reporting switch makes them accessible during the same HTTP experiment.

### What worked

Seven prompt categories with both graph widths gave 24.6492 versus 29.72104 ms. The [selector probe](../scripts/00-costs.txt) accepted tied scores as a group. The [counter probe](../scripts/01-host.txt) rejected a false drafted count.

### What didn't work

The existing history threshold cannot express disagreement between a difficult preceding block and a confident new one. The true additional value of the signal remains unknown until recording and replay.

### What I learned

Given measured cost, the extra graph work is worth paying when output grows by a factor larger than 1.205760836. The independent full generation still has to account for changed starting positions.

### What was tricky to build

The final graph may deliver only part of an accepted run before the sink says to stop. Counting raw acceptance as useful output at that boundary inflates throughput.

### What warrants a second pair of eyes

Review the labeled exit through common statistics, especially the distinction between a user stop and an ordinary tail near the capacity bound. Check frequency counts for all widths.

### What should be done in the future

Evaluate the registered decision against held-out traces before touching the live width choice. Verify every logged output against a request with logging disabled.

### Code review instructions

Read [D01 and D02](02-experiment-log-and-numerical-results.md) and `git show 3ac1cd0 -- crates/cuda/src/qwen4_runner.rs`. Recompute the cost from GB10-028 and check the [driver](../scripts/01-probe.sh).

### Technical details

CUDA host dispatch at `Qwen4Cuda::generate_stream`, selector `q4_df2_selector_walk`, optional confidence pointer in `Q4Df2SelectArgs`, GB10-034 candidate records, GB10-033 direct CLI instrumentation.

## Step 2: Measure confidence with the same driver as the held-out vocabulary test

Logging the current speculative path preserved every emitted ID in the short D04 check. A separate release experiment now asks whether the fitted rule saves time when it changes the next starting position.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results
>
> ok, what is needed before we call this done?

**Assistant interpretation** — Turn the confidence projection into an isolated trial with observed output, widths and wall time.

**Inferred user intent** — Use a clear acceptance criterion for another change to the Qwen4 verifier.

### What I did

Parsed both Rust files generated from the pinned archive, exercised the reporting code against actual D04 records and deliberately corrupted inputs, and staged four serialized Spark jobs.

### Why

The fitted estimator assumes the same starting points for both policies. Replaying the actual runner lets a short verification affect every later proposal and cache entry.

### What worked

The existing selector exports conditional probabilities and the existing mapped buffer abstraction makes them host-readable after ordinary synchronization. No new GPU operation or transfer is needed.

### What didn't work

A histogram from just one policy cannot quantify the cost of discarding a correct prefix. The fit deliberately omits extensions. The full trial retains them.

### What I learned

Placing the confidence rule after the extension decisions makes the two policies comparable on long structured sequences.

### What was tricky to build

An initial eager proposal and all later captured proposals must use the same fixed address. The graph must keep reading new values for every request.

### What warrants a second pair of eyes

Check the zero-based fourth position and review the histogram and output checks. Repeated runs use the same seed and fresh processes.

### What should be done in the future

Collect the held-out results. Require matched token IDs, stop tokens and seed positions before using throughput to decide the branch.

### Code review instructions

Review [02-candidate.py](../scripts/02-candidate.py), [03-panel.sh](../scripts/03-panel.sh) and [03-compare.py](../scripts/03-compare.py) in that order. D05 gives commands and the exact source reference.

### Technical details

Single GB10, one slot, no tensor parallelism. Product through position j estimates survival. Sum positions 4–7. Use width four below 1.6287029 and eight otherwise. Longer extensions retain priority.
