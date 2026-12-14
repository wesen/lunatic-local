---
Title: Seeded speculative Qwen4 sampling on GB10
Ticket: GB10-024
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Keep one random draw per output position while allowing the native Qwen4 drafter to suggest useful continuations."
LastUpdated: 2026-12-13T23:35:45.938850118-05:00
WhatFor: ""
WhenToUse: ""
---

# Seeded speculative Qwen4 sampling on GB10

Single-slot native Qwen4 with the pinned RadixArk target and DFlash2 draft on a GB10. Match plain sampling by taking the target draw at each absolute output offset and accepting a deterministic suggestion only where it equals the draw. Sampling filters and probability calculations remain in the current GPU sampler. The fixed public corpus also uses presence adjustment, tracked as a separate task.
