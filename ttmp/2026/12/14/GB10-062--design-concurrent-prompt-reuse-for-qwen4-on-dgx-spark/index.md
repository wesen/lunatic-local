---
Title: Design concurrent prompt reuse for Qwen4 on DGX Spark
Ticket: GB10-062
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Design and review concurrent prompt reuse for the native Qwen4 CUDA server.
LastUpdated: 2026-12-14T21:05:48.094742721-05:00
WhatFor: ""
WhenToUse: ""
---

# Design concurrent prompt reuse for Qwen4 on DGX Spark

This ticket delivers an implementation design. It leaves the deployed server, Pi settings and CUDA code unchanged. Create separate implementation tickets for the milestones in the guide.

- Read the [intern guide](design-doc/01-concurrent-prompt-reuse-for-qwen4-on-dgx-spark.md) first.
- Reproduce the policy experiment and the independent reading review with the [experiment record](reference/02-experiment-log-and-review-results.md).
- Follow the [investigation diary](reference/01-investigation-diary.md) for decisions and review history.

## Reading and delivery

The [question map](reference/02-experiment-log-and-review-results.md#p03-compare-the-two-readings-and-resolve-questions) connects the [first reading](scripts/06-reader.txt) and [source review](scripts/08-source.txt) to the revised sections. The [go-go-parc project report](https://github.com/go-go-golems/go-go-parc/blob/f2fb10c93f48addfd448d3e87eab9bf3be3dd69d/Projects/2026/12/14/PROJECT%20REPORT%20-%20GB10-062%20-%20Concurrent%20prompt%20reuse%20for%20Qwen4%20on%20DGX%20Spark.md) contains the same article. The reMarkable cloud copy is `/ai/2026/12/14/GB10-062/GB10-062 Concurrent Prompt Reuse for Qwen4.pdf`.
