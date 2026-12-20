---
Title: Round contracts and differential state verification
Ticket: DC-013
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/rounds.rs
      Note: Forced acceptance and stop controls
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Prefill, verification and state handoff
    - Path: repo://tools/decoding-compiler/calculus/proof.ts
      Note: Exact flow checker
    - Path: repo://ttmp/2026/12/19/DC-006--programmable-speculation-and-execution-scheduling/scripts/batch6.py
      Note: Multi-slot divergence reproducer
ExternalSources: []
Summary: Specify the output and machine-state contract that qualifies each policy. Reproduce the two-slot discrepancy and identify the first transition where execution differs.
LastUpdated: 2026-12-19T23:18:43.003073116-05:00
WhatFor: ""
WhenToUse: ""
---

# Round contracts and differential state verification

Specify the output and machine-state contract that qualifies each policy. Reproduce the two-slot discrepancy and identify the first transition where execution differs.

## Why this is the first dependency

Proposal §§2.2, 2.10, 3.1 and 6.2 distinguish an output law from machine state. For a valid entry, executing a round K and then ordinary completion W must give the same terminal law as W alone. A backend must also leave the state required by the next operation. A bounded interpreter and a legal action menu address separate obligations.

The supported reference starts with a finite binary vocabulary, a four-token horizon and both entry flags. The device study starts with the existing single-slot Spark fixed-candidate path. The two-slot case remains a counterexample investigation. Record model and quantization, sampler, seed contract, stop and visibility rules, backend, numerical mode and state version. An observer preserves the declared outputs. A scheduling rule must qualify each alternative for the visible information. A score, weight or router edit defines a new reference that needs an ordinary baseline under the same edit.

## Executable literature test

Run `node scripts/01-coupling.mjs` from this directory. The script uses the archive-derived exact arithmetic and flow checker. Compare a fresh target draw independent of a fair draft with the maximal coupling underlying [Leviathan, Kalman and Matias](https://proceedings.mlr.press/v202/leviathan23a.html). Each round has up to three proposals and a bonus, following directly from the four-token horizon. Both preserve ordinary completion for all 62 entry states. At the empty prefix the expected number of outputs is 15/8 for independent draws and 41/12 for maximal coupling. The first value also follows from summing the probabilities of reaching each successive output. These expectations describe useful progress, with no assumption about wall time.

The negative control looks at the draft. It keeps the coupled output on a one and otherwise makes a fresh target draw. At the root this makes the chance of one equal to `1/2 + (1/2)(1/2) = 3/4`. The correct value is 1/2. The checker rejects the result. Use this fixture to test DC-009's visibility discipline. Extend the same finite checker with [block verification](https://arxiv.org/abs/2403.10444) using a genuine joint draft law. Compare expected output lengths and exact terminal masses. Fixed-candidate equality alone cannot reproduce that algorithm.

## Device handoff experiment

1. Extend the existing forced-round harness with a versioned plan record. Tie slot generation, retained inputs, pending work, next anchor and last-writer event to one consumable completion. Use the existing commit operation. A second standalone executor would introduce another state convention.
2. Force each mismatch and delivery boundary including cancellation before delivery. Cover cold prefill, restored prefix, indexer transitions and immediate reuse. Compare eight further ordinary steps, the continuation length specified in proposal §6.2, against fresh prefill of the same logical history. Consume the anchor exactly once. For terminal slots test discard and reuse instead of continuing an abandoned state.
3. Compare token IDs, positions, live ranges, GDN and convolution state, PLE history, staged taps, pending MTP work and random state where defined. Alter one retained row, poison a discarded row and delay a producer. Establish numerical tolerances from repeat controls before applying them.
4. Reproduce DC-006 with fixed slot membership, then vary grouping. Save the first unequal input, logit ranking, prefix and slot generation. Distinguish shape-dependent floating-point behavior from stale state. Only promote modes without unexplained violations and with every applicable negative control detected.

**Later** — Cross-device migration and arbitrary branching proposals need a larger state relation.

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-round-contracts-and-differential-state-verification.md)

[Tasks](tasks.md) · [Diary](reference/01-diary.md) · [DC-009](../DC-009--stateful-programs-across-inference-hooks/index.md) · [DC-010](../DC-010--compiling-bounded-continuations-for-the-gpu/index.md) · [DC-011](../DC-011--evaluating-adaptive-speculation-and-expert-cost/index.md) · [DC-012](../DC-012--live-inference-observatory-and-benchmark-replay/index.md)

## Results

[Qualification report and reproduction instructions](scripts/qualification.md). The finite laws and uninterrupted single-slot continuations agreed. Fresh-prefill and two-slot equivalence failed.
