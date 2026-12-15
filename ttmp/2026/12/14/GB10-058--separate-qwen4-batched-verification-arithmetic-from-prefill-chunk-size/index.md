---
Title: Separate Qwen4 batched verification arithmetic from prefill chunk size
Ticket: GB10-058
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Keep the GB10 Qwen4 batched decode reduction independent of a prefill-only buffer limit.
LastUpdated: 2026-12-14T19:46:32.425399295-05:00
WhatFor: ""
WhenToUse: ""
---

# Separate Qwen4 batched verification arithmetic from prefill chunk size

GB10-043 established the verification row bound. A controlled third-round test then exposed different target choices under the same forced proposals when only the prefill chunk changed. This ticket follows the shared hyper-connection down projection from allocation to launch on GB10. It holds token histories and active batch sizes fixed, preserves the default schedule where possible and measures the cost in allocated bytes and actual execution.
