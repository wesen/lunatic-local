---
Title: Live inference observatory and benchmark replay
Ticket: DC-012
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/inference-programs/src/control.rs
      Note: Local attachment and streaming commands
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Event ordering and loss accounting
    - Path: repo://crates/serve/src/lib.rs
      Note: Output and scheduling boundary
    - Path: repo://ttmp/2026/12/19/DC-008--programmable-gpu-execution-and-expert-routing/scripts/live8.py
      Note: Forced event loss and routing example
ExternalSources: []
Summary: Connect operator-visible events with experiment records so a reviewer can reproduce both an aggregate benchmark and the first divergent decision.
LastUpdated: 2026-12-19T23:29:52.698357904-05:00
WhatFor: ""
WhenToUse: ""
---

# Live inference observatory and benchmark replay

Connect operator-visible events with experiment records so a reviewer can reproduce both an aggregate benchmark and the first divergent decision.

## Research question

Can an operator determine whether a throughput change came from a policy choice, a cache hit, changed routing, a numerical difference or missing observations? The policy interface in proposal §4.6 needs reproducible decisions. [gpu_ext](https://arxiv.org/abs/2512.12615) provides a resource-observation precedent. [Spec-Bench](https://github.com/hemingkx/Spec-Bench) supplies a workload and comparison convention. The benchmark here concerns inference events in the engine, with no driver instrumentation requirement.

## Supported evidence

Handle versioned single-slot traces first, plus the known two-slot counterexample from DC-006. Consume the existing socket's `list`, `inspect` and `drain` operations. One collector owns the destructive event queue per revision. Replay and the UI read its recording. Multiple independent drain loops would split the evidence. Keep IDs and normalized output digests by default. Raw prompts and token IDs are unnecessary in the live view.

```text
run manifest -> request and revision -> menu and decision
             -> actual width, graph, timing and resolution
             -> callback deliveries -> service completion
             -> request-level route totals and loss counters
```

Use the existing serve and CUDA record producers. Add the missing correlation fields at those producers. Record per-launch routes only in labeling runs. DC-008 currently emits layer and expert totals at request completion. Those aggregates cannot identify which individual round was expensive. Preserve both timings when introducing a diagnostic producer.

## Reproduction tests

Start with a CLI reducer and durable JSONL. Run it against both DC-011 logs and reproduce output identities, denominators and cache-hit imbalance. For the live interface add a round timeline, applied versus proposed widths, expert load and a side-by-side comparison with a marked first difference. Show missing records explicitly. A selected action is replayable from its captured view. An output additionally depends on the model, numerical path, state and random stream.

Repeat the DC-008 saturation test with no probe, aggregate counters, a slow reader and continuous draining. Reconcile generated, retained, drained and lost records over a quiescent interval. The original undrained control had 18,264 events, 256 queued and 18,008 lost. Measure callback p95, end-to-end time and observer cost separately. Check that the observer preserves results and that an incomplete trace cannot be presented as complete.

**Later** — A multi-machine dashboard needs clock alignment and operator authorization beyond the local Unix socket.

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-live-inference-observatory-and-benchmark-replay.md)

[Tasks](tasks.md) · [Diary](reference/01-diary.md) · [DC-009](../DC-009--stateful-programs-across-inference-hooks/index.md) · [DC-010](../DC-010--compiling-bounded-continuations-for-the-gpu/index.md) · [DC-011](../DC-011--evaluating-adaptive-speculation-and-expert-cost/index.md) · [DC-013](../DC-013--round-contracts-and-differential-state-verification/index.md)

## Results

[Measured first differences, accounting and reproduction](scripts/results.md). The filtered traces are complete. The full routing burst lost rows even with a concurrent reader.
