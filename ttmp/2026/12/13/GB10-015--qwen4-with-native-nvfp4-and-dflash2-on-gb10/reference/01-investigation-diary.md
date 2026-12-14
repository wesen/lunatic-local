---
Title: Investigation diary
Ticket: GB10-015
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Verify the shared DFlash2 implementation against its original CUDA model family. Measure prompt, generation, acceptance and exactness independently."
LastUpdated: 2026-12-13T22:09:27.903373426-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Test the native Qwen4 checkpoint before quoting throughput

The native loader and draft both worked on the GB10. Two of three default greedy comparisons matched. I stopped the timing loop at the failing assertion and ran a precision matrix.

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

**Assistant interpretation** — Use the project's current Qwen4 path with its own speculative driver and retain the exactness checks when porting it.

**Inferred user intent** — Investigate differences that may transfer back to the Inkling proposer or verifier.

### What I did

I validated the staged safetensors files and used the CUDA tool with an explicit drafter. I compared the native target with and without conversion of dense weights and changed KV storage independently.

### Why

The project has distinct GGUF and safetensors paths. The native test directly covers the shared CUDA proposer under a different target graph.

### What worked

The model opened on SM121a. Disabling FP8 weight conversion matched all three responses with both cache settings.

### What didn't work

The GGUF memory estimator could not open the directory. Repeating the FP8 default gave 2/3 exact and disabling FP8 KV alone gave 1/3.

### What I learned

A precision change can change the target itself. Exactness must be evaluated against plain execution using the same settings, and three cases are too few to select a general policy.

### What was tricky to build

The prompt comparison and timing loops share an executable. I preserved its original early failure and used a second independent script to keep the remaining controls.

### What warrants a second pair of eyes

Check `CudaOpts::disable_fp8_weights` and inspect the full mismatch text. Plain rate about halved in the BF16 configurations. Device-wide occupied memory includes other resident pages.

### What should be done in the future

Use GB10-020 to isolate hyper-connection, output and attention paths, then return to the full HTTP study.

### Code review instructions

Inspect Q01 and Q02, verify the child exit codes in `01-controls.txt`, then read the parity block of `crates/cli/src/bin/perf_qwen4_cuda.rs`.

### Technical details

The two visible answer continuations differ immediately after the first sentence. The launch parameters were ctx 32768 and chunk 2048 on one GB10.

## Step 2: Confirm ordinary and speculative output identity and isolate a long-request outlier

The initial parity failure no longer reproduces with the corrected one-row reduction. I retained the early timings and a second release trial in which every streamed answer matched its counterpart. The document request varied too much for a fair speed comparison.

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

**Assistant interpretation** — Use the repaired Qwen4 code for direct and service validation and examine first-use effects.

**Inferred user intent** — Give the next engineer a way to verify both average speed and an unusually slow first document.

### What I did

I copied the direct and service traces to Q03–04, regenerated the reduction, then added a process counter option to the shared client wrapper. I placed the new tests behind the other queued GPU users.

### Why

The same anomalous duration appeared with either mode across different launches. A different ordering and observed page faults can test the association.

### What worked

Three greedy parity cases and nineteen pairs of service requests agreed. The median of nine streamed generations rose from 58.554004 to 132.206677 tokens/s.

### What didn't work

The first plain retrieval took over sixteen seconds despite the shorter follow-up. There are no per-request I/O counters from that process.

### What I learned

A single initial run cannot distinguish graph initialization and file-backed embedding costs from steady execution.

### What was tricky to build

Reading counters from the launched service requires its PID. The common wrapper already owns it, so a single optional client argument avoids name searches and ambiguous process selection.

### What warrants a second pair of eyes

Check whether both appearances of the slow request involved storage reads. The test does not intentionally evict OS pages.

### What should be done in the future

Verify the first and second long pair in all four fresh launches, record any counter differences and use rates scoped to the relevant release.

### Code review instructions

Compare `02-native.txt`, `03-summary.txt` and GB10-020 V04. Inspect `04-memory.py` and the optional PID argument in GB10-011.

### Technical details

Service tests use 32,768 admitted positions with one physical slot. The direct executable and the later service binary have distinct hashes.

## Step 3: Rerun both services with process counters

I measured the first long request and its repetition on each fresh process. I kept the original latency outlier in the record.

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

**Assistant interpretation** — Check whether the original apparent prefill advantage was reproducible.

**Inferred user intent** — Provide rates that distinguish service latency, continuous decode and data access.

### What I did

I used the four-process plain, draft, draft, plain schedule, retrieved the 245-line transcript and compared its 84 responses to Q04. I recorded minor faults, major faults and storage reads.

### Why

A single 16-second result on one mode could distort the assessment of a speculative speedup.

### What worked

All 84 requests matched. Both short timing pairs sustained above 2.21 times the ordinary median. Repeated retrieval showed almost identical time to first event.

### What didn't work

The 16-second event did not recur. The original three-row long-suite reader rejected the two added repeats. I made the existing count explicit for that suite and rechecked both prior reports.

### What I learned

A warm operating-system page can shorten a request with no application-level prefix hit. The highest observed number of major faults coincided with a slower first event.

### What was tricky to build

The extra two cases must point back to the original request rather than being treated as two more unique fixtures. The check preserves exact usage and response identity.

### What warrants a second pair of eyes

Inspect the distinction between major and minor faults. The process-wide read count does not identify a particular tensor or file.

### What should be done in the future

Use matched sources and the full workload from GB10-022 when making external comparisons. Keep process-level controls when measuring first-use tail latency.

### Code review instructions

Recompute 05-summary.txt from 04-io.txt then read the EVENT and EQUAL lines. The Q07 table separates first requests from repeats.

### Technical details

Server SHA-256 e29e9984…d57a1f. The ordered timing pairs gave 124.010219 / 56.090196 and 129.209839 / 57.415449. Each numerator and denominator is a median of nine streaming trials.
