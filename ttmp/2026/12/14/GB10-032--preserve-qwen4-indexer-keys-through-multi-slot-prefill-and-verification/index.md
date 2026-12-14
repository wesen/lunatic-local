---
Title: Preserve Qwen4 indexer keys through multi-slot prefill and verification
Ticket: GB10-032
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Keep raw indexer keys distinct until the completed pools consume them, including speculative rows in a physical slot."
LastUpdated: 2026-12-14T10:59:28.492400969-05:00
WhatFor: ""
WhenToUse: ""
---

# Preserve Qwen4 indexer keys through multi-slot prefill and verification

Native CUDA Qwen4 stores raw indexer keys in a per-layer, per-slot ring before pooling them. Address concurrency during prefill and speculative launches independently of target rounding and HTTP scheduling in GB10-031. Use existing layouts and the ordinary single-row result as a control.
