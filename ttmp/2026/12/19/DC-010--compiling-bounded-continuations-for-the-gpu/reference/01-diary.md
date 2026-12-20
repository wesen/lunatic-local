---
Title: Diary
Ticket: DC-010
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/gaps.rs
      Note: Matched warm order and cancellation
    - Path: repo://ttmp/2026/12/19/DC-010--compiling-bounded-continuations-for-the-gpu/scripts/02-bound.py
      Note: E4 feasibility test
ExternalSources: []
Summary: Experiment design and reproducibility notes.
LastUpdated: 2026-12-19T22:29:58.982128631-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Make device continuation conditional on measured idle time

Measure the removable delay in the existing DFlash graph before building GPU-resident control. Make a negative result a complete E4 outcome.

### Prompt Context

**User prompt (verbatim)**

> how does this align with our starting point / zip / md?
>
> can we augment this and validate / reprouce benchmarks / different approaches from the literature / research to validate how well this works? can this be merged into the tickets you showed?

**Assistant interpretation** — Map the December 19 archive to the current system and make the literature comparisons part of the proposed ticket.

**Inferred user intent** — Establish how much of the research claim is testable with this engine.

**Baseline revision** — `4582fd2` on `research/decoding-compiler`. This step defines the study. The open tasks track implementation and validation.

### What I did

Mapped the DFlash acceptance and graph entry points to E4. Checked both the original chapter and ZIP design note.

### Why

The original plan conditions device control on profiling. A broad kernel compiler would answer a different question.

### What worked

The DC-003 reanalysis exposed a native control mean of 73 ns per round and preserved all 90 target sequences.

### What didn't work

No exposed idle interval can be derived from that stopwatch. Graph parity alone does not quantify removable time.

### What I learned

A 3% throughput improvement needs at least 2.91% of elapsed time to disappear for fixed output.

### What was tricky to build

Do not add overlapping GPU and CPU spans. Establish the causal predecessor first.

### What warrants a second pair of eyes

Cancellation budget and graph misses must be identical in the comparison.

### What should be done in the future

Collect the timeline before deciding whether to implement a bounded device choice.

### Code review instructions

Read `run_df2_round` and `launch_df2_round`. Repeat DC-008's `02-compare.py` before profiling.

### Technical details

One GB10 is sufficient for a local bound. It cannot reproduce a multi-GPU MPK claim.

## Step 2: Specify the host delay measurement

Measure the host delay that a GPU continuation could remove and decide whether to build it.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-010 intern guide and deliver it to reMarkable.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I traced the graph boundary, feature reads and the distinction between an on-CPU timer and exposed GPU delay. The guide explains how to derive a study decision from the removable fraction.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

Native compiler replay covered 111 decisions. The archived DC-003 comparison preserved 90 raw output identities. Neither measurement establishes an E4 speedup. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

The recorded 73 ns mean policy section excludes device synchronization and other host work. It cannot bound the inter-launch gap.

### What I learned

Measure the host delay that a GPU continuation could remove and decide whether to build it.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Trace exposed host delay, GPU idle time and graph coverage for identical warmed decisions, including cancellation work.

### What warrants a second pair of eyes

Check timer domains, concurrency and overlap before subtracting host duration from the critical path.

### What should be done in the future

Collect warmed matched traces and apply the feasibility criterion before attempting a device continuation.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-compiling-bounded-continuations-for-the-gpu.md). Cross-check its worked example against the files in RelatedFiles. Check timer domains, concurrency and overlap before subtracting host duration from the critical path.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-010 Compiling bounded continuations for the GPU.pdf -> /ai/2026/12/19/DC-010
```

## Step 3: Mark producer readiness and graph dispatch

I instrumented the existing single-slot DFlash loop and ran matched graph, direct and profiler trials. Cold and warmed runs require separate comparisons.

### Prompt Context

**User prompt (verbatim)**

> ok, impement the remaining tickets, use subagents if appropriate, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Implement and measure DC-010, preserving enough evidence for independent review.

**Inferred user intent** — Complete the remaining program and research work and keep an auditable record of what was qualified.

**Commit (code)** — 3475b07

### What I did

Added optional preallocated CUDA events in round_timing.rs and a --study-gaps experiment in perf_qwen4_cuda. Each request records the graph lookup result, binding mode, launch and synchronization boundaries, callback times, token IDs and actual shape sequence. The Nsight probe `nsys profile --sample=none --trace=cuda --cuda-graph-trace=graph --export=sqlite -o dc10-probe /bin/true` produced a readable export.

### Why

An iteration timer includes useful execution. Timed events on the actual stream delimit the whole interval which could contain host delay. A CUPTI graph trace measures actual dispatch in a single clock domain. I retained an unmarked control for each timed request.

### What worked

The release experiment on bling produced 374 graph launches. The SQLite export matched each launch to a cuGraphLaunch call. All warmed sequences matched within a prompt and across direct and graph launches.

### What didn't work

`cargo build --release --locked --offline --no-default-features --features cuda -p lunatic-local --bin lunatic-local --bin perf_qwen4_cuda` captured a concurrent module edit and emitted `error[E0583]: file not found for module activation`. I rebuilt a snapshot of just this ticket. The first `./perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --study-gaps --iters 64` stopped with `Error: different decisions or outputs at code/forward`. The original comparison used a cold reference. The corrected experiment records every case, adds a prime pass, and checks equality within the actual measurement population.

### What I learned

The raw token sequences match even where the cold and warm verification shapes differ. The dynamic shortlist and the prefix cache have different lifetimes. A cold shape mismatch cannot support a claim about recurring control cost.

### What was tricky to build

Event creation and elapsed-time queries occur outside measured execution. The initial marker is recorded before the existing draft synchronization. Later intervals start at the predecessor end marker. No additional stream fence runs between successor decisions.

### What warrants a second pair of eyes

Review the scope of the upper bound. It covers per-round host control on warmed graph launches. It cannot predict savings from rewriting GPU kernels.

### What should be done in the future

Reduce the ordered event and profiler traces independently and apply the E4 criterion before any device-side continuation work.

### Code review instructions

Inspect `crates/cuda/src/round_timing.rs` and `crates/cli/src/bin/perf_qwen4_cuda/gaps.rs`. Compare the three raw traces in scripts and review the launch join in 01-intervals.py.

### Technical details

Nsight Systems 2025.3.2.474 and driver 580.178.04 on GB10. The 64-token budget matches the DC-009 and DC-012 fixture. The two orderings expose drift without implying a confidence interval. Cancellation occurs at the first callback from the first verification block.

## Step 4: Apply the feasibility gate to matched launch traces

Stopped at the E4 feasibility gate. Retained warmed graphs and published the raw and reduced evidence.

### Prompt Context

**User prompt** — See Step 3.

**Assistant interpretation** — Implement and measure DC-010, preserving enough evidence for independent review.

**Inferred user intent** — Complete the remaining program and research work and keep an auditable record of what was qualified.

**Commit (code)** — e28ee5c6

### What I did

Joined the CUDA runtime and graph activity by correlation ID, checked stream order and matched the token and action signatures across all three executions. Replayed `python3 02-bound.py | diff - results.txt` in scripts.

### Why

To improve rate by 3% on a fixed token count, even a cost-free change has to eliminate 3/103 of elapsed time. Attribution to the host is unnecessary if charging all gaps already fails that test.

### What worked

All 374 launches joined. Among the 244 warmed intervals, 5.301 ms of 6361.072 ms gives 0.0833%. CUDA events give 0.0495%. Charging each prompt the highest measured gap sum over its fastest unmarked time still gives less than 0.10%.

### What didn't work

The 3% objective fails on all three cases. The independent handoff qualification from DC-013 remains a barrier to promotion. No new device shape was built.

### What I learned

The host can queue work while the GPU is active. Only exposed intervals can contribute to the estimate. The 4.597 ms before submission accounts for part of the conservative charge.

### What was tricky to build

The first runnable graph depends on draft preparation. Use the last recorded activity end on the same stream as its boundary. Subsequent starts use the preceding graph completion.

### What warrants a second pair of eyes

The bound assumes unchanged GPU work and fixed decisions. Another process on this machine can affect queueing. This study does not establish global device utilization.

### What should be done in the future

Reopen for a materially different serving schedule or a controller with longer observed delays. Keep the state-equivalence issue separate.

### Code review instructions

Read `scripts/00-run.sh` and inspect the stream and dispatch assertions in both Python files. Compare the first two IDs of each cancellation against the full output.

### Technical details

No profiler database is required to recheck the numerical bound. The extracted per-launch table preserves the timestamps needed for the calculation. Profiling itself requires Nsight Systems with CUDA graph tracing.
