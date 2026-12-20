---
Title: GPU execution reuse and concurrent mode scheduling
Ticket: DC-020
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure scheduling and reuse compatible CUDA execution resources while keeping model state isolated."
LastUpdated: 2026-12-20T11:02:19.244173433-05:00
WhatFor: "Implementation, training and independent review of DC-020"
WhenToUse: "Before editing or validating this part of programmable inference"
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
