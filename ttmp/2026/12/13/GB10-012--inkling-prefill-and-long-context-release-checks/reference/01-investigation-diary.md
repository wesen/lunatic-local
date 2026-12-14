---
Title: Investigation diary
Ticket: GB10-012
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Verify the optimized release against long input, sliding-window and reset cases using the same device."
LastUpdated: 2026-12-13T21:52:48.355308446-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Correct prefill accounting and rebuild the visible conversation

I tested the same Inkling weights at two long prompt lengths. The first run exposed a reused chunk in the prefill test and a state mismatch in the synthetic follow-up. A separate real HTTP replay then exposed a missing optimization in long conversations.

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

**Assistant interpretation** — Recheck the optimized Inkling decoder at the context lengths users will actually reach, while building controls for the new models.

**Inferred user intent** — A reusable measurement needs to distinguish the work that a cache saves from the cost of running each token.

### What I did

I captured the original IDs and positions, compared repeated prefill with the prefix snapshot disabled, and changed the first token of each timed synthetic repetition. I replayed the visible history after a stop. I corrected the draft label and accounted for the assistant end-of-sampling marker and required context. I ran the native benchmark and the real two-turn client.

### Why

The old follow-up started after a device commit that could include tokens the user never saw. The server reconstructs each request. A benchmark should compare the same state in both modes.

### What worked

At 8,192 and 31,744, all three answer IDs and 128 follow-up IDs agreed in plain and DFlash2 modes. The measured follow-up rates were 106.90 and 94.29 tokens/s. Both real HTTP turns gave the intended codes.

### What didn't work

The initial run matched just 13 and 21 of the 128 follow-up IDs. The disabled cache control cut the apparent pp8192 rate almost in half. The first test command built Vulkan and failed to find glslc. The scoped command succeeded.

### What I learned

An accelerated steady-state decoder can still cost more for a very short answer and can be penalized heavily by reprocessing a previous turn.

### What was tricky to build

The accepted graph block is committed before the stop callback. Its physical position differs from the final visible message. I compared the visible IDs and then tested the position after replay.

### What warrants a second pair of eyes

Check the measured rate convention, the marker pair and the 127 additional consumed follow-up positions. Review `scripts/03-compare.py` alongside the raw trace.

### What should be done in the future

GB10-018 will reproduce the repeated-prompt latency difference, add a draft snapshot and test actual cache telemetry. Also review the delimiter behavior when a benchmark answer ends by length.

### Code review instructions

Read L01 through L04. Compare the old and revised `perf_inkling.rs`. Repeat `04-final.sh slim` and run `03-compare.py 04-final.txt`. Inspect the two HTTP traces and the GB10-011 reducer.

### Technical details

The 8,192-token standalone result was 3,256.22 tokens/s with a 4,096-token chunk. Both real answers were two completion tokens and the reverse call took 442.508 versus 2,463.764 ms.

## Step 2: Close the assistant message consistently after every stop

The benchmark now reconstructs the assistant turn with its canonical closing delimiters even if the model stops directly at the sampling marker or reaches the request limit.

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

**Assistant interpretation** — Review the benchmark transcript before relying on it for a model comparison.

**Inferred user intent** — Keep long-context measurements reproducible when revisiting Inkling after related work.

### What I did

I reused the stop predicate for selecting visible content and encoded the canonical marker pair once. I repeated the release checks and compared all captured ID and position lines with L03.

### Why

The first correction used the observed closing message ID. A different valid completion could otherwise leave the turn incomplete.

### What worked

The 8,192 and 31,744 follow-ups remained identical at all 128 positions. The standalone prefill repeat was 3,257.88 tokens/s.

### What didn't work

The model took the same stop on all four trials. These trials do not show a real-model example of the other two endings.

### What I learned

Exact repeated tokens can coexist with different adaptive verification work. The 31,744-token repeat measured 90.33 tokens/s.

### What was tricky to build

The callback returns the stopping token as part of the captured vector. Removing all stop IDs from the whole user history would be wrong. The filter runs only on the answer.

### What warrants a second pair of eyes

Compare the original and revised marker sequences to the assistant rendering in `crates/serve/src/lib.rs`.

### What should be done in the future

Keep the native prefix optimization separately measured in GB10-018.

### Code review instructions

Review L05, run `03-compare.py 06-final.txt` and compare ANSWER and FOLLOW lines with `04-final.txt`.

### Technical details

The previous benchmark is pinned in c1e77d6. No production model state or kernel changed here.

## Step 3: Publish the long-context measurement study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the long-context measurement investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I described how a reset can retain 4,096 evaluated input positions, reconstructed the visible assistant message at a callback stop, and included a procedure for checking new models. The study shows both short-answer latency and sustained generation.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-012 - Measuring Inkling prefill and long conversations on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `ee57fd01f90fbd38cf141d0340caa818b6328df7` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

Input identity and live state are separate measurements at a callback boundary.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the difference between the offset used to predict the first token and the device position at callback return. Compare L01 and L05 on the same retrieval setup.

### What should be done in the future

Use GB10-018 to inspect the missing state and benchmark repeated requests, including the cold overhead.

### Code review instructions

Start with `analysis/01-measuring-inkling-prefill-and-long-context-behavior-on-a-single-spark.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show ee57fd01f`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
