---
Title: Sample ownership and scheduling for simultaneous CUDA generation
Ticket: GB10-037
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http.rs
      Note: Seed parsing
    - Path: repo://crates/serve/src/lib.rs
      Note: Shared conversion and CUDA queue
ExternalSources: []
Summary: Keep the caller's RNG seed when assigning a request to a CUDA slot, and distinguish seeded sampling from floating-point batch effects.
LastUpdated: 2026-12-14T12:06:44.681042294-05:00
WhatFor: ""
WhenToUse: ""
---
