---
Title: Investigation diary
Ticket: GB10-049
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compare complete target distributions after GB10-048 using held-out text and independent checkpoint arithmetic."
LastUpdated: 2026-12-14T14:42:00.857321808-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Lock new inputs and implement comparable distribution measurements

I separated deployment precision from the correctness issue in GB10-048. The repaired configuration needs a check on text that played no role in the diagnosis. A test using conditional probabilities also detects differences which leave the winner unchanged.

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

**Assistant interpretation** — Use quality and inference measurements that do not privilege one server.

**Inferred user intent** — Distinguish better reproduction of a checkpoint from speed and answer accuracy.

### What I did

I registered the three windows and comparison before inference, built pre-fix and corrected CUDA probes with the same CLI, and reused the checkpoint arithmetic and server harnesses. I added a separate optimized timing build to avoid measuring file output.

### Why

A comparison against another server alone rewards agreement with that server. Full distributions also let us measure the size of a change when the two leading tokens are close.

### What worked

The data preparation and hashes reproduced. Both binaries built. Synthetic probability calculations and regrouping passed on the development machine and Spark.

### What didn't work

The server API supplies only selected token probabilities. A top-20 list can also sum to one when a large probability was rounded.

### What I learned

Preserving the same grouping for every implementation is necessary. Summing the omitted probabilities directly avoids cancellation on highly predictable rows.

### What was tricky to build

One 768-position result exceeds 614 MB. The scripts retain numerical summaries by row locally and use read-only mappings of the larger data under the ticket on the Spark.

### What warrants a second pair of eyes

Review the leading-token merge rule in `04-divergence.py` and ensure each conditional prediction uses the input preceding the scored label.

### What should be done in the future

Check every job status and digest, evaluate the factorial results, validate the graph path against the shared fixture, and measure optimized latency.

### Code review instructions

Start with P01 and `00-windows.py`. Compare the source identities in `02-build.txt` with GB10-048. Run the probability self-test without arguments.

### Technical details

**Control** — `cd83701^` kernel files. **Correction** — `cd83701`. The exact precision bits and GPU commands are in P02–P03.

## Step 2: Verify the scale repair on unseen histories and select a precision setting for timing

I recorded the full output of both arithmetic references and eighteen native configurations. The known operator repair transfers to all three independent windows. A vLLM server provides the same token histories with partial probability coverage.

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

**Assistant interpretation** — Measure conditional distributions and next-token decisions against a separate calculation.

**Inferred user intent** — Avoid a circular comparison and explain the remaining trade-off.

### What I did

I fixed the output volume ownership problem, captured all scores, checked digests and reran the reduction. I prepared timing of the default, mask 0 and mask 14. I also instrumented the vLLM worker on disposable source copies.

### Why

A near tie in top predictions leaves uncertainty about the remaining 200,057 values per row. Comparing a literal subset with a full KL would give a misleading ranking.

### What worked

All 32,256 paired scores passed alignment. Default full KL fell from 0.08588541 to 0.01502959. The precommitted single-omission rule chose 14 using both references.

### What didn't work

The first CPU user mapping did not permit writing to the designated output folder. The server's rounded probability sums reached one on 176 rows. I recorded both problems and the handling of each.

### What I learned

No one optional precision conversion dominates in every source and background configuration. A single error estimate is not a per-layer diagnosis.

### What was tricky to build

The external dictionaries include the label outside the top twenty on seven rows. The support and residual must be identical for every candidate. The score tables preserve each row.

### What warrants a second pair of eyes

Confirm that the row at 255 predicts the label at 256 and that mask 14 only disables dense input conversion. Inspect the new observers for any alteration of the returned tensors.

### What should be done in the future

Run all order permutations and verify the external distributions using the controls from P06.

### Code review instructions

Read P04–P06, then run 04-reduce.py. Compare observed arm hashes to 02-native.txt.gz and inspect 04-summary.txt before interpreting any ordering.

### Technical details

CUDA observations cover 12,291,563,520 bytes across twenty stored files including two independent calculations. The full condition log and byte hashes are committed.

## Step 3: Measure the fastest and most faithful native settings on identical inputs

I ran the exploratory timing after completing the full worker-logit comparison. This distinguishes an accurate calculation of a specified model from a favorable teacher loss or faster one-step throughput.

### Prompt Context

**User prompts (verbatim)**

> why does inkling not match? that seems like... maybe a problem (not sure?)
>
> which one is better, it's not necessarily vllm, right
>
> where are we at, and what's the current benchmarks / results

**Assistant interpretation** — Use the independent calculation as a stated reference and report the trade-off against both measured vLLM paths.

**Inferred user intent** — Select execution settings on the strength of measurements without assuming either engine is inherently better.

### What I did

I measured all six orders of 15,12,0, checked 13,824 graph predictions against exported scores, recomputed both panel summaries and rendered the paired speed and fidelity results.

### Why

The best native mean divergence came from jointly disabling two conversions. A single omission alone did not measure its cost.

### What worked

The final panel has 4,608 matched predictions per configuration. Mask 12 reached 34.432724 against 47.665742 steps/s for 15. This run confirms a 27.75% average paired cost on these inputs.

### What didn't work

The exploratory setting improved divergence at a clear latency cost. Its apparent ordering against vLLM on the last row depends on the numerical reference. The comparison cannot identify a general best engine.

### What I learned

The largest systematic discrepancy was the learned scale repair. The post-repair differences are smaller, depend on text type and involve multiple interacting conversions.

### What was tricky to build

An equal-weight mean of two rates is not the pooled rate for equal work. The chart uses a harmonic mean across panels for shared settings and keeps treatment comparisons within panels.

### What warrants a second pair of eyes

Confirm that every sampled history was matched across engines, that the denominators distinguish prefill from step clocks and that the post-selection condition is labeled.

### What should be done in the future

Preserve the default, reserve a fresh validation set before recommending any precision change and treat answer-level correctness as a separate outcome.

### Code review instructions

Start at P08 and P09. Run 05-reduce.py for 14 and 12, compare the measured winners against 02-native.txt.gz, and regenerate the figure from the summaries.

### Technical details

Full scores span 200,058 vocabulary entries per position. Each panel comprises six orders, three settings, three texts and 256 predictions. The scoring transcripts stay independent of the release latency measurement.

## Step 4: Publish the Inkling precision and throughput study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Inkling precision and throughput investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I connected the scale fix, source-specific divergence, sensitivity to arithmetic conventions and both graph timing experiments in one chapter.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-049 - How to measure Inkling precision and throughput on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `46db06eff25a631c9ed2cf0ef3cb6dcfea341ad0` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

A nearly identical top-choice count can accompany a different ordering of full divergence, single-label loss and speed.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check that the figure pools equal work, that each reported treatment uses its own paired default, and that versioned observations are distinguished from current serving throughput.

### What should be done in the future

Retain the timing and observer scripts for a new corpus and test downstream answer quality independently.

### Code review instructions

Start with `analysis/01-how-to-measure-the-inkling-distribution-and-choose-cuda-precision-on-a-dgx-spark.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 46db06eff`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report and its figure entered the vault commit.
