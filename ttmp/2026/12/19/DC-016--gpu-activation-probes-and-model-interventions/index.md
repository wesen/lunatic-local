---
Title: GPU activation probes and model interventions
Ticket: DC-016
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_moe_sm120.cu
      Note: Validated device reductions and routing
    - Path: repo://crates/cuda/src/params.rs
      Note: Kernel ABI
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Activation lifetimes and graph bindings
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Pinned readout and stream synchronization
ExternalSources: []
Summary: "Expose bounded GPU activation summaries and evaluate authorized interventions with isolated caches and matched controls."
LastUpdated: 2026-12-19T22:52:06.420035163-05:00
WhatFor: ""
WhenToUse: ""
---

# GPU activation probes and model interventions

Expose bounded GPU activation summaries and evaluate authorized interventions with isolated caches and matched controls.

## Work items

- Define read-only activation summaries and explicit intervention capabilities with shape and resource bounds
- Instrument GPU reductions and versioned interventions for steering, layer and expert experiments with cache isolation
- Measure zero adjustment, perturbation, restore, output changes and performance against matched hardware controls

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-gpu-activation-probes-and-model-interventions.md) · [Tasks](tasks.md) · [Diary](reference/01-diary.md) · [Changelog](changelog.md)
