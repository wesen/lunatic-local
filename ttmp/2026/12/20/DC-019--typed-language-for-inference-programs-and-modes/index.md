---
Title: Typed language for inference programs and modes
Ticket: DC-019
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Compile typed inference programs and mode declarations to the existing verified handler instruction set.
LastUpdated: 2026-12-20T11:29:55.409883002-05:00
WhatFor: Implementation, training and independent review of DC-019
WhenToUse: Before editing or validating this part of programmable inference
---

# Typed language for inference programs and modes

Compile typed inference programs and mode declarations to the existing verified handler instruction set.

## Reading order

1. [Analysis, design and implementation guide](design-doc/01-implementation-guide-for-typed-language-for-inference-programs-and-modes.md)
2. [Tasks and acceptance criteria](tasks.md)
3. [Implementation diary](reference/01-diary.md)
4. [Change history](changelog.md)

## Dependencies

DC-017 defines residency and request ownership. DC-018 exposes those objects to the network. DC-019 produces their wire representation. DC-020 measures execution on the GPU. DC-021 composes separate invocations on the client.

## Project report

[Read the technical report in go-go-parc](https://github.com/go-go-golems/go-go-parc/blob/3c9eb36/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-019%20-%20Compiling%20a%20typed%20language%20for%20inference%20hooks.md).
