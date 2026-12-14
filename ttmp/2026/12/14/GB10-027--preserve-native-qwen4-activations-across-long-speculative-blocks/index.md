---
Title: Preserve native Qwen4 activations across long speculative blocks
Ticket: GB10-027
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "The first previously unequal output has the same seed but different target logits."
LastUpdated: 2026-12-14T00:07:35.016038564-05:00
WhatFor: ""
WhenToUse: ""
---

# Preserve native Qwen4 activations across long speculative blocks

GB10-026 found that the target scores at position 5683 give different stochastic choices. Inspect supported native single-slot verification widths and causal state at identical IDs. Keep the original target as the reference and measure the cost of a fix. The independent sampler defects remain under GB10-026.
