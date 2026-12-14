---
Title: Investigation diary
Ticket: GB10-022
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compare the GB10 Qwen4 stack with a documented high-throughput implementation on controlled inputs."
LastUpdated: 2026-12-13T22:58:07.898461794-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Pin the external comparison and measure two greedy controls

I turned the external comparison into a repeatable experiment. The structured record generator reaches a much higher rate than the story prompts on the exact same machine. This gives us a reason to study acceptance and per-round cost separately.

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

**Assistant interpretation** — Resolve the precise version, clock and inputs behind the fastest published public Qwen4 number we identified.

**Inferred user intent** — Decide how much of the gap is attributable to the workload and how much is actionable implementation work.

### What I did

I cloned ninfer in the authorized llms directory, inspected its history and extracted the benchmark schedule from the published revision. I extended GB10-011's server wrapper to support a named client, then ran a short mixed probe, a complete saturation wave and twelve greedy requests.

### Why

A speed comparison needs the same concurrency, input, completion cap, sampling semantics and denominator. The server in the original comparison build lacked required sampling behavior.

### What worked

The independent reducer checks every request's history hash, settings, order, token accounting and time. The saturation prompt has the reported 150 input tokens. N01–N04 give the exact procedure and timings.

### What didn't work

The JSONL manifest hash predates b2514a7. The first reducer also confused fixture IDs with scenario order. Both failures have a specific explanation in the record. The initial greedily decoded measurements are insufficient for a ranking against a stochastic corpus.

### What I learned

The complete public wave corresponds to 250.34 tokens/s while the author's steady figure is 251.3. The public 143.5 is a separate workload dominated by long thinking requests.

### What was tricky to build

The checked-in message file and manifest disagree. I used git history to identify which file the published benchmark reader opens and pinned both hashes. The generated prompt set stays local to the replay.

### What warrants a second pair of eyes

Recheck the exact semantics of the presence penalty, the long-request clock and whether the API actually enables thinking on every AIME request.

### What should be done in the future

Run the post-correction release server on the pinned saturation and 75-job schedules. Retain per-request timing and correctness evidence. Compare the round budgets in GB10-028.

### Code review instructions

From scripts, run 00-source.sh, 02-revision.sh and 01-inputs.py. Check the bundle digest, run 03-run.py with port zero and repeat 07-reduce.py on the captured logs. Review the client extension in GB10-011 alongside this ticket.

### Technical details

Sources c64a4600f and dc60e8e94. Greedy release 184.935429 committed decode tokens/s on 8,192 JSONL completions. Combined 12-case rate 74.480629 tokens/s. Full HTTP makespan includes client overhead.
