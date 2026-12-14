---
Title: Investigation diary
Ticket: GB10-035
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Return Flint answer text through content and optional model-generated reasoning separately in streaming and buffered chat."
LastUpdated: 2026-12-14T11:49:58.578752806-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Keep model output separate from the answer field

GB10-017 demonstrated that Flint can finish the requested answer. The previous server still required downstream clients to parse a reasoning block before decoding a number or JSON object.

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

**Assistant interpretation** — Extend model coverage to include the actual chat payload downstream consumers see.

**Inferred user intent** — Treat answer quality, transport behavior and decode speed as separately measurable properties.

### What I did

I read the actual vocabulary metadata, exercised the existing chat phases on a non-Qwen tokenizer and modified the shared response driver in `f93ca08`. I preserved the target prompt and its stopping IDs. I registered six live comparisons.

### Why

An explicit token at position zero allows the existing decoder to route a reasoning span without searching arbitrary decoded strings. Using the same driver for buffered Flint and streaming removes a second source of boundary decisions.

### What worked

Both delimiters are standalone IDs. The 19 host tests passed on the reviewed code. All six dry-run history hashes matched saved requests.

### What didn't work

The tokenization CLI was missing and offline Cargo lacked a locked dependency. The existing GGUF reader and a normal locked Cargo invocation resolved those issues. The old Qwen4 phase discarded punctuation following a literal tool-shaped string.

### What I learned

The Flint metadata also declares tool tokens. Their presence is insufficient to apply another model's tool-call grammar.

### What was tricky to build

Stop strings must be checked against final content only while the count must include both delimiters and every reasoning token. The existing driver already offered the two decoders and content matcher.

### What warrants a second pair of eyes

Check that the actual model tokenizer indicates its Qwen4 identity on the Qwen4 path. The host suite verifies ordinary and structured Qwen4 deltas. The live Flint check exercises both delivery paths.

### What should be done in the future

Compare live channel digests and completion usage, then publish the verified behavior with the scope limits. A forced no-thinking prompt would be a distinct feature with different outputs.

### Code review instructions

Start with `scripts/00-vocab.txt`. Read the regression at the end of `crates/serve/tests/pure.rs` and inspect `ChatPhase`, `enqueue_prepared`, `drive_openai_chat_stream` and `sse_openai` in `http.rs`.

### Technical details

The public function signature retains its two booleans. The first controls reasoning separation and the second identifies an already-open Qwen4 span. Tool recognition uses the tokenizer model flag. The raw completion and Anthropic routes are unchanged.

## Step 2: Test both response formats on the actual checkpoint

The running Flint service now exposes the final answer separately. The same arithmetic item served as a positive control for a normal answer and a negative control for content-only stop matching.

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

**Assistant interpretation** — Keep the HTTP behavior and benchmark coverage for Flint reproducible alongside the Qwen4 work.

**Inferred user intent** — Check user-visible answers as part of the evidence for broader model coverage.

### What I did

I retrieved the completed `gb35-api` log, compared the shipping source hashes and checked both response modes against the expectations recorded before the live test. I added the independent `03-replay.py` so the checks can run after the server stops.

### Why

A substring search and a speed number would miss the difference between completing an answer, truncating the reasoning and stopping in the wrong channel.

### What worked

The Spark passed all 20 CUDA-enabled HTTP tests, then passed six streamed and six buffered requests. The retrieval and follow-up returned exactly `485217` and `712584`. See H04.

### What didn't work

The earlier short retrieval had no final answer in the first 32 tokens. The new decoder reports an empty content field and a length finish in that situation.

### What I learned

The answer-only stop uses the same 20 completion tokens as the ordinary arithmetic request in this run. The model generated the digits even though the response excluded them.

### What was tricky to build

Response events can split UTF-8 tokens in different places. Reassembling each channel before hashing removes a dependence on transport chunk boundaries.

### What warrants a second pair of eyes

Check the use of tokenizer metadata for the Qwen4 tool grammar and the use of the job dialect for splitting reasoning.

### What should be done in the future

Keep these controls in the final cross-family release run. Investigate Flint numerical drift separately in GB10-017.

### Code review instructions

Inspect `git show f93ca08 -- crates/serve`. Run `python3 03-replay.py` from the ticket's scripts folder. Compare `02-expected.json` and `03-summary.txt`.

### Technical details

Single-rank Flint-v1.1-NVFP4, 16,384 positions, one slot, greedy response. The live test used a development build, so it supplies functional evidence.
