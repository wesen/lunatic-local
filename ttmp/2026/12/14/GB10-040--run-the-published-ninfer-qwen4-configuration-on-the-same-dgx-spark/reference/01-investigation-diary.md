---
Title: Investigation diary
Ticket: GB10-040
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Distinguish the published result from a local replay under the same driver and operating conditions as lunatic-local."
LastUpdated: 2026-12-14T12:30:44.052133949-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Locate the historical Spark weights and stage a local NInfer build

The public GB10 campaign supplies endpoints and workload settings, but the compiler and device load differ. I set up a direct local control so that the hardware, driver and measurement program can be the same. I used the unmodified NInfer source from the published revision.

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

**Assistant interpretation** — Follow the published result to its primary sources and use a direct GB10 control wherever feasible.

**Inferred user intent** — Provide reproducible comparisons with the strongest relevant implementations, including evidence of any remaining differences.

### What I did

Reconciled the model-card tree with Hugging Face history, recorded the package inventory, staged a local development prefix and configured the original server-only release target. Queued the isolated build, data fetch and readiness experiment.

### Why

An independent same-hardware control tests whether the difference survives this driver and clock. Holding one workload constant is more informative than comparing isolated best cases.

### What worked

Two published data revisions differ by 1,284 bytes. The older file's model-card digest is available. All eight development modules resolved in scratch, and CMake selected SM 12.1a on CUDA 13.0.

### What didn't work

The base Spark lacked the development packages. Six of the installed runtimes had to be located via their versioned names along with the existing JPEG runtime. The latest archive does not match the benchmark-era checksum.

### What I learned

Vendored sources are ordinary trees pinned in the published Git commit. No submodule setup was necessary. The development toolkit in the report is newer than the minimum needed to configure.

### What was tricky to build

The archive contains several functions including an unused MTP head. Merely comparing the model name cannot identify the weights. Reusing the host FFmpeg libraries required keeping development symlink targets local to the new prefix.

### What warrants a second pair of eyes

Verify `dgx-spark-release`, archived file digest, context-pool sizing, zero prefix reuse and that one decode interval per request has been subtracted. Check that request and client clocks are reported independently.

### What should be done in the future

Follow compilation through server readiness. Test the fixed structured wave, then compare mixed phase costs and exact request hashes against GB10-022.

### Code review instructions

Read [N01 through N03](02-experiment-log-and-numerical-results.md) and [the pinned source probe](../scripts/01-source.py). Inspect [05-run.sh](../scripts/05-run.sh) for every deployment argument and the lifetime of its single loopback child.

### Technical details

Model SHA `e9a56be3…e1854d85`. NInfer `c64a4600f`. Staging under the remote ticket's `scripts/.external`. Workload from GB10-022 through the GB10-011 HTTP client. Separate temporary, non-installed dependencies.
