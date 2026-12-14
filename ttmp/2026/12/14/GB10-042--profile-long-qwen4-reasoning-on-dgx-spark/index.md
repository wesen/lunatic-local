---
Title: Profile long Qwen4 reasoning on DGX Spark
Ticket: GB10-042
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure long reasoning work at growing context with a fixed AIME request, then choose an optimization using observed cost and acceptance."
LastUpdated: 2026-12-14T12:55:18.584780011-05:00
WhatFor: ""
WhenToUse: ""
---

# Profile long Qwen4 reasoning on DGX Spark

The two long math problems take 71.7% of GB10-022. This investigation measures how delivered intervals, accepted proposals and elapsed time vary as the same response grows. Compare sampled runs under the public cap and keep instrumented GPU times separate from clean throughput. The scientific record contains the selected source revisions and replay commands.
