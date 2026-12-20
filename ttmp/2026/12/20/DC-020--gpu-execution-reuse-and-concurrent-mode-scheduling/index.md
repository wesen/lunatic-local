---
Title: GPU execution reuse and concurrent mode scheduling
Ticket: DC-020
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Measure scheduling and reuse compatible CUDA execution resources while keeping model state isolated.
LastUpdated: 2026-12-20T11:29:55.632438421-05:00
WhatFor: Implementation, training and independent review of DC-020
WhenToUse: Before editing or validating this part of programmable inference
---

# GPU execution reuse and concurrent mode scheduling

Measure scheduling and reuse compatible CUDA execution resources while keeping model state isolated.

## Reading order

1. [Analysis, design and implementation guide](design-doc/01-implementation-guide-for-gpu-execution-reuse-and-concurrent-mode-scheduling.md)
2. [Tasks and acceptance criteria](tasks.md)
3. [Implementation diary](reference/01-diary.md)
4. [Change history](changelog.md)

## Dependencies

DC-017 defines residency and request ownership. DC-018 exposes those objects to the network. DC-019 produces their wire representation. DC-020 measures execution on the GPU. DC-021 composes separate invocations on the client.

## Project report

[Read the technical report in go-go-parc](https://github.com/go-go-golems/go-go-parc/blob/df555bc/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-020%20-%20Measuring%20the%20cost%20of%20switching%20inference%20modes%20on%20a%20DGX%20Spark.md).
