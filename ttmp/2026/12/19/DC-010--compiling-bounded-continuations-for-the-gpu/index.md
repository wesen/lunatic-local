---
Title: Compiling bounded continuations for the GPU
Ticket: DC-010
Status: active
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
Summary: "Measure the removable delay in the existing DFlash graph before building GPU-resident control. Make a negative result a complete E4 outcome."
LastUpdated: 2026-12-19T22:29:34.088779579-05:00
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
