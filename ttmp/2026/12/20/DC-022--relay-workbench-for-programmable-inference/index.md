---
Title: Relay workbench for programmable inference
Ticket: DC-022
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Edit and reload inference modes while running a scoped coding agent on Qwen4."
LastUpdated: 2026-12-20T13:58:17.659516224-05:00
WhatFor: "Design, implementation and verification of the local Relay workbench"
WhenToUse: "When extending the editor, coding tools, engine integration or inspector"
---

# Relay workbench for programmable inference

A local coding chat binds a resident inference mode at the start of each turn. The operator edits the source in the browser or in an external editor. The agent works in a separate project.

- [Intern guide](design-doc/01-implementation-guide-for-the-relay-inference-workbench.md)
- [Implementation diary](reference/01-diary.md)
- [Tasks](tasks.md) and [change history](changelog.md)
