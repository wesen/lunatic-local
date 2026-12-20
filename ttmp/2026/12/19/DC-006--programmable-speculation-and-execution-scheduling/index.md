---
Title: Programmable speculation and execution scheduling
Ticket: DC-006
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Let verified programs select eligible proposals, verification widths and scheduling actions with reproducible decision records."
LastUpdated: 2026-12-19T20:53:51.860581696-05:00
WhatFor: "The loaded baseline reproduces the recorded choices and passes device stop and replay tests. Policy swaps preserve request state."
WhenToUse: "Requires DC-004 and the event definitions in DC-005. Compare against DC-001 through DC-003."
---

# Programmable speculation and execution scheduling

Let verified programs select eligible proposals, verification widths and scheduling actions with reproducible decision records.

Requires DC-004 and the event definitions in DC-005. Compare against DC-001 through DC-003.

## Start here

- [Intern guide and API reference](design-doc/01-choosing-legal-speculative-actions-at-runtime.md)
- [Reproducible exercise](scripts/01-replay-choices.py)
- [Implementation tasks](tasks.md)
- [Engineering diary](reference/01-diary.md)
- [Changelog](changelog.md)

## Completion criteria

The loaded baseline reproduces the recorded choices and passes device stop and replay tests. Policy swaps preserve request state.

The implementation remains open. The guide distinguishes existing functions at 0a3d1c4 from proposed APIs.
