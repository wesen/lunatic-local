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

## Step 2: Verify the sampled workload before the long run

The initial greedy runs were diagnostic. The presence penalty, GPU candidate ranking and QSA handling now support a replay with the published positive-temperature settings. I used a short server check and a longer release pair as independent controls.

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

**Assistant interpretation** — Compare single-request rates with the external benchmark at equivalent request parameters and time boundaries.

**Inferred user intent** — Keep a numerical trail of the gap as each implementation changes and include the complete workload.

### What I did

I tested the `d439739` server, repeated it in both orders against `0caab80` and verified the 131,072-token server using short ordinary and thinking prompts. I checked the pinned job order against the upstream speculative runner.

### Why

The public steady rate and whole-wave rate are different. Warm-up, reasoning cap, prompt tokens and CPU load can change the comparison materially.

### What worked

The original sampled release matched the independent 8,192-token control. Four paired requests had identical prompt and answer digests. The larger context advertised the requested size. The AIME probe returned reasoning data while JSONL returned none.

### What didn't work

One initial server test measured just 182.646 tokens/s while the same build produced 198.364 in the interleaved control. The short AIME response is deliberately incomplete. A short probe cannot measure correctness of the final answer.

### What I learned

The public JSONL benchmark tests a response capped in the middle of a record. The first 130 lines are complete JSON objects. The timing claim and task-completion claim require distinct evidence.

### What was tricky to build

The published Git revision contains stale fixture metadata. The bundle hashes the actual files consumed by that revision. The API client enforces this digest and records both the fixture order and the shuffled send order.

### What warrants a second pair of eyes

Review the 15 long reasoning requests separately from the 60 shorter ones. Different reasoning and EOS lengths change the weights in a pooled throughput.

### What should be done in the future

Repeat the release comparison after GB10-030 and run the unmodified 75-job schedule with its per-request caps.

### Code review instructions

Use N05–07. Inspect `03-run.py`, run `python3 07-reduce.py 08-release.txt 09-ctx.txt`, then compare the detailed GB10-029 paired report.

### Technical details

Nonstreaming, one request at a time, C=1. JSONL cap 8,192 for the saturation test and 4,096 in the corpus. Positive temperature 0.6, top-k 20, top-p 0.95, minimum probability 0, presence 1.0 and frequency 0.

## Step 3: Keep the full service run independent of the repeated-record trial

After the two short release comparisons finished I started a single 75-request run with the larger context. The service has the GPU to itself among these experiments. A separate reducer measures the contribution of request length to the result.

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

**Assistant interpretation** — Measure the optimized build across the full fixed public workload.

**Inferred user intent** — Make external comparisons useful for prioritizing further work across prompt types.

### What I did

I recorded N08 and launched N09, then audited the public phase table, its measurement definitions and its relation to the pinned workload. I added the group comparison to the established reducer.

### Why

The structured saturation test had very high agreement across releases but left open how well the approach works on a broad stochastic workload.

### What worked

Four structured answers had the same digest. The optimized build measured 323.903959 intervals/s in the median. N09 reached its first full-length math request, and all previous reducer outputs still match.

### What didn't work

Neither a short structured result nor the first subset of a shuffled sequence can stand in for the full-corpus clock.

### What I learned

At the point of observation a 65,536-token reasoning request accounted for more than half the elapsed time. Length composition therefore affects the reported overall speed appreciably.

### What was tricky to build

Separate wall times and engine decode times have different denominators. I preserved both names and used only the service elapsed time for the primary comparison.

### What warrants a second pair of eyes

Check the public table at `218171ca` against the workload at `c64a4600f`. Review the 15,715-token prompt total and the completion accounting before interpreting a ratio.

### What should be done in the future

Save the complete log and reduce all 75 requests only when the server has stopped. Compare stop reasons by category and verify the boxed math answers.

### Code review instructions

Review N08–N10, then `03-run.py` and `07-reduce.py`. Confirm the warm-up sits outside the clock and the shuffled requests execute sequentially.

### Technical details

The tmux session is `gb22-corpus`. The implementation and scripts use a single physical slot and 131,072 context positions.

## Step 4: Close the mixed measurement and set a quantitative target

The full single-user trial finished on the Spark. I reported the final rate and kept both the timed-out math draws and the fast structured cases in the result.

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

**Assistant interpretation** — Calculate the actual rate over all measured sends and distinguish it from the rate on the easiest case.

**Inferred user intent** — Identify the next important performance problem and preserve an honest external comparison.

### What I did

Checked the remote exit status and SHA, copied only the benchmark log, reduced all 75 responses and plotted two different workloads. Replaced the provisional row 54 note with its measured elapsed time.

### Why

A selective subset, or the average speed of short requests, gives a misleading estimate of what this machine can finish per hour.

### What worked

The prompt total agrees exactly with the public report. The 75 measured requests give 109.54052 intervals/s. Nine out of fifteen math responses supplied the right number.

### What didn't work

Six math sends exhausted their limit. Total time remains 1,675.476 s above the budget at published throughput for the same number of local intervals.

### What I learned

Two questions account for 71.7018% of the run. Structured prediction alone cannot achieve the required saving even with instantaneous generation.

### What was tricky to build

Distinguishing per-request means, pooled rates, client wave and decode-only fields. I kept the timing gap explicit and used one consistent denominator.

### What warrants a second pair of eyes

Check the evidence about identical inputs separately from any conclusion about numerical equivalence or answer quality. Published settings and our packed model differ.

### What should be done in the future

Run the other inference stack locally. Concentrate on measured long-context work and the number of accepted samples per verifier call.

### Code review instructions

Start with scripts/10-summary.txt and scripts/11-budget.txt. Rebuild both with the commands in N12. The plot has separate axes and identifies the complete wave.

### Technical details

Local binary SHA-256 begins d529510e. The client used corpus penalty, one slot and 131,072 tokens. Commit c35cf04 contains the analysis scripts.

## Step 5: Publish the Qwen4 workload study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen4 workload investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

Compared 323.90 against 250.34 on the separate 8K request and 109.54 against 143.46 on the full workload. I recorded the response length calculation and the share of wall time in the two long math tasks.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-022 - Why Qwen4 wins a structured benchmark and trails a mixed workload on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `c51b711f9106e388f90edc0a5eca596a2c09deb6` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The chart's first layout exceeded a narrow reader width. I changed the flowchart direction in both copies, verified the final rendered size and rechecked body identity. Weights and toolchains still differ between the benchmark sites.

### What I learned

The best one-request result predicts very little of the full mixed throughput. Only 5.18% of this trial involved structured output.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Verify the distinction between 8,191 structured intervals and 4,095 per mixed JSONL response. Every rate in the main comparison includes prefill.

### What should be done in the future

Use the 1,675.48 s deficit to evaluate measured verifier and draft optimizations, then compare the alternative on this Spark.

### Code review instructions

Start with `analysis/01-how-ninfer-computes-single-user-throughput-and-what-transfers-to-lunatic-local.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show c51b711f9`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report and its figure entered the vault commit.
