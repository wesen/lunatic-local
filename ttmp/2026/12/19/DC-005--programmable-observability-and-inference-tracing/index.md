---
Title: Programmable observability and inference tracing
Ticket: DC-005
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Expose inference events to read-only programs with bounded aggregation, loss reporting and live inspection."
LastUpdated: 2026-12-19T20:53:15.529203202-05:00
WhatFor: "An operator can distinguish requested work, executed work, callbacks and visible output, and can measure the overhead of doing so."
WhenToUse: "Requires DC-004. DC-008 supplies device-side expert observations. Host replay and delivery instrumentation can proceed first."
---

# Programmable observability and inference tracing

Expose inference events to read-only programs with bounded aggregation, loss reporting and live inspection.

Requires DC-004. DC-008 supplies device-side expert observations. Host replay and delivery instrumentation can proceed first.

## Start here

- [Intern guide and API reference](design-doc/01-measuring-inference-with-attachable-probes.md)
- [Reproducible exercise](scripts/01-audit-rounds.py)
- [Implementation tasks](tasks.md)
- [Engineering diary](reference/01-diary.md)
- [Changelog](changelog.md)

## Completion criteria

An operator can distinguish requested work, executed work, callbacks and visible output, and can measure the overhead of doing so.

The implementation remains open. The guide distinguishes existing functions at 0a3d1c4 from proposed APIs.
