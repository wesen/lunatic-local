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

## Step 2: Isolate screened projection and compare its byte cost with the timing

I measured the existing output screen against its own disabled control and derived the expected order of the latency difference from the checkpoint shape. I kept the alternate precision reported online separate from the same-file control.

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

**Assistant interpretation** — Explain how much this model benefits from the project's existing optimization and how it compares to other runtimes.

**Inferred user intent** — Use comparable conditions, keep negative behavior visible and retain a cost estimate that can guide future kernels.

### What I did

I preserved the four direct runs, verified the shared reducer output, wrote a byte and timing calculator and connected later service correctness and cache tests.

### Why

The dense model uses one large tied embedding as its output projection. Its storage layout admits a precise estimate of avoidable code traffic.

### What worked

Both reversed comparisons favored screening. Measured saving 0.645936 ms per generated token, versus 0.674067 ms for the omitted plane at the synthetic read rate.

### What didn't work

The public FP16 benchmark and the concurrent leaderboard have different precision or load. The local runtime also trails llama.cpp in the direct prompt tests.

### What I learned

Screening a large head can change the latency of the complete decoder measurably even without a new architecture-specific kernel.

### What was tricky to build

Neither the weight-volume quotient nor the difference of reciprocal throughputs measures physical traffic. I used the same binary for the toggle and retained the separate controls.

### What warrants a second pair of eyes

Check that the later sampled logit repair is included in release testing. The initial fixed-length CLI runs are greedy and do not emit all IDs.

### What should be done in the future

Consider a prefill optimization only after a trace of the two prompt lengths. Maintain a raw JSON correctness case with a prompt that explicitly excludes fences.

### Code review instructions

Run `06-head-cost.py` and read `qsc_q6kp_screen_m1`, `qsc_q6kp_seed` and `qsc_q6kp_rescore`. Check the metadata stride and the actual embedding width.

### Technical details

The compared rates were 68.54 and 71.715 tokens/s over the 128-token timed generations. The 20.17 FP16 value is context only.

## Step 3: Publish the dense Qwen3.5 study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the dense Qwen3.5 investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I documented the tied projection, an arithmetic explanation of screening, fixed-length and streaming comparisons, and the two corrections that followed the first measurements.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-013 - Where the time goes in Qwen3.5-4B decoding on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `99abd417f3eee6016452d3f7ba793df59134599c` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The greedy CLI screen toggle did not record full output IDs. Integration and service tests remain independent checks. Direct JSON still has a fence.

### What I learned

The tied head is large enough to measure a six-tenths millisecond change in total token latency by omitting its two lowest code planes initially.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the distinction between the file's Q4_K_M label and the embedding's Q6_K storage. Review measured rates and the approximate omitted-byte calculation separately.

### What should be done in the future

Profile direct prefill before selecting another dense kernel. Keep the same-file control available.

### Code review instructions

Start with `analysis/01-validating-hybrid-dense-qwen-inference-from-gguf-to-streaming.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 99abd417f`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
