---
Title: Investigation diary
Ticket: GB10-007
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Identify the costs of verification and drafting on the GB10, reconstruct exact progress from traced guesses and measure real requests."
LastUpdated: 2026-12-13T20:46:49.844407476-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Measure the GPU graph and replay every proposal start

**Implementation under test** — 1d37473. A faster draft matters only when it saves time per visible token. I compared work per verification width, simulated counterfactual decisions and then measured two existing runtime choices.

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

**Assistant interpretation** — Find whether a scheduling change could close the public throughput gap.

**Inferred user intent** — Use measured limits to decide where to invest kernel development time.

### What I did

- Captured 113 completed verification graphs and 86,106 timestamped kernel nodes. Preserved compressed data after checking width counts against the application.
- Measured 1,081 possible proposal starts per precision and replayed decisions with immediate and future knowledge. Added three new prompts distinct from the published cases.
- Launched calibrated, raw-confidence and no-extension controls on the Spark. Verified all 27 outputs.

### Why

Accepted guesses divided by checked guesses can reward a very narrow width. The question is how many visible outputs are produced per millisecond.

### What worked

Graph widths matched the logged histogram. Both draft precisions preserved all 1,088 target IDs. The calibrated default had the lowest aggregate verification time among the three live policies.

### What didn't work

Raw confidence improved some individual rates and reduced rounds while increasing total verification time. Disabling suffix extensions made the mixture slower. The BF16 body did not reliably increase the number of accepted tokens enough to pay its extra cost.

### What I learned

Routed expert projections accounted for 23.23 of 41.40 ms per traced graph. Changing width can save some of that work. Even with advance knowledge, these fixed predictions and prices yielded only about 93 tokens/s for the original code and prose cases.

### What was tricky to build

The CUDA graph contains dependent launches with overlapping intervals. The accounting assigns each nanosecond to one launch or the gap category. Simulating policy choices requires proposals at positions skipped by the real decoder.

### What warrants a second pair of eyes

Review sample sizes for the widest graphs, the special last step, handling of censored acceptance prefixes and the distinction between simulated and live rates. The candidate oracle assumes knowledge no real decoder has.

### What should be done in the future

Retain the calibrated scheduler pending better evidence. Benchmark the projection separately in GB10-008 and retest width choices after changing any large fixed cost.

### Code review instructions

Start with W01–W04. Re-run scripts/02-nodes.py and 04-replay.py against the saved raw data. Review SpecCalibration, pick_calibrated_verify_width and the final suffix extension in runner.rs.

### Technical details

The Spark workload was serialized. The development profile built the same optimized CUDA modules. The uninstrumented release crossover is in GB10-005. Traced GPU spans exclude client time.

## Step 2: Publish the width costs and separate observations from simulations

I consolidated the GPU profile, the per-position trace and the negative policy tests into a standalone article. Each graph in the cost chart comes from the same timeline used in the numeric audit.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Teach how the adaptive policy is evaluated and where its predictions are approximate.

**Inferred user intent** — Make the measurements reproducible and preserve the evidence behind keeping the default.

### What I did

I generated a Matplotlib figure from all 113 measured spans, separated expert time from the remaining time and included the observed counts at each width. I checked the equations against `pick_calibrated_verify_width`, documented the extra fixed-width control in GB10-009 and linked the raw data.

### Why

The means can obscure the spread of a width and the fact that the extended widths only have a single sample each.

### What worked

The article passed Pandoc, link and browser diagram checks. Visual inspection confirmed that the actual GPU cost spread is readable.

### What didn't work

The first diagram was very wide at 2043 by 94. The vertical version measures 276 by 766. The default Matplotlib cache was unwritable, so the plot used a temporary library cache.

### What I learned

From two to eight rows the routed projections account for 18.746 of 20.856 additional milliseconds per graph.

### What was tricky to build

The ticket stores its plot in scripts. The vault stores it under `_assets`. I verified byte equality and normalized that one figure location when checking the bodies.

### What warrants a second pair of eyes

Review the treatment of overlapping intervals and the difference between a policy with future knowledge and an achievable implementation.

### What should be done in the future

Use the separate compact projection controls in GB10-008. Return to selection after quantifying the effect of the token history.

### Code review instructions

Run `python3 scripts/02-nodes.py`, `python3 scripts/04-replay.py` and `python3 scripts/06-figure.py`. Open `Projects/2026/12/13/PROJECT REPORT - GB10-007 - Choosing how many draft tokens to verify on DGX Spark.md` in go-go-parc.

### Technical details

Data checkpoint ce5e840. Vault commit `f10a4660a5e4f18f39709682da269eb4548e44c4` matched remote main after push. Two files were published.
