---
Title: The cost of a verification round as a Qwen4 response grows
Ticket: GB10-042
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Direct verifier and synchronized state advance
    - Path: repo://ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/11-budget.txt
      Note: Time budget from the public replay
ExternalSources: []
Summary: Measure long reasoning work at growing context with a fixed AIME request, then choose an optimization using observed cost and acceptance.
LastUpdated: 2026-12-14T12:55:19.031619268-05:00
WhatFor: ""
WhenToUse: ""
---
