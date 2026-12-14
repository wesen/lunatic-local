---
Title: Verify the Inkling forward pass against independent checkpoint arithmetic
Ticket: GB10-046
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Use the published checkpoint and explicit numerical operations to evaluate disagreements independently of either fast decoder."
LastUpdated: 2026-12-14T13:39:53.941966961-05:00
WhatFor: ""
WhenToUse: ""
---

# Verify the Inkling forward pass against independent checkpoint arithmetic

## Scope

Use GB10-045’s fixed short token histories, prefill and single-token forward passes, and only the official native Inkling-2-Mini checkpoint. A numerical reference answers which target distribution an implementation approximates. GB10-047 separately checks user-visible answers.
