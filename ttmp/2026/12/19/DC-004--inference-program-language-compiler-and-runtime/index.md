---
Title: Inference program language compiler and runtime
Ticket: DC-004
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compile and attach a bounded observer to a running Qwen4 server, with admission checks and request-scoped revisions."
LastUpdated: 2026-12-19T20:52:17.774289864-05:00
WhatFor: "A local operator loads and replaces a width counter while a request stays on its original revision. All 303 fixture observations are accounted for."
WhenToUse: "Build on DC-002. This ticket supplies the shared runtime for DC-005 through DC-008."
---

# Inference program language compiler and runtime

Compile and attach a bounded observer to a running Qwen4 server, with admission checks and request-scoped revisions.

Build on DC-002. This ticket supplies the shared runtime for DC-005 through DC-008.

## Start here

- [Intern guide and API reference](design-doc/01-loading-verified-inference-programs-in-a-running-server.md)
- [Reproducible exercise](scripts/01-count-widths.mjs)
- [Implementation tasks](tasks.md)
- [Engineering diary](reference/01-diary.md)
- [Changelog](changelog.md)

## Completion criteria

A local operator loads and replaces a width counter while a request stays on its original revision. All 303 fixture observations are accounted for.

The implementation remains open. The guide distinguishes existing functions at 0a3d1c4 from proposed APIs.
