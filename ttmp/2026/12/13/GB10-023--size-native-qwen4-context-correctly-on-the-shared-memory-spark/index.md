---
Title: Size native Qwen4 context correctly on the shared memory Spark
Ticket: GB10-023
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Trace why two identical servers report different context capacities, then test the smallest reliable remedy.
LastUpdated: 2026-12-14T11:22:00.608381564-05:00
WhatFor: ""
WhenToUse: ""
---

# Size native Qwen4 context correctly on the shared memory Spark

This ticket follows the failed long request in GB10-020. Preserve the original trace. Inspect actual admitted length and enforce resource limits before making numerical comparisons.
