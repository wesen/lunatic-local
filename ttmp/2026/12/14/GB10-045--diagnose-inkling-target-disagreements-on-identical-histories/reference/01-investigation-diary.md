---
Title: Investigation diary
Ticket: GB10-045
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Check how often and why Inkling targets differ when both engines consume precisely the same tokens."
LastUpdated: 2026-12-14T13:32:36.678949965-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Measure the first disagreement on a fixed history

The 39 unequal longer responses justify a target check. We have already proved that matching our own unrestricted greedy path cannot by itself identify a reference implementation.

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

**Assistant interpretation** — Compare target scores and numerical options before deciding whether the discrepancy is benign.

**Inferred user intent** — Protect answer correctness without treating vLLM as an authority or dismissing large gaps.

### What I did

I rebuilt the three shorter forced histories and verified the 433/480 count. The Spark ran the same score collector on both historical paths, with the draft taps present and absent, and across all combinations of four optional precision changes. The vLLM controls are queued separately.

### Why

A difference in a single greedy decision can change the rest of an answer. Replacing the chosen predecessor with the archived predecessor at each step makes the next prediction comparable.

### What worked

Mask 15 reproduced all 480 native predictions and the same external disagreement set. Disabling the four conversions removed only one disagreement in aggregate. The evidence includes scores for every position after the initial prefill.

### What didn't work

Turning off the conversions does not produce an unquantized reference. The checkpoint itself contains packed expert weights. The generic secondary-tree staging guard also rejected the primary clone, so I used its existing primary-tree workflow.

### What I learned

The first code disagreement has local odds above 17 to one. The math disagreement is much closer, around 1.14 to one. One blanket explanation would be misleading.

### What was tricky to build

The first token comes from prefill, where this API returns the ID only. I retained its prediction and counted only the remaining 477 positions for likelihood or margin calculations.

### What warrants a second pair of eyes

Review that the prior prediction is associated with the forced history, especially at and after the first divergence. Check the option bits in `01-build.sh` against the native loader.

### What should be done in the future

Inspect the independent unassisted vLLM scores. Compare a distinct arithmetic reference in GB10-046 and explicit answer checks in GB10-047.

### Code review instructions

Run `python3 00-fixture.py` and `python3 03-native.py 01-factors.txt.gz` from scripts. Check the native rank table, mask 0 and 15, and both sources in the CONTROL comparison.

### Technical details

GB10 at 32,768 capacity, 4,096 chunk, TP 1, 53/54/44 prompt tokens and 160 output tokens per case. Logs preserve four scores and two leading IDs without the overhead of exporting full per-token vocabularies to disk.

## Step 2: Repeat the control with and without the independent drafter

I held the raw IDs and service flags fixed while switching vLLM’s draft configuration. This provides a control for how much its own verifier can change a greedy continuation.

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

**Assistant interpretation** — Test the premise that a single other engine's output is the reference.

**Inferred user intent** — Distinguish arithmetic compatibility and answer quality before making an optimization decision.

### What I did

I reused the pinned offline container, validated the raw completion prompt and response IDs, ran a matched log-probability control and recorded full prompt scores on both archives. I wrote the contrast program and kept the logs in the ticket.

### Why

The first archived vLLM comparison used an active drafter. Replicating it first makes the change in numerical path observable independently of templates and transport.

### What worked

All 480 raw tokens reproduced the earlier vLLM speculative archive and neither LP control changed the returned IDs. The first code and prose differences moved to later positions on ordinary vLLM.

### What didn't work

At math position four, a last-token evaluation and a one-row-longer prompt evaluation reversed the two leading words. Full prompt scoring favored our choice only eight times among the 47 archived differences.

### What I learned

Calling a result deterministic requires naming an execution mode. A perfect rerun under one setting is insufficient to assume the same IDs under a different verification shape.

### What was tricky to build

One score query can expose a large future suffix. The scorer uses causal masking, but that future length still affects execution. The reducer explicitly separates growing queries from one-shot scoring.

### What warrants a second pair of eyes

Review the raw score distributions where the local preference for a shared argmax is much stronger than the external preference. Expert selection can amplify small changes. That mechanism needs independent arithmetic evidence.

### What should be done in the future

Collect the growing-prefix test, run the independent checkpoint arithmetic in GB10-046 and give verifiable tasks their own scores in GB10-047.

### Code review instructions

Run `04-contrast.py 02-pilot.txt 02-draft.txt` with Python in scripts. Compare each SHARED line with the corresponding zero-based entry in `00-fixed.json`. See I04 for timing and reproduction details.

### Technical details

One selected image, one Spark, fresh separate containers. Reused the CPU-only GB10-036 link interval to run the two pilot arms, serially. Recorded output equivalence separately from performance.

## Step 3: Repeat the live score comparison after the independent correction

I reran the external server with ordinary generation and speculation in distinct processes. The second set of observations reproduced every line of the prior reduced comparison except the raw stream hashes.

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
>
> how much until we're good enough?

**Assistant interpretation** — Decide whether differing external and native predictions establish a native accuracy fault.

**Inferred user intent** — Preserve both evidence of numerical defects and cases where the independent server itself changed the answer.

### What I did

Executed `02-serve.sh` twice, recorded exact prefixes and final-row choices, ran `04-contrast.py` and compared the output to the earlier full experiment.

### Why

A reproducible difference inside the reference is important when choosing which implementation to change. It also measures whether requesting scores changed free generation.

### What worked

Both modes reproduced all 480 of their own unscored choices after scores were requested. The summary again showed 457 of 480 external last-row matches to archived speculative choices.

### What didn't work

Prompt rows and separate final rows are not interchangeable. The archived speculative choices were not a reliable universal quality label. Limited returned ranks preclude a full NLL comparison.

### What I learned

The independent FP32 comparison and an isolated arithmetic intervention provided the evidence needed for the query correction. A higher match count to one server alone could select the wrong precision policy.

### What was tricky to build

An externally forced 480-row history and a native forced 480-row history share 100 exact prefixes. Deduplicate the two sets before counting distinct quality observations.

### What warrants a second pair of eyes

Check the math branch at index four and the code branch at 50. In one case the old native path was wrong relative to FP32. In the other the ordinary external path agreed with native.

### What should be done in the future

Publish the methodology with the results from the independent checkpoint and full-distribution studies.

### Code review instructions

Review the exact input digests in `00-fixture.py`, rerun the paired reductions, then inspect the differences in `04-full.txt` and `05-full.txt`.

### Technical details

The comparison uses 3 × 160 external decisions and 3 × 160 native histories. The repeated measurements improve confidence about repeatability without increasing the number of distinct prefixes.

## Step 4: Publish the Inkling fixed-history comparison study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Inkling fixed-history comparison investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I derived the 860 distinct histories, documented how the two scoring methods differ and connected the disagreement evidence to the independent checkpoint calculation and paired timing results.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-045 - How to compare Inkling decoders when the reference also changes its answer.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `864430471fa276796260c260a3e83e874a92b2a2` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

Free generation, numerical fidelity and task correctness answer different questions.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the zero-based math row, prompt offsets and the count of 100 shared prefixes. Keep the 768 additional distributional comparisons separate.

### What should be done in the future

Use task scoring for future claims about answer quality. Include last-row and prompt scoring when questioning a reference implementation.

### Code review instructions

Start with `analysis/01-locating-the-first-divergent-inkling-token-across-cuda-implementations.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 864430471`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
