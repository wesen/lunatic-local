---
Title: Reconcile native Qwen4 CUDA decoding across request slots
Ticket: GB10-031
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Trace the first differing target state in the native Qwen4 CUDA service and validate concurrent requests."
LastUpdated: 2026-12-14T10:47:18.331766202-05:00
WhatFor: ""
WhenToUse: ""
---

# Reconcile native Qwen4 CUDA decoding across request slots

GB10-020 recorded a change in a greedy code completion with two active requests. Use the public native Qwen4 target and its DFlash2 artifact, single GPU and fixed templates. Compare serial batch, occupied slots, permutations and reset behavior. Ordinary target outputs and per-position state are the references. Keep the investigation independent of long workload timing. Track separate architectures in their own implementation tickets.
