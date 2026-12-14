---
Title: Inkling prefill and long context release checks
Ticket: GB10-012
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Verify the optimized release against long input, sliding-window and reset cases using the same device.
LastUpdated: 2026-12-13T22:58:19.875342591-05:00
WhatFor: ""
WhenToUse: ""
---

# Inkling prefill and long context release checks

Complement the short prompt measurements in GB10-008 and GB10-009 with the existing perf_inkling synthetic prefill and retrieval experiments. Check a long real tokenized text request in the shared HTTP matrix. State the request size and distinguish the measurement clocks.
