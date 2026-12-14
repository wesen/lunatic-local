---
Title: Restore Inkling DFlash2 across reused prompt prefixes
Ticket: GB10-018
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Reduce repeated long-prompt cost without changing the native draft or accepted tokens.
LastUpdated: 2026-12-13T23:20:15.732362096-05:00
WhatFor: ""
WhenToUse: ""
---

# Restore Inkling DFlash2 across reused prompt prefixes

GB10-012 found a correct answer with two seconds of avoidable prefill on a 6,956-token follow-up. The DFlash2 KV rings live outside the target slot. Measure the data needed to reuse both models safely on a single GB10. Trace and test the reported cache usage against the prefix actually restored.
