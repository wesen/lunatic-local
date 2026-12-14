---
Title: Investigation diary
Ticket: GB10-040
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Distinguish the published result from a local replay under the same driver and operating conditions as lunatic-local."
LastUpdated: 2026-12-14T12:30:44.052133949-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Locate the historical Spark weights and stage a local NInfer build

The public GB10 campaign supplies endpoints and workload settings, but the compiler and device load differ. I set up a direct local control so that the hardware, driver and measurement program can be the same. I used the unmodified NInfer source from the published revision.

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

**Assistant interpretation** — Follow the published result to its primary sources and use a direct GB10 control wherever feasible.

**Inferred user intent** — Provide reproducible comparisons with the strongest relevant implementations, including evidence of any remaining differences.

### What I did

Reconciled the model-card tree with Hugging Face history, recorded the package inventory, staged a local development prefix and configured the original server-only release target. Queued the isolated build, data fetch and readiness experiment.

### Why

An independent same-hardware control tests whether the difference survives this driver and clock. Holding one workload constant is more informative than comparing isolated best cases.

### What worked

Two published data revisions differ by 1,284 bytes. The older file's model-card digest is available. All eight development modules resolved in scratch, and CMake selected SM 12.1a on CUDA 13.0.

### What didn't work

The base Spark lacked the development packages. Six of the installed runtimes had to be located via their versioned names along with the existing JPEG runtime. The latest archive does not match the benchmark-era checksum.

### What I learned

Vendored sources are ordinary trees pinned in the published Git commit. No submodule setup was necessary. The development toolkit in the report is newer than the minimum needed to configure.

### What was tricky to build

The archive contains several functions including an unused MTP head. Merely comparing the model name cannot identify the weights. Reusing the host FFmpeg libraries required keeping development symlink targets local to the new prefix.

### What warrants a second pair of eyes

Verify `dgx-spark-release`, archived file digest, context-pool sizing, zero prefix reuse and that one decode interval per request has been subtracted. Check that request and client clocks are reported independently.

### What should be done in the future

Follow compilation through server readiness. Test the fixed structured wave, then compare mixed phase costs and exact request hashes against GB10-022.

### Code review instructions

Read [N01 through N03](02-experiment-log-and-numerical-results.md) and [the pinned source probe](../scripts/01-source.py). Inspect [05-run.sh](../scripts/05-run.sh) for every deployment argument and the lifetime of its single loopback child.

### Technical details

Model SHA `e9a56be3…e1854d85`. NInfer `c64a4600f`. Staging under the remote ticket's `scripts/.external`. Workload from GB10-022 through the GB10-011 HTTP client. Separate temporary, non-installed dependencies.

## Step 2: Build the upstream Spark server with the matching toolkit in the ticket workspace

I obtained a working NInfer release executable from the upstream revision. The installed compiler failed a conversion in one of the architecture-specific kernels. I kept the code intact, reproduced the error independently and installed no system packages.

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

**Assistant interpretation** — Distinguish an implementation advantage from compiler or measurement differences.

**Inferred user intent** — Run the competitor as its authors intended on the same device.

### What I did

I added a multiarch header probe, extracted the compiler and headers from the official package index, and changed the CMake compiler and runtime paths in the harness. The build stayed under the ticket directory.

### Why

A manual conversion rewrite would make any subsequent numerical and throughput comparisons harder to interpret.

### What worked

The architecture-specific two-instruction probe passed on 13.4.92. The release build linked and the exact CLI exposed all requested server controls.

### What didn't work

Host includes, the installed PTX assembler, a secondary non-specific target and a missing profiler header failed in sequence. N05 gives their order and artifacts.

### What I learned

Reading the exact CMake code generation options was necessary. A plain architecture shorthand targeted a different instruction set too.

### What was tricky to build

The model transfer continues during CPU activity. I changed the ordering of untimed checks so that only a single engine uses the device at a time.

### What warrants a second pair of eyes

Inspect the driver runtime pairing when the first model is loaded. No GPU measurement is available from the help text.

### What should be done in the future

Check the model SHA-256 and run the prepared single request before trying the long suite.

### Code review instructions

Read `04-cuda.sh`, `04-build.sh` and the release log in that order. Compare the failing conversion lines with the successful architecture-specific probe.

### Technical details

**Binary** — 7041f0acaaab5273b7d50ff9f94e95c7e2415fdc07ec7b40a9a0d486fee03598. The compiler and package hashes and entire diagnostics are in N05.

## Step 3: Run the local NInfer comparison and check the generated JSONL

The pinned server reached 213.546653 tokens per wall second on the 8,192-token structured task. The two separate runs of the shared-weight projection candidate averaged 313.555408. This result licenses a claim about one repetitive task. The primary evaluation still requires all 75 requests.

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

**Assistant interpretation** — Compare both runtimes on this Spark with the same public client and analyze the outputs before treating speed as useful work.

**Inferred user intent** — Identify which part of NInfer’s published lead is hardware, deployment, or workload dependent.

### What I did

Started NInfer with the archived Spark options and its own weights. Checked the loopback service, timed the full structured response, reused the GB10-022 reducer and counted complete parseable objects. Kept [the initial comparison](../scripts/06-initial.txt) separate from the queued ABBA experiment.

### Why

The published number mixes a particular binary, machine state, inference algorithm and model packaging. Our own same-host number allows a narrower test.

### What worked

Both servers completed 8,192 tokens. NInfer recorded 1,217 rounds, 6,974 accepted proposals and 129 complete objects. Both local runs produced 130. The client recovered TTFT, total duration and usage on both APIs.

### What didn't work

The tail of a response can end inside a record. The generated metric fields vary with the completion. Neither output followed every requested pattern. The timing pair lacks reversed order and uses different weight packages.

### What I learned

Longer steps compensate for the higher per-round cost on this input. NInfer spent 31.421 ms for 6.730 positions per step. The local mean was about 41.244 ms for 13.0 positions.

### What was tricky to build

Server and client clocks cover different intervals. Kept wall time, internal timings, visible output counts, completed rows and status distributions separate.

### What warrants a second pair of eyes

Check [the client and parser](../scripts/06-paired.py) for first-token accounting, field validation and comparison of prompt token counts. Inspect the source and GGUF manifest before drawing claims about equal logits.

### What should be done in the future

Run the full NInfer corpus and the ordered pair. Compare against the final code-only build in GB10-053.

### Code review instructions

Start at [05-run.sh](../scripts/05-run.sh). Follow the invocation to GB10-022. Then compare [the raw reply](../scripts/05-sat.txt) to the summary and inspect the ABBA order in [06-pair.sh](../scripts/06-pair.sh).

### Technical details

2026-12-14 UTC. NInfer c64a4600f, 150 prompt tokens, 8,191 decode intervals in 38.356957967 s. The initial rate ratio was 1.46832275. Details and server options are recorded in N08–N09.
