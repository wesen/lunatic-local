---
Title: Compiling bounded continuations for the GPU
Ticket: DC-010
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Device acceptance and state advancement
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Direct and captured continuations
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Capture and stream synchronization
    - Path: repo://ttmp/2026/12/19/DC-008--programmable-gpu-execution-and-expert-routing/scripts/02-compare.py
      Note: Graph parity checks
ExternalSources: []
Summary: Measure the removable delay in the existing DFlash graph before building GPU-resident control. Make a negative result a complete E4 outcome.
LastUpdated: 2026-12-19T23:59:10.094328645-05:00
WhatFor: ""
WhenToUse: ""
---

# Compiling bounded continuations for the GPU

Measure the removable delay in the existing DFlash graph before building GPU-resident control. Make a negative result a complete E4 outcome.

## Research question

Where does the GPU wait for a decision that a compiled continuation could make instead? Proposal §§4.7 and 6.5 condition implementation on that observation. [TimelyRT](https://arxiv.org/abs/2612.14413) makes time and lifetimes explicit. [Mirage Persistent Kernel](https://www.usenix.org/conference/osdi26/presentation/cheng) studies a much broader multi-GPU compilation problem. A single-GB10 continuation experiment tests one mechanism from that work.

## Supported comparison

Use one fixed Qwen4 target, one draft, legal verification shapes, identical numerical heads and the cancellation contract qualified in DC-013. In `run_df2_round` compare direct launches and warmed graph replay first. `launch_df2_round` already performs acceptance, state updates and draft preparation on device. Avoid attributing all of this work to an imagined host implementation.

Pair CPU timestamps with GPU events and a timeline. Record graph key, ready event, latest consumer, earliest runnable successor, device idle span and the service operation that delayed launch. Separate capture, upload, graph misses and actual execution. In the DC-003 archived run the native policy section averaged 73 ns per round. That clock omits other host waits and may overlap GPU work. It cannot establish a device opportunity.

## Feasibility test

Let T be warmed time for fixed useful output, and H the sum of removable, exposed intervals. Even a free continuation improves throughput by at most `T/(T-H) - 1` under additive timing. E4 asks for 3% improvement, so the opportunity must cover at least `0.03/1.03` of T, about 2.91%, before paying overhead. If the plausible upper bound falls below that value, report the bound and stop. If uncertainty straddles it, collect more timing evidence.

If the opportunity survives, lower only a bounded choice among prepared continuations through the existing CTK and CUDA launch infrastructure. Carry producer events, slot generation, prefix extent, buffer versions and one final resolution obligation. Limit unchecked advancement by the service's measured cancellation budget. Compare identical action sequences and include queue cost, occupancy changes and amortized setup. Re-run E1 on every new execution shape. Require the proposal's confidence and p95 conditions in DC-011 for adoption. The simple alternative is retaining warmed graph replay and improving coverage for observed misses.

**Later** — General user-authored GPU code and persistent multi-GPU workers require separate device resource and execution contracts.

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-compiling-bounded-continuations-for-the-gpu.md)

[Tasks](tasks.md) · [Diary](reference/01-diary.md) · [DC-009](../DC-009--stateful-programs-across-inference-hooks/index.md) · [DC-011](../DC-011--evaluating-adaptive-speculation-and-expert-cost/index.md) · [DC-012](../DC-012--live-inference-observatory-and-benchmark-replay/index.md) · [DC-013](../DC-013--round-contracts-and-differential-state-verification/index.md)

## E4 decision on GB10

Stop after measurement. Even charging the entire delay from producer completion to graph start, the largest within-prompt sensitivity estimate of removable time was 0.099%. This is well below 2.91%. The necessary condition for compiling a device continuation failed. Retain warmed replay. No new execution shape needs qualification. The separate DC-013 state-equivalence failure remains open.

The [reduction](scripts/02-bound.py) requires exact IDs and matching positions, widths, decisions, accepted counts and delivery. It checks both orderings with and without GPU markers on three 64-token prompts. Preceding cold and prime passes isolate shortlist changes. Among 244 warmed graph intervals, the [profiler](scripts/intervals.jsonl) charges 5.301 ms out of 6361.072 ms of post-first-token time. The independent event estimate is 1.571 ms out of 3175.627 ms for the marked subset. The gap includes launch, queueing and any other stalls on this stream. It cannot measure device-wide idleness in the presence of other clients.

Unmarked direct and graph throughput were 117.59 and 118.94 tokens/s, respectively. The pooled p95 callback gaps were 29.08 and 29.13 ms. Markers changed measured graph time by −0.077%. This is a sensitivity check at this workload and device, with no service-wide confidence claim. In cancellation trials the first verification block left 3, 2 and 5 computed tokens undelivered. No later block launched. See [results](scripts/results.txt) and [reproduction commands](scripts/00-run.sh).
