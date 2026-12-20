---
Title: Request scoped application decoding programs
Ticket: DC-015
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Projected rows and absolute seeds
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Pure transforms and registry
    - Path: repo://crates/model/src/program_sample.rs
      Note: FP32 reference semantics
    - Path: repo://crates/serve/src/http.rs
      Note: Request admission and sampling controls
ExternalSources: []
Summary: "Bind a grammar and application policy at admission. Derive legal token sets from the committed prefix and qualify partial delivery against the same target."
LastUpdated: 2026-12-19T22:52:06.104807784-05:00
WhatFor: ""
WhenToUse: ""
---

# Request scoped application decoding programs

Bind a grammar and application policy at admission. Derive legal token sets from the committed prefix and qualify partial delivery against the same target.

## Work items

- Bind an authorized application policy and its revision at request admission with an explicit target contract
- Implement committed parser state, trial prefixes, legal token masks, stop handling and deterministic grammar fixtures
- Qualify ordinary and speculative decoding against the same constraints, including tool calls and partial delivery

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-request-scoped-application-decoding-programs.md) · [Tasks](tasks.md) · [Diary](reference/01-diary.md) · [Changelog](changelog.md)
