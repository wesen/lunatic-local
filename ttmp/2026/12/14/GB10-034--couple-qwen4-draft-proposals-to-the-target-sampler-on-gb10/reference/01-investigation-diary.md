---
Title: Investigation diary
Ticket: GB10-034
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Estimate how much of the sampled throughput gap comes from a greedy draft and test shared random draws while preserving target outputs."
LastUpdated: 2026-12-14T11:45:23.418186752-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Separate draft uncertainty from target sampling

I compared the candidate walk and the target sampler while the serialized jobs were queued. They use the same accepted prefix and different decision rules.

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

**Assistant interpretation** — Test whether matching more sampled positions can narrow the full public workload gap.

**Inferred user intent** — Find useful speed improvements without quietly redefining the requested generation.

### What I did

I registered a test on fixed public fixtures. I wrote a private build overlay for one consumer of the optional confidence output and an analysis that stops at the first changed predecessor.

### Why

Comparing only top-1 agreement cannot distinguish poor candidates from a high-confidence token that legitimately lost a random draw.

### What worked

The Rust overlay parsed and a small NumPy test confirmed the binary format. The offline analysis passed the deterministic and counterfactual examples.

### What didn't work

Replay cannot score a changed prefix from the original log. This excludes a simple simulation that chooses a different winner at every row.

### What I learned

The sampler increments the golden-ratio constant in the kernel as well as adding the output offset on the host. Position zero uses one increment.

### What was tricky to build

The first and last proposal must use the correct absolute output index. A position at the QSA boundary can have fewer valid rows. The reader reconstructs the exact emitted stream and verifies each accepted prefix.

### What warrants a second pair of eyes

Inspect the host allocation and step offsets. Ensure no other consumer can run against the diagnostic kernel. It is a Qwen4-only disposable build.

### What should be done in the future

Read the hardware traces and select the rule on the first seed only. Check the held-out seed before any speed claim.

### Code review instructions

Review `00-trace.py` against `q4_df2_selector_walk`. Then check `01-choices.py` functions `draw`, `check` and `effect` against the corresponding Rust and CUDA sources.

### Technical details

Trace bytes are never copied into production. The GPU stores 224 additional floats and the worker saves 1,024 bytes per round. Use a clean binary for release timing.

## Step 2: Compare proposals on the same measured prefixes

The target sampler supplies a useful uniform random number for each output location. Sharing the draw with the proposal process failed to improve the pre-registered decision statistic.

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

**Assistant interpretation** — Measure a possible acceptance improvement without changing the stochastic target or benchmark.

**Inferred user intent** — Identify which part of NInfer's decoding strategy could actually transfer.

### What I did

I fetched the fit prefix, reduced it, then checked that it matched the complete recorder file. I saved all three binary trace files and the full policy grid. I checked the acceptance frontier and turned the score vectors over to GB10-041.

### Why

Once the selector takes a different branch its later logits can change. We can compare the first departure without fabricating a new trajectory.

### What worked

The log and three SHA-checked traces reconstructed 18,143 non-warmup rounds. Unmodified greedy selection led the conservative grid on both held-out partitions.

### What didn't work

The joint full penalty and temperature variant broke 358 good prefixes in the test group. It recovered only 225 rejections immediately. Further measurements are needed to learn the total cost after new rounds start.

### What I learned

At 2,969 of 14,355 comparable positions in test, the sampled target ID was absent from all sixteen saved candidates. Reordering cannot directly recover those events.

### What was tricky to build

Observed eligibility conditions on reaching a row with a correct preceding prefix. I reported those conditional counts separately from the service's proposed-token rate.

### What warrants a second pair of eyes

Audit presence membership, the zero-based generated index for the shared random draw and the first departure in each block.

### What should be done in the future

Measure the live fully coupled endpoint as a check of the conservative estimate. Keep it outside the production dispatcher unless a measured improvement survives ordinary output checks.

### Code review instructions

Run `python3 01-choices.py 00-record.txt` beside the compressed traces. Check the RANK and PRESPECIFIED lines against P03.

### Technical details

The raw capture includes warmups and UTF-8 data as integer IDs. The committed log removes only trailing blanks at the end of two group headers.

## Step 3: Implement and replay the coupled proposal independently of target sampling

The portable selector reproduces 49,722 offline draws and choices. This gives a checked implementation to evaluate in the live CUDA loop. It does not establish that the change helps throughput.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results
>
> ok, what is needed before we call this done?

**Assistant interpretation** — Separate whether an idea is implemented correctly from whether it improves a real workload.

**Inferred user intent** — Close the proposal experiment with a fair direct comparison and reusable negative evidence if it fails.

### What I did

Wrote an isolated source transform, a shared 16-way selector and a CPU test with the P03 trajectories. Parsed the generated sources and scheduled the same release comparison driver as GB10-041.

### Why

P03 counts only until the first changed conditional prediction. A live execution can observe everything that happens afterward.

### What worked

The SplitMix schedule and categorical selection both matched the fit and both holdouts. The same function runs in the temporary CUDA source.

### What didn't work

The offline comparison still favors top one. The trial implements a serial insertion sort for sixteen values, so extra selector time must be measured alongside useful work per round.

### What I learned

The next graph proposal sees staged presence values before CPU commit. It can recover exactly the consumed subset using the device count.

### What was tricky to build

The base position must represent the end of this prefill. Capturing the first request's literal seed would reuse it for subsequent graphs, so the test passes a stable address.

### What warrants a second pair of eyes

Check initial position arithmetic, rejected-suffix masking and tie ordering in [02-draw.cuh](../scripts/02-draw.cuh). Ensure equality is checked on delivered outputs, including stops.

### What should be done in the future

Compare progress per round, elapsed time and ordinary equality on the GB10. Do not change production for a regression.

### Code review instructions

Start with [02-check.py](../scripts/02-check.py) and inspect the transform in [02-candidate.py](../scripts/02-candidate.py). Verify that neither the target sampler nor its acceptance kernel changes.

### Technical details

Reference archive c5279e1, first seed for the offline reference, second seed for the held-out release comparison. CPU replay 14,626 + 14,355 + 20,741 matching choices.
