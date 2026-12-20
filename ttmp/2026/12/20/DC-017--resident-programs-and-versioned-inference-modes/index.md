---
Title: Resident programs and versioned inference modes
Ticket: DC-017
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Keep verified inference handlers resident and bind immutable mode revisions to private request state.
LastUpdated: 2026-12-20T11:15:59.3728373-05:00
WhatFor: Implementation, training and independent review of DC-017
WhenToUse: Before editing or validating this part of programmable inference
---

# Resident programs and versioned inference modes

Keep verified inference handlers resident and bind immutable mode revisions to private request state.

## Reading order

1. [Analysis, design and implementation guide](design-doc/01-implementation-guide-for-resident-programs-and-versioned-inference-modes.md)
2. [Tasks and acceptance criteria](tasks.md)
3. [Implementation diary](reference/01-diary.md)
4. [Change history](changelog.md)

## Dependencies

DC-017 defines residency and request ownership. DC-018 exposes those objects to the network. DC-019 produces their wire representation. DC-020 measures execution on the GPU. DC-021 composes separate invocations on the client.

## Project report

[Read the technical report in go-go-parc](https://github.com/go-go-golems/go-go-parc/blob/850b74e/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-017%20-%20Keeping%20inference%20programs%20resident%20across%20requests.md).
