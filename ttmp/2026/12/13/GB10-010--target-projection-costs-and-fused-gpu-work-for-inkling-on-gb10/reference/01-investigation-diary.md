---
Title: Investigation diary
Ticket: GB10-010
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Identify the remaining costs of native target verification and measure a hardware-specific alternative against exact outputs."
LastUpdated: 2026-12-13T21:39:54.885060472-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Preserve the reduction order while grouping controller work

The standalone kernel improved considerably. In the real model, shrinking a small fraction of each verification graph barely changed the pooled stream median. I preserved the full integration procedure to make this a useful negative result.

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

**Assistant interpretation** — Bound the next Inkling opportunity, then test a genuinely different kernel strategy while moving to more families.

**Inferred user intent** — Base the decision to keep or revisit a kernel on visible progress, cost and correctness across workloads.

### What I did

- Applied the archived graph histogram to a traffic estimate and two grouped CUDA implementations.
- Reused the exact projection arithmetic from the current source and verified each final output array.
- Inserted one candidate into a disposable runner and measured the full native server in alternating launches.

### Why

Most of the dense weight reads were close to the measured streaming budget. The controller repeated scheduling and synchronization for each small group of outputs.

### What worked

Over 589,824 outputs in each precision, both new variants matched. The measured mean verification round fell by about 408 µs. The proposed path preserved all five direct and all 36 HTTP results.

### What didn't work

The earlier weight-once path changed one BF16 value. The four-tile candidate's 0.13 tokens/s median gain did not exceed the observed process spread. It remains an experiment.

### What I learned

The arithmetic-preserving groups halved the controller cost but the entire operation initially occupied 2.61% of the graph. The reduction per graph transferred well. The user-level benefit was much smaller.

### What was tricky to build

Fusing adjacent channels changes floating point summation unless every 16-channel partial is stored in exactly its original slot. Final-block detection also has to count the new number of blocks.

### What warrants a second pair of eyes

Review the memory ordering in `01-group.py`, the last-block normalization and the unchanged per-channel reduction tree. A complete product integration would need targeted sanitizer and more release repetitions.

### What should be done in the future

Return to this candidate when another target shows a higher controller fraction, or if profiling shows reduction and signaling overhead across many similar kernels.

### Code review instructions

Read K01–K04 and regenerate `03-summary.txt`. Compare the two launch pairs and the aggregate in `06-check.txt`. No production file should change for this ticket.

### Technical details

The script uses CUDA 13.0 on compute 12.1. The experimental binary was built from the same CUDA sources as the compact-head path with a development Rust profile. All tests target greedy single-stream inference.

## Step 2: Publish the controller grouping study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the controller grouping investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I documented the reduction boundaries, the synchronization, the weighted grid measurements and the alternating production-style timing test. The two- and four-tile variants stay reproducible in the ticket.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-010 - Reducing GPU controller time in Inkling and measuring the effect on generation.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `0726044dedb697975d9d54513c57d4a251a2e098` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

Measured round cost can improve even when the number of rounds increases and hides the benefit to the client.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check final block synchronization and the 589,824 values per precision. Compare the pooled change with the two original process medians.

### What should be done in the future

Retest when the model, width distribution or device makes controller cost significant.

### Code review instructions

Start with `analysis/01-optimizing-the-small-batch-cuda-verification-path-on-dgx-spark.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 0726044de`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
