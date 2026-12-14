---
Title: Predict repeated structures in native Qwen4 without changing target decoding
Ticket: GB10-030
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure whether the native Qwen4 suffix table can exploit repeated spans with predictable differences while preserving independent verification of every token."
LastUpdated: 2026-12-14T00:44:14.115741088-05:00
WhatFor: ""
WhenToUse: ""
---

# Predict repeated structures in native Qwen4 without changing target decoding

The current four- or three-token match can find an earlier sentence or record but copies changing fields verbatim. Compare continuations learned from earlier repetitions using only history available at inference time. Keep the measured benchmark as one of several independent controls.
