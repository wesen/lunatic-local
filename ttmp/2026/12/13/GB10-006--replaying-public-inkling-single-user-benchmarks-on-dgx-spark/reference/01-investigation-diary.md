---
Title: Investigation diary
Ticket: GB10-006
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Reproduce the single-user medians used in public GB10 reports and compare exact native output, including per-category variation."
LastUpdated: 2026-12-13T20:18:17.175682763-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Recover two public protocols and measure the native controls

I separated the three-prompt vLLM test from the 40-prompt TensorFold suite. I then measured the latter using the already verified native target. This entry reconstructs the 01:21–01:26 UTC runs from their original logs.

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

**Assistant interpretation** — Repeat comparable public tests and state the size and reliability of the gap.

**Inferred user intent** — Demonstrate an advantage that can be defended on the same machine and at the same output quality.

### What I did

- Pinned the second repository and checked the benchmark blob and SHA-256. Recovered prompt strings with Python AST nodes.
- Calculated the authors' three aggregate rates from the per-category tables.
- Started isolated single-user plain and DSpark servers from 1017fb0. Recorded 84 SSE streams, including four warmups. Independently verified the 80 scored records.

### Why

One test ends at the last payload, the other at the completion sentinel. One pools nine samples, the other gives each prompt category equal weight. Combining them would hide those differences.

### What worked

Plain and DSpark matched on every prompt, all 7773 tokens per arm. The native means were 47.35 and 88.2625 tokens/s. Published averages recomputed to their displayed precision.

### What didn't work

Our native zero-effort renderer preopens the final answer and generated no reasoning deltas. Public logs describe nonempty thought output in that configuration. A nominally identical HTTP request can produce a different workload.

### What I learned

Output lengths and the denominator change the result appreciably. DSpark reports a pooled median of 90.25 against a mean of category medians of 88.2625.

### What was tricky to build

Named document constants and concatenations occur in the prompt definitions. I read only the string expressions needed to reconstruct those prompts. The checker treats every per-response digest and prompt position as part of the evidence.

### What warrants a second pair of eyes

Check the terminal timestamp, the stop-token accounting and the reasoning annotations in both upstream clients. The test does not grade code or publish an external correctness score.

### What should be done in the future

Repeat with the explicit DFlash2 path. Determine whether a controlled template comparison changes the apparent performance gap.

### Code review instructions

Read C01–C02 and scripts/01-types.py, 02-types.sh and 03-summary.py. Recompute 03-summary.txt locally from the two saved streams. See GB10-004 for the separate nine-request checker.

### Technical details

UTC timestamps, 40 input digests, source revisions, category tables, executable hashes and raw event arrays are in the scripts directory. Inputs and public rates are pinned to the immutable revisions in C01.
