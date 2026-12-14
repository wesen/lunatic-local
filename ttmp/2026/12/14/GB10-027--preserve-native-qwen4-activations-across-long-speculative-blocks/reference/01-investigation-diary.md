---
Title: Investigation diary
Ticket: GB10-027
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "The first previously unequal output has the same seed but different target logits."
LastUpdated: 2026-12-14T00:07:35.215020218-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Find the first attention divergence and preserve the ordinary reduction

The first unequal sampled token occurred thousands of positions after the first unequal activation. I instrumented every committed row and isolated one boundary that changed how the GPU reduced the same keys. The production fix is in b575051.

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

**Assistant interpretation** — Establish whether sampled speculation can be compared to ordinary decoding across the published output length.

**Inferred user intent** — Keep both speed and token identity under review on long requests.

### What I did

I compared final BF16 activations row by row, replayed the failing block after identical prefill and inspected intermediate layer outputs. I forced the long path to use four partials as a control, then made verification respect the indexer budget and tested the corrected implementation in two long runs.

### Why

A new random number at an early rejection would also have changed the output. The GB10-026 dumps already established that the two paths used the same random variate with different hidden state. This test moves the comparison upstream.

### What worked

The very first failing row was at position 2,035. Both the forced reduction and the normal dense widths restored the first row. The final temporary run matched 8,191 of 8,191 hidden rows. Both production sampling modes matched 8,192 output IDs on their respective controls.

### What didn't work

The first hidden-state recorder overwrote the warmup rows. I restricted that analysis to the last complete request. The original token reader also required a MODE line missing from the row trace. I regenerated inputs using the retained GB10-024 run.

### What I learned

An unchanged top token does not establish equal logits. A different grouping of floating-point terms can cause a persistent difference in the attention output and subsequent state. The comparison at the same layer localizes that event.

### What was tricky to build

The existing graph cache includes width, context regime and output head. A transition can produce any smaller width. I used the existing uncaptured launch at irregular widths to avoid retaining many rarely used graphs.

### What warrants a second pair of eyes

Check proposals with just one dense row remaining. Review every use of the adjusted width, including host token copies, presence, random offsets, PLE and the accepted count. The batch path is outside this single-slot change.

### What should be done in the future

Verify the release sampling point, then test the proposer attention work against the same long fixtures. Follow the separate batch issue with its own histories.

### Code review instructions

Read verify_span, run_df2_round and the generate_stream call site, then compare 00-summary.txt, 01-summary.txt and 02-layer.txt. Use 03-summary.txt for within-file comparisons. The recorded head counts refer to actual model output decisions.

### Technical details

Spark GB10. Causal dense budget 2,048. Terminal partial block size 13 at position 2,035. Post-fix rates 187.591 / 54.973 without presence and 180.308 / 54.936 with presence. API comparison uses a separate clock.

## Step 2: Publish the Qwen4 attention boundary study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen4 attention boundary investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I mapped the output discrepancy to an earlier row and the exact QSA layer. I compared the unmodified, forced-partition and shortened-block results and documented the impact on graph caching.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-027 - Why Qwen4 verification must stop at the attention boundary.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `52eee4b26dff8e4a772a149fb6004a88068a0a44` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

The repeatable part of the investigation includes both the measurement method and the evidence against alternatives.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

The activation recorder is tied to this replay. The separate explicit-mode comparator supplies the end-to-end acceptance check.

### What should be done in the future

Investigate the same question with unequal context positions sharing one batched call in GB10-031.

### Code review instructions

Start with `analysis/01-first-divergent-layer-and-causal-state-in-the-gb10-qwen4-verifier.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 52eee4b26`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
