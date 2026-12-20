---
Title: Stateful programs across inference hooks
Ticket: DC-009
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Selection and resolved history boundaries
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Program state, registry and request snapshots
    - Path: repo://tools/decoding-compiler/programs.mjs
      Note: Frontend and source-level capabilities
    - Path: repo://ttmp/2026/12/19/DC-013--round-contracts-and-differential-state-verification/scripts/01-coupling.mjs
      Note: Negative control for hidden outcomes
ExternalSources: []
Summary: "Let one verified program observe a resolved round and use that observation to choose a later legal action. Compare its cost and visibility with the same policy written in Rust."
LastUpdated: 2026-12-19T22:29:07.582453795-05:00
WhatFor: ""
WhenToUse: ""
---

# Stateful programs across inference hooks

Let one verified program observe a resolved round and use that observation to choose a later legal action. Compare its cost and visibility with the same policy written in Rust.

## Research question

Can a request adapt to previous outcomes while preserving the reference sampler and keeping tentative GPU work private? Proposal §§3.3 and 4.6 require a policy to be valid given the information it can actually observe. [Pie](https://arxiv.org/abs/2510.24051) motivates placing application logic close to inference. [gpu_ext](https://arxiv.org/abs/2512.12615) motivates a restricted policy interface. Neither system supplies a decoding equivalence proof. These are architectural comparisons.

## Domain and implementation

Begin with single-slot CUDA text requests and the deterministic draft interface qualified by DC-013. The current `Session` stores a separate `Frame` beside each attachment. A counter can persist within a revision, but a selector cannot read a different observer's private frame. Extend the registry with an atomic bundle revision. Bind both handlers to one typed request store. Keep revision-wide counters separate from values a controller may read. A change of model, observation contract or state schema needs a new identity.

```text
after resolution      publish retained matches and elapsed time
before next choice    read the previous completed record
                      compute predicted committed tokens per unit time
                      return an action from the current menu
on terminal discard   retire request state
```

Implement the same history estimate in the loaded policy and the existing host governor. Let the second handler maintain a histogram of observed latency per applied width. Allow updates at a resolved boundary. Keep `before_sample` pure. A candidate-specific predicate may be used only under a verifier valid conditional on that candidate. The DC-013 script demonstrates why an unrestricted shared map is unsafe for sampling semantics.

## Experiment and decision

A single Rust callback is the simplest implementation and gives the cost reference. Replay the same ordered decisions with no observer, independent counters, a shared bundle in shadow mode and the active bundle. Compare choices and state versions before measuring elapsed overhead. Exercise replacement while a request is queued, full acceptance, disagreement, early stop and a new request using the same slot. Forbid reads of unresolved outcomes and fail a fixture that tries to persist them. Report per-request storage, callback p95, control time and delivered throughput in DC-012. Use the proposal's E2 overhead criterion only for equivalent actions.

**Later** — Cross-request adaptive routing requires a declared shared-state consistency model and a separate comparison across concurrent requests.

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-stateful-programs-across-inference-hooks.md)

[Tasks](tasks.md) · [Diary](reference/01-diary.md) · [DC-010](../DC-010--compiling-bounded-continuations-for-the-gpu/index.md) · [DC-011](../DC-011--evaluating-adaptive-speculation-and-expert-cost/index.md) · [DC-012](../DC-012--live-inference-observatory-and-benchmark-replay/index.md) · [DC-013](../DC-013--round-contracts-and-differential-state-verification/index.md)
