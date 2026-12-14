---
Title: Investigation diary
Ticket: GB10-042
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure long reasoning work at growing context with a fixed AIME request, then choose an optimization using observed cost and acceptance."
LastUpdated: 2026-12-14T12:55:18.800835266-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Measure round progress inside a complete long response

I chose a real long problem using the measured share of total time in GB10-022. The direct runner and the public comparison have different purposes, so they retain separate timing definitions.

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

**Assistant interpretation** — Spend effort where a change can materially improve the measured GB10 workload.

**Inferred user intent** — Quantify whether an optimization can approach the reported single-Spark rate without changing delivered output.

### What I did

Prepared an isolated timeline in generate_stream, a short driver-capture check, a late-window replay and a reducer sharing the existing response parser. Queued them in tmux.

### Why

The earlier JSONL trace emphasizes recurring structure and short context. The slow public math requests dominate elapsed time. A late profile needs the same state as a naturally generated sequence.

### What worked

The local parser accepted the modified runner. Both stop and cap examples reconciled exactly. The Spark toolchain reports the required capture mode and driver symbols.

### What didn't work

I could not use a local cudarc source glob to verify the driver API. The installed Spark crate exposed both the symbol and the dynamic call. Launch-time capture remains a separate test.

### What I learned

A single generated token must be counted differently from a proposed token that survives verification but lies beyond the response cap.

### What was tricky to build

Separating kernel timing from buffered trace output. The enclosing wall time includes the prints. The verifier clock stops before them.

### What warrants a second pair of eyes

Check the capture probe, the generated seed, the 305-token input and the equality of the output sequences before drawing a conclusion about kernel time.

### What should be done in the future

Compare width, acceptance and round cost by position. Test an intervention with the largest plausible end-to-end benefit.

### Code review instructions

Review scripts/01-instrument.py, the shell assertion for the minimal GPU probe, and the validation routine in scripts/02-timeline.py. R01–R03 give exact commands.

### Technical details

The profile window spans a single 2,048-token history at the end of the 65,536-token public cap. The unprofiled pass provides the primary timing.

## Step 2: Trace every round of a 65,536-token answer and freeze an intervention

The measured loop delivered 92.755553 intervals/s. A longer context raised the final cost per round compared with the middle window. More accepted proposals raised the observed rate nonetheless. I selected an intervention that can preserve every measured position.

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

**Assistant interpretation** — Put the final long-context comparison on a reproducible, matched trajectory.

**Inferred user intent** — Know which kernel expense is removable, and identify speed differences caused by the generated continuation.

### What I did

Recorded the original unprofiled response and reduced its positions, counters and timers. Copied only the two-file GB10-039 selection delta onto an archived copy for a dry run. Staged two orders and a separate profiler capture.

### Why

The primary workload contains trajectories much longer than the short kernel probes. A clean single-change comparison needs the same input, output, width decisions and reduction order.

### What worked

All 21,665 rounds reconcile including irregular boundary widths and the four unused positions. Reusing the earlier charge function reproduced 566 reference graphs byte for byte in its original report.

### What didn't work

The development process includes extra output logging and initial graph capture. Neither this total nor the width-conditional rates are release HTTP results. A single cold control could confound an A/B test.

### What I learned

Observed output rate depends on both the time per round and useful positions delivered by that round. These factors can move in opposite directions.

### What was tricky to build

Restoring the two generated files after nested instrumentation requires the inner builder to restore its baseline first. The outer experiment retains the two binaries after source restoration.

### What warrants a second pair of eyes

Inspect the four surplus positions, near-boundary rows and whether absolute query positions include all 305 prompt tokens. Review the offline indexer-only patch.

### What should be done in the future

Join the profiled late-window kernels to CPU round records and compare the paired control and candidate before estimating a workload benefit.

### Code review instructions

Review [02-timeline.py](../scripts/02-timeline.py), [03-paired.sh](../scripts/03-paired.sh), [04-compare.py](../scripts/04-compare.py) and [04-profile.py](../scripts/04-profile.py). See R05–R06 for source identity.

### Technical details

Probe SHA-256 a61b11f00273d03c4679fe4662b4b16e2d79ba991f194cee463c62c35ba31736. Graph recording selects the last 2,048 output positions. The loop clock ends before writing the timeline.
