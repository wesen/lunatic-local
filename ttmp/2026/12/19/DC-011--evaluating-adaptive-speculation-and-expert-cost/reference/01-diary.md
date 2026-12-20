---
Title: Diary
Ticket: DC-011
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Experiment design and reproducibility notes."
LastUpdated: 2026-12-19T22:28:39.545023971-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Transfer a public workload and isolate prompt cache bias

Test whether programmable lookahead and expert-aware selection improve committed throughput over the native governor on unseen requests. Separate E2 policy cost from E3 route information.

### Prompt Context

**User prompt (verbatim)**

> how does this align with our starting point / zip / md?
>
> can we augment this and validate / reprouce benchmarks / different approaches from the literature / research to validate how well this works? can this be merged into the tickets you showed?

**Assistant interpretation** — Map the December 19 archive to the current system and make the literature comparisons part of the proposed ticket.

**Inferred user intent** — Establish how much of the research claim is testable with this engine.

**Baseline revision** — `4582fd2` on `research/decoding-compiler`. This step defines the study. The open tasks track implementation and validation.

### What I did

Verified the upstream question file against its commit and digest. Ran two six-arm HTTP panels against a private Qwen4 DFlash2 server on bling. Saved only identities, decisions, times and counts in the logs. Recomputed the original DC-003 panel separately.

### Why

A prompt set drawn from an established benchmark lets us check workload sensitivity. Changing the checkpoint and the measurement convention makes this an adaptation.

### What worked

The original reduction matched 90 of 90 token sequences. The new first panel completed 234 calls and the primed panel completed 312. All measured HTTP message identities matched their paired ordinary outputs in both panels.

### What didn't work

The first panel gave the built-in DFlash policy 13 full prompt hits versus 26 for the attached baseline. The apparent 10.29% gain disappeared after priming every measured call. Preserved the failed comparison.

### What I learned

The expert variant changed the selected width histogram in 12 of 26 paired calls yet added just 0.13% throughput over confidence. Forward and reverse orders disagreed on the winner.

### What was tricky to build

Switching proposer modes changes prefix eligibility. An immediate same-arm prime isolated this variable for the warm experiment. Replacing the artifact after priming gives independent counters.

### What warrants a second pair of eyes

These are pooled HTTP usage tokens on a shared machine. The benchmark does not record raw token parity, isolated GPU time or p95 callback gaps.

### What should be done in the future

Reserve the remaining independent prompts and reproduce the lookahead and routing ablations in the index. The two-slot mode remains outside E1.

### Code review instructions

Run `python3 scripts/02-reduce.py scripts/pilot.jsonl` and repeat on `scripts/paired.jsonl`. Compare the cache counts before examining performance. The bundled command guide records the download and Spark configuration.

### Technical details

The `01-panel.py` loader checked the published file digest. The repeated invocation used a different private socket, represented in the saved script by `--socket`. Both sessions exited. Only the pre-existing service remained on the GPU.

## Step 2: Specify the benchmark and its negative controls

Compare adaptive scheduling and expert-cost features on matched workloads.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-011 intern guide and deliver it to reMarkable.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I checked both reductions and described the required workload split, action comparators, per-launch expert labels, dense reference and shuffled-feature controls.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

The immediate-prime panel matched cache counts for all 26 pairs. Both reductions reproduce the archived reports. The paired native result is essentially unchanged. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

The first HTTP panel confounded cache state with policy. No measured comparison matched cached counts across every arm.

### What I learned

Compare adaptive scheduling and expert-cost features on matched workloads.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Pin workload and model manifests, separate pilot, tuning and held-out splits and qualify all policies against DC-013.

### What warrants a second pair of eyes

Check that observed expert counts belong to the correct launch and that a future label never enters the decision view.

### What should be done in the future

Qualify all arms on DC-013, then collect held-out data before making E2 or E3 claims.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-evaluating-adaptive-speculation-and-expert-cost.md). Cross-check its worked example against the files in RelatedFiles. Check that observed expert counts belong to the correct launch and that a future label never enters the decision view.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-011 Evaluating adaptive speculation and expert cost.pdf -> /ai/2026/12/19/DC-011
```
