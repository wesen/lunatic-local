---
Title: Adapting DFlash2 to the native Inkling target
Ticket: GB10-005
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: CLI and exact ID checks
    - Path: repo://crates/cuda/src/engine.rs
      Note: Single-device loader
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Shared draft engine
    - Path: repo://crates/cuda/src/runner.rs
      Note: |-
        Target, tap capture and commit
        Target feature commits and native draft dispatch
    - Path: repo://crates/serve/src/lib.rs
      Note: Explicit draft in the server
    - Path: repo://ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/00-weights.txt
      Note: Pinned model and all tensor shapes
ExternalSources: []
Summary: Add an explicit Inco DFlash2 drafter to native Inkling inference. Measure target agreement and effective progress against DSpark.
LastUpdated: 2026-12-13T19:54:48.330141932-05:00
WhatFor: ""
WhenToUse: ""
---
