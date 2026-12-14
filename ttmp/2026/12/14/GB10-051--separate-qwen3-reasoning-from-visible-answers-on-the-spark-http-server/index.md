---
Title: Separate Qwen3 reasoning from visible answers on the Spark HTTP server
Ticket: GB10-051
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Track Qwen3.6's duplicate answer and closing marker through the model prompt, decoder and HTTP event handling."
LastUpdated: 2026-12-14T16:12:07.890601549-05:00
WhatFor: ""
WhenToUse: ""
---

# Separate Qwen3 reasoning from visible answers on the Spark HTTP server

The GB10-050 rebase comparison captured a repeatable display defect. Replay the exact original requests before changing any renderer or parser. Keep generation behavior separate from text presentation and measure any effect on the throughput definition.
