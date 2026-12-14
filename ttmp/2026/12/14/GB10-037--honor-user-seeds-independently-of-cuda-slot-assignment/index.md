---
Title: Honor user seeds independently of CUDA slot assignment
Ticket: GB10-037
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Keep the caller's RNG seed when assigning a request to a CUDA slot, and distinguish seeded sampling from floating-point batch effects.
LastUpdated: 2026-12-14T15:01:02.086809193-05:00
WhatFor: ""
WhenToUse: ""
---

# Honor user seeds independently of CUDA slot assignment

The HTTP parser already provides a seed for each sampled request. The CUDA queue adds a second transformation depending on physical slot and admission order. Prove and fix that transformation without changing the sampler or making unsupported claims about cross-engine outputs.
