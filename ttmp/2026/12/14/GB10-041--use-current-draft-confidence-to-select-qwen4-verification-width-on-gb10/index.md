---
Title: Use current draft confidence to select Qwen4 verification width on GB10
Ticket: GB10-041
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure whether current proposal confidence adds information beyond the recent number of accepted tokens on a single GB10."
LastUpdated: 2026-12-14T12:43:13.101165388-05:00
WhatFor: ""
WhenToUse: ""
---

# Use current draft confidence to select Qwen4 verification width on GB10

Restrict this study to single-slot sampled Qwen4 DFlash2 verification. Unchanged target samples and output IDs are required. Longer periodic proposals and the attention transition stay intact. Costs come from GB10-028, candidate rows from GB10-034.
