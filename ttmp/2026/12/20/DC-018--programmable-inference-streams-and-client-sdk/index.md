---
Title: Programmable inference streams and client SDK
Ticket: DC-018
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Serve authorized, multiplexed text and program streams through the generation queue and a Python client.
LastUpdated: 2026-12-20T11:29:55.649937071-05:00
WhatFor: Implementation, training and independent review of DC-018
WhenToUse: Before editing or validating this part of programmable inference
---

# Programmable inference streams and client SDK

Serve authorized, multiplexed text and program streams through the generation queue and a Python client.

## Reading order

1. [Analysis, design and implementation guide](design-doc/01-implementation-guide-for-programmable-inference-streams-and-client-sdk.md)
2. [Tasks and acceptance criteria](tasks.md)
3. [Implementation diary](reference/01-diary.md)
4. [Change history](changelog.md)

## Dependencies

DC-017 defines residency and request ownership. DC-018 exposes those objects to the network. DC-019 produces their wire representation. DC-020 measures execution on the GPU. DC-021 composes separate invocations on the client.

## Project report

[Read the technical report in go-go-parc](https://github.com/go-go-golems/go-go-parc/blob/f0f32e1/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-018%20-%20Streaming%20text%20and%20private%20program%20results%20from%20Qwen4.md).
