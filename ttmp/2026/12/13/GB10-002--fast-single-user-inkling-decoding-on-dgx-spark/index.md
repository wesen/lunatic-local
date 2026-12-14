---
Title: Fast single user Inkling decoding on DGX Spark
Ticket: GB10-002
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: ""
LastUpdated: 2026-12-13T19:27:15.26348394-05:00
WhatFor: ""
WhenToUse: ""
---

# Fast single user Inkling decoding on DGX Spark

The work starts with native module selection and exact greedy verification, then integrates the Inco draft model and measures whether it improves single-user speed. See the [implementation guide](design-doc/01-implementing-and-measuring-speculative-inkling-inference-on-gb10.md), [running benchmark record](reference/02-running-benchmark-and-experiment-record.md) and [diary](reference/01-investigation-diary.md). Feature tickets hold their own scripts and raw data.
