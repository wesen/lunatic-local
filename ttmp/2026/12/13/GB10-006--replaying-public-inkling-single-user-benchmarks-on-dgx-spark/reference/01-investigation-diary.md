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

## Step 2: Check the forty responses with DFlash2 and investigate the apparent lead

The third arm completed with the same 40 responses. The faster number also made it important to verify how much work a server actually performed given the same HTTP request.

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

**Assistant interpretation** — Compare whole responses and keep the scope of each comparison explicit.

**Inferred user intent** — Know which reported gains could survive a change in runtime.

### What I did

Ran the released Inco path against the pinned client, validated 40 individual response identities and computed both kinds of median. I retrieved the second project's versioned source tree to establish its actual clock. GB10-009 supplied an independent same-device reference.

### Why

Two rates near 106 tokens/s can describe very different amounts of work. I needed output length, effort, usage and finish metadata before deciding whether the public comparison was meaningful.

### What worked

All 40 identities, usage fields and finish reasons matched native plain. The category score increased from 47.35 through 88.2625 to 106.0875. Per-category results remain available.

### What didn't work

An apparent half-token lead over the 105.5 public result is too small and confounded. The same user text produced 7,773 tokens here and 23,684 under the local vLLM control.

### What I learned

Comparisons across engines require a check before generation as well as after it. Even a parameter called none has different consequences when the renderer inserts a short thought.

### What was tricky to build

Separating termination from reported tokens accounted for precisely 40 extra generated tokens. I kept verifier statistics separate from usage and used the original client's end clock.

### What warrants a second pair of eyes

Verify the rounding order and the separation between first-to-last deltas in the nine-stream protocol and first-to-DONE here. The projection experiment has a different source revision.

### What should be done in the future

Use GB10-009 for a matched input comparison. Keep this release arm unchanged as a baseline for GB10-008.

### Code review instructions

Start at `scripts/01-types.py` and `03-summary.py`, inspect a single C1 row, then recompute all three logs as in C03. Review `crates/serve/src/lib.rs::render_chat_inkling_effort`.

### Technical details

The full-head release is 1d37473. The public table and prompt set use 2fe0eb57429013c0ccb1c6535339ae61a9e44d9a. The second recipe uses 8a4ed98b6b6d8e493adb569640194b4a36c5c4a2.

## Step 3: Recompute the clocks and publish the benchmark study

Before publishing I changed only the timestamp rule and aggregation, holding all native responses fixed. That quantified how much the definition alone could move the reported rate.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Write a technically inspectable study with a reproducible calculation.

**Inferred user intent** — Preserve both the simple headline and the information needed to challenge it.

### What I did

Added `06-clock.py` and its output. I wrote a report on the two protocols, linked the source snapshots and controls, rendered the timing diagram and checked the article against the ticket. I staged one note and pushed go-go-parc.

### Why

Clock and weighting effects are easy to conflate when different experiments use both different clients and different prompt sets.

### What worked

Same launch, 106.0875 tokens/s by category, 90.726560 by summed decode intervals and 84.793134 over complete requests. Pandoc parsed the article, the diagram rendered and all linked local files and wiki targets resolved.

### What didn't work

Changing only the last timestamp increased the score by 0.125 tokens/s. It could not explain the larger spread between protocols.

### What I learned

The 40 native requests saved 9.35 seconds overall moving from DSpark to DFlash2. A user with that queue benefits from the difference in duration.

### What was tricky to build

Some final deltas are followed by an additional stop pass. Keeping the original nanosecond timestamps exposed it without rerunning the server.

### What warrants a second pair of eyes

Check the treatment of the first token, stop token and reasoning channel in the rate calculation. The cross-engine control used a disposable build.

### What should be done in the future

Use the GB10-009 trajectory study to separate output choice and proposal accuracy.

### Code review instructions

Open `${load('vp6')}` in the vault and follow the links to the calculator and original logs. Compare its article body with `${load('a6')}` here.

### Technical details

Timing evidence b01efbe. Vault commit `a036bf10c22fc8079657b495bab325c7f0c03ca3` matched remote main on verification. No unrelated vault files were staged.
