---
Title: Evaluate two-slot Qwen4 parity and throughput on one DGX Spark
Ticket: GB10-060
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Test whether the narrow GB10-031 improvement generalizes to other prompts without changing the ordinary single-user path."
LastUpdated: 2026-12-14T19:21:39.570343064-05:00
WhatFor: ""
WhenToUse: ""
---

# Evaluate two-slot Qwen4 parity and throughput on one DGX Spark

The two-slot proposal matched all 30 primary rows in the narrow GB10-031 control. Verify transfer to independent requests before considering a change in production policy. Keep wider configurations and multi-GPU dispatch outside the candidate gate.
