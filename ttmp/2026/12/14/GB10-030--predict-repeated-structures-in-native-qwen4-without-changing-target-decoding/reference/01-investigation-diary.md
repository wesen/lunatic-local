---
Title: Investigation diary
Ticket: GB10-030
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure whether the native Qwen4 suffix table can exploit repeated spans with predictable differences while preserving independent verification of every token."
LastUpdated: 2026-12-14T00:44:14.32393895-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Use committed history to propose regular token sequences

The CUDA trace showed that an additional committed token per step could be more valuable than a small expert-kernel improvement. I evaluated a history predictor on ordinary target IDs before changing the runner. The experiment changes proposals only and checks every output with the original target.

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

**Assistant interpretation** — Find a transferable improvement on the most comparable published workload and show how much of the gain persists elsewhere.

**Inferred user intent** — Separate architecture-level progress from effects peculiar to a prompt or a measurement clock.

### What I did

I pinned the 8,192-token reference, produced shorter and mixed controls, replayed proposal alternatives at fixed recorded anchors, then built the selected variant and ran ordinary target comparisons, two CPU tests, six CLI parity cases and a four-trial ABBA comparison. I committed the engine change in `d57cf0b`.

### Why

Many recent positions agree exactly while a few fields change. The existing history lookup needs an exact suffix match and preserves all learned proposals. The extension can sometimes do better by using agreement between previous aligned rows.

### What worked

The 32-token, 24-match policy with replacement only on stable first-block fields gave +971 positions in the calibration replay. Live 8,192-token decoding required 637 rounds rather than 939, with all IDs equal. The paired short JSONL measurement increased by 38.873%.

### What didn't work

Copying the entire prior record at selected periods lost 527 positions in the fixed-anchor test. The six non-JSONL cases together moved just +0.282%, with opposite signs by pair. One missing script interrupted staging before the production client check. I restored it from GB10-024 and repeated successfully.

### What I learned

The first seven proposals always have a learned estimate. Changing them needs stronger evidence than filling the remaining eight positions. Token ID arithmetic only proposes a hypothesis, with no semantic guarantee.

### What was tricky to build

Both the pinned buffer and the per-layer embedding input must describe the same row, even when the attention budget reduces a wide proposal to eight or fewer rows. The history includes the anchor. A new request clears it.

### What warrants a second pair of eyes

Inspect the bounded search on irregular long outputs, the three-period indexing at the shortest history and the use of the original sampler after disagreement. The calibration trace and the longer continuation share a prompt.

### What should be done in the future

Complete the independent HTTP trial against the preceding release. Use the full corpus to determine what can be claimed outside repetitive output.

### Code review instructions

Read `git show d57cf0b`. Run `python3 02-replay.py`, `python3 03-combine.py`, `python3 03-tail.py` and `python3 05-compare.py 05-paired.txt`. Compare all reported IDs with C01.

### Technical details

The prefix scoring model includes the matching anchor as the accounting equivalent of the target's final token. Prospective results must use live elapsed time. All six CLI controls and four mixed trials passed.

## Step 2: Interleave the release servers and audit response quality

The isolated speed improvement survived the native HTTP server. Four full 8,192-token completions had the same digest. The fixture is useful for measuring arithmetic repetition but the model fails some of the requested constraints.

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

**Assistant interpretation** — Test the gain in production settings and establish what the published comparison can support.

**Inferred user intent** — Provide an externally meaningful rate with answer and workload caveats.

### What I did

I ran the preceding release and the pre-test snapshot of `d57cf0b` in ABBA order. I checked the recorded file manifest against Git, required equal requests and answers, computed decode rate from the measured wave and parsed every output line independently.

### Why

Kernel timings and fixed-position replay do not include all service costs. A benchmark cap also does not guarantee that the model completed the requested task.

### What worked

The paired service medians were 225.940908 and 323.903959 decode tokens/s. CPU utilization was within 5.440–5.480% on the host. The local result exceeds the public whole-wave reference of 250.336186 by 29.3876%.

### What didn't work

The cap cut off record 131. The acceptance progression reset at row 91, and 22 instead of 26 complete rows carried the warning status. Both builds exhibit the same errors.

### What I learned

The candidate can win on a favorable fixture with no measurable general win in the other six cases. Correct speculation and correct user-facing answers are independent tests.

### What was tricky to build

The release build started before I added the two CPU-only tests. `06-release.py` reconstructs the exact runner from the committed file, matches the SHA-256 in the production manifest and checks its pre-test Git blob.

### What warrants a second pair of eyes

Review the denominator 8,191, the timing boundaries, the independently published server configuration and the two-trial sample size per build.

### What should be done in the future

Measure the full 75-request workload in GB10-022. Revisit the policy if the non-repetitive controls exhibit a reproducible regression.

### Code review instructions

Run `06-release.py`, GB10-029's `06-analyze.py` and `06-audit.py` as specified in C06–07. Verify that the original service and the predictor each contribute the same response twice.

### Technical details

The four observations took 36.298822887, 25.292014959, 25.284706597 and 36.206977155 seconds. The relative gain over the previous kernel is 43.3578%.

## Step 3: Publish the periodic proposal study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the periodic proposal investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I wrote a step-by-step explanation of fixed-anchor scoring, live verification and the HTTP timing boundary, including the failed quality checks. I plotted the paired per-prompt changes and the public single-request comparison.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-030 - Predicting repeated records during Qwen4 decoding on a single DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `b51c7f1f3fced25220ce17ddd015752570736d45` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

The repeatable part of the investigation includes both the measurement method and the evidence against alternatives.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the proposed 24 matches against the fixed-trace ablations. The paired tests validate the repetitive workload. The six other prompts did not demonstrate a material pooled improvement.

### What should be done in the future

Retain the fixture-specific result alongside the 75-request corpus in GB10-022. Carry the same ordinary-target controls into any future policy.

### Code review instructions

Start with `analysis/01-speculative-continuations-for-repeated-records-with-changing-fields.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show b51c7f1f3`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report and its figure entered the vault commit.
