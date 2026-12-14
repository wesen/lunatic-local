---
Title: Investigation diary
Ticket: GB10-037
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Keep the caller's RNG seed when assigning a request to a CUDA slot, and distinguish seeded sampling from floating-point batch effects."
LastUpdated: 2026-12-14T12:06:44.536056869-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Preserve the caller's seed before touching sampler kernels

The live comparison between serial and simultaneous requests prompted an audit of the settings passed to CUDA, before making a numerical claim about any GPU kernel.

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

**Assistant interpretation** — Determine what part of the apparent batching difference comes from the scheduler.

**Inferred user intent** — Report reproducible sampling behavior and leave the numerical batch experiments interpretable.

### What I did

I inspected the HTTP parser and both Rust conversion sites. I replaced the duplicated conversions with the shared private `cuda_sample` function in `62c176a`. I tested the two admission expressions directly and prepared an instrumented HTTP replay.

### Why

The parser supplies a per-request seed. A second perturbation at scheduling time changes an explicit input, including on a multi-slot worker serving one sampled request.

### What worked

Two host tests passed. All 18 measured assignments now preserve the original seed. The three sampled identities and all fourteen requests were prepared in the dry run.

### What didn't work

The control did not preserve any tested seed. Two same-seed requests could appear to disagree even if their CUDA logits were identical.

### What I learned

A duplicate prompt can share model evaluation without sharing a sampling parameter. Existing workers already pass separate configurations for the followers.

### What was tricky to build

Sending the requests in a defined order is insufficient to establish which slot the server actually selected. The server must report both values at admission.

### What warrants a second pair of eyes

Review preservation of zero and wraparound inputs, and check the per-token progression on the active state. Neither greedy nor single-user sampling requires a new policy.

### What should be done in the future

Compare the admitted values and generated digests after the Spark jobs. If they diverge with unchanged seeds, record the first output difference and investigate batch arithmetic independently.

### Code review instructions

Use `git show 62c176a`, then the original and candidate expressions reproduced in `scripts/00-host.sh`. Inspect `01-run.sh` to confirm no tracing remains in production.

### Technical details

The old scheduler XORed slot-plus-one with a position-dependent constant and multiplied by a second constant using wrapping arithmetic. That transformation is absent in the shared conversion. The target's absolute-position generator remains intact.

## Step 2: Validate the admitted stream independently of output equality

The live test recorded the seed on both sides of admission in two CUDA engines, then checked duplicates and reversed combinations. I used a separate count for changes in batch size.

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

**Assistant interpretation** — Make each comparison reproducible and identify the conditions under which a result changes.

**Inferred user intent** — Avoid crediting a speed change to a different sampling stream.

### What I did

**Commit (code)** — `62c176a`. I replayed 56 requests through the two revisions, checked that simultaneous pairs were admitted together and reduced the answers under the original request hashes.

### Why

An output digest alone cannot distinguish a changed random number from a changed probability distribution.

### What worked

Every corrected seed reached CUDA unchanged. Four of four reverse-order checks passed for each engine. The duplicate pairs agreed for each.

### What didn't work

Three concurrent print sequences produced adjacent JSON values. The first reduction rejected them. I changed the parser to use complete values and retained the raw log. Qwen4's isolated response still differed from its two-row counterpart.

### What I learned

The admission contract is testable even if floating-point reductions differ with batch shape.

### What was tricky to build

The response that finishes first need not be the first admitted. I checked server order directly, comparing outcomes by request ID. I treated a duplicated request as its own comparison.

### What warrants a second pair of eyes

A precise claim about the remaining Qwen4 issue must compare logits on identical predecessor IDs. The present HTTP logs alone do not give them.

### What should be done in the future

Keep the batch shape work independent in GB10-031 and rerun the service test after a change to that arithmetic.

### Code review instructions

Run the S03 command. Inspect `01-run.sh` for the probe boundary and verify that `01-analyze.py` consumes all bytes of every adjacent object.

### Technical details

Four arms, nine waves, 14 requests, five paired waves and 11 repeats per arm. S03 records each denominator.

## Step 3: Publish the CUDA seed ownership study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the CUDA seed ownership investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I explained the initial seed, per-output advancement, slot and admission index, with all 56 requests and within-pair and across-width comparisons.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-037 - Who owns the random seed in a batched CUDA inference server.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `3d1683c965e76fc337cb5b7e83e465c1c9638298` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

The observed seed and the resulting text are independently measurable. Inkling's original equal outputs had hidden the seed perturbation.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the register at admission and compare both outputs under reversal before attributing any single-row discrepancy to the sampler.

### What should be done in the future

Carry Qwen4 width-sensitive work in GB10-031.

### Code review instructions

Start with `analysis/01-sample-ownership-and-scheduling-for-simultaneous-cuda-generation.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 3d1683c96`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
