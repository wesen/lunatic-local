---
Title: Programmable inference diagnostics and flight recording
Ticket: DC-014
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Post-resolution measurements
    - Path: repo://crates/inference-programs/src/control.rs
      Note: Private operator socket
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Event queue and request frame
    - Path: repo://tools/decoding-compiler/programs.mjs
      Note: Verified recorder instructions
ExternalSources: []
Summary: "Record bounded histories of resolved DFlash rounds and publish them on an operator-defined condition. Measure the cost, the retained evidence and every loss."
LastUpdated: 2026-12-19T22:52:05.757139378-05:00
WhatFor: ""
WhenToUse: ""
---

# Programmable inference diagnostics and flight recording

Record bounded histories of resolved DFlash rounds and publish them on an operator-defined condition. Measure the cost, the retained evidence and every loss.

## Work items

- Define bounded per-request recording with conditional capture, trigger reasons and explicit loss accounting on the private operator socket
- Check DFlash resolution invariants and expose measured work, anomalies, delivery gaps and cost counters without changing inference
- Exercise overflow, cancellation, revision replacement and fault controls and measure disabled, armed and triggered overhead on Spark

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-programmable-inference-diagnostics-and-flight-recording.md) · [Tasks](tasks.md) · [Diary](reference/01-diary.md) · [Changelog](changelog.md)
