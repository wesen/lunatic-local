---
Title: Reuse native Qwen4 CUDA prompt state and verify all Spark chat profiles
Ticket: GB10-061
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Preserve reusable prompt state across single-user CUDA chat requests and verify the decision surfaces.
LastUpdated: 2026-12-14T20:31:15.419077215-05:00
WhatFor: ""
WhenToUse: ""
---

# Reuse native Qwen4 CUDA prompt state and verify all Spark chat profiles

The Qwen4 native loader resets the active sequence every turn. Reuse a verified prefix with the original arithmetic. Exercise all five deployment profiles on one Spark. Keep decision scoring and generation on the same target.
