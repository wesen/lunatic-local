---
Title: Measure adaptive verification and expert costs on Spark
Ticket: DC-003
Status: active
Topics:
    - inference
    - cuda
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compare confidence and expert-aware policies with the native and generated baselines on complete requests."
LastUpdated: 2026-12-19T19:57:33.780734237-05:00
WhatFor: ""
WhenToUse: ""
---

# Measure adaptive verification and expert costs on Spark

Compare confidence and expert-aware policies with the native and generated baselines on complete requests.

Use DC-001 workloads and DC-002 policies on the single-slot Spark path. Vary the four-versus-eight decision first and preserve the existing history extensions and clamping. Historical replay fixes the starting positions, so it cannot measure end-to-end throughput.

## Completion criteria

Publish the paired results and a deployment recommendation even if the new policies lose.

[Tasks](tasks.md) · [Diary](reference/01-diary.md)
