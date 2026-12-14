---
Title: Investigation diary
Ticket: GB10-013
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Validate the 4B dense hybrid on the same Spark, quantify representative operations and distinguish shared CUDA behavior from model-specific work."
LastUpdated: 2026-12-13T21:58:21.001787255-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Separate source-layout, speed and sampling observations on dense Qwen

The small dense Qwen checkpoint exposed two independent issues that were invisible to the Inkling decoder tests. The initial load required the tied vocabulary projection. Once the file loaded, the completed generation tests showed a separate problem with sampled output.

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

**Assistant interpretation** — Use the small Qwen model for a real test of GGUF loading and user-facing generation.

**Inferred user intent** — Preserve defects and controls separately so that later models can reuse the findings.

### What I did

I pinned the file and checked the memory estimate. I kept all seven failed attempts and ran the independent implementation while isolating model loading in GB10-014. The repaired release ran the same direct checks followed by both servers through a shared client.

### Why

The direct test compares prompt and generation under known lengths. The chat test reaches the sampler, stop handling, formatting and multi-turn paths.

### What worked

The direct prefix restoration matched 16/16 output tokens. The release streamed at 72.325598 versus 62.306208 tokens/s on the nine greedy cases. Both engines returned the exact locker code and reverse.

### What didn't work

The first load required an optional head. Later the local raw JSON was fenced and a seeded request repeatedly printed the first word. The second implementation was faster at direct prefill.

### What I learned

A correct greedy ID path does not validate the full score vector supplied to a sampler. Prefix hits in the direct runner do not imply that the service is using or reporting them.

### What was tricky to build

Direct tg128 after 4,096 prompt tokens and standalone tg128 test different cache loads. I kept the measurements separate and timed a shared endpoint workload.

### What warrants a second pair of eyes

Check the per-prompt hashes and the `seed` text, especially the first assistant turn after earlier greedy calls. Compare warmup and request order in the shared client.

### What should be done in the future

Measure the Q6_K output selection separately, then recheck service behavior after GB10-019. Keep the release control tree intact.

### Code review instructions

Review D01–D04 and run GB10-011 `09-reduce.py` on both D04 logs. Check the paired values in `03-release.txt` and raw llama JSON.

### Technical details

The input is a 2,740,937,888-byte GGUF with 248,320 embedding rows. Its embedding is Q6_K. The 8,192-token context estimate is 3.32 GiB.
