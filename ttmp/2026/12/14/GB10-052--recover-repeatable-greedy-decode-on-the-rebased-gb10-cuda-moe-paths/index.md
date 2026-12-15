---
Title: Recover repeatable greedy decode on the rebased GB10 CUDA MoE paths
Ticket: GB10-052
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Test numerical stability and causal effects of the release update on two mixture-of-experts models.
LastUpdated: 2026-12-14T19:35:17.434709865-05:00
WhatFor: ""
WhenToUse: ""
---

# Recover repeatable greedy decode on the rebased GB10 CUDA MoE paths

GB10-050 measured divergent hashes between repeated runs of the same binary. Use the matched v0.4.5/v0.4.7 server logs as the starting point. Classify changes across builds separately from changes within one build, and keep both speed and correctness measurements.
