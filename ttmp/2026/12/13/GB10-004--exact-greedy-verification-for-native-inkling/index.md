---
Title: Exact greedy verification for native Inkling
Ticket: GB10-004
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Find the first numerical divergence when the same target sees a single token or a speculative block. Check token IDs, state and latency after a repair."
LastUpdated: 2026-12-13T19:40:23.709847704-05:00
WhatFor: ""
WhenToUse: ""
---

# Exact greedy verification for native Inkling

Parent GB10-002. The starting engine revision is 327d51a. Timed runs and state probes have different binaries. Keep their logs separate.

- [Technical analysis and reproduction guide](analysis/01-where-single-row-and-speculative-inkling-predictions-diverge.md)
- [Investigation diary](reference/01-investigation-diary.md)
- [Source transformations, scripts and data](scripts/)
