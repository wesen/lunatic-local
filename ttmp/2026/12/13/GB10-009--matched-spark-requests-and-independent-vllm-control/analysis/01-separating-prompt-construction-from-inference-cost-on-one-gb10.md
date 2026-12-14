---
Title: Separating prompt construction from inference cost on one GB10
Ticket: GB10-009
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/runner.rs
      Note: One-token and speculative histories
    - Path: repo://crates/serve/src/http.rs
      Note: Streaming channel boundary
    - Path: repo://crates/serve/src/lib.rs
      Note: Inkling effort renderer and extra stops
ExternalSources: []
Summary: Reconcile published and local Inkling requests, isolate the effect of template changes and compare model execution on the same Spark.
LastUpdated: 2026-12-13T20:58:39.794581682-05:00
WhatFor: ""
WhenToUse: ""
---
