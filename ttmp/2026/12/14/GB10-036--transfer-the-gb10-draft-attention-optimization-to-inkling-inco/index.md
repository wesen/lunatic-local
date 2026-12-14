---
Title: Transfer the GB10 draft attention optimization to Inkling Inco
Ticket: GB10-036
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Test if the GB10-029 paired-query attention reduction also helps the noncausal five-layer Inco drafter used by Inkling-2-Mini.
LastUpdated: 2026-12-14T16:05:06.378525124-05:00
WhatFor: ""
WhenToUse: ""
---

# Transfer the GB10 draft attention optimization to Inkling Inco

A direct transfer test after working on Qwen4. Inco shares the head width, request block size and ring capacity. Its grouped-query ratio is four and every query sees all eight noise tokens. Keep its masks exact, share the compiled implementation and compare complete request costs including first-token latency.
