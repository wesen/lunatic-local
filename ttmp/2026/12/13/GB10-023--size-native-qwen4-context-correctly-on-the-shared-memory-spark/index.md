---
Title: Size native Qwen4 context correctly on the shared memory Spark
Ticket: GB10-023
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Trace why two identical servers report different context capacities, then test the smallest reliable remedy."
LastUpdated: 2026-12-13T22:58:11.671175186-05:00
WhatFor: ""
WhenToUse: ""
---

# Size native Qwen4 context correctly on the shared memory Spark

This ticket follows the failed long request in GB10-020. Preserve the original trace. Inspect actual admitted length and enforce resource limits before making numerical comparisons.
