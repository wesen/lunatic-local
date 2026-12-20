---
Title: Relay workbench for programmable inference
Ticket: DC-022
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Edit and reload inference modes while running a scoped coding agent on Qwen4.
LastUpdated: 2026-12-20T14:31:03.732111869-05:00
WhatFor: Design, implementation and verification of the local Relay workbench
WhenToUse: When extending the editor, coding tools, engine integration or inspector
---

# Relay workbench for programmable inference

A local coding chat binds a resident inference mode at the start of each turn. The operator edits the source in the browser or in an external editor. The agent works in a separate project.

- [Intern guide](design-doc/01-implementation-guide-for-the-relay-inference-workbench.md)
- [Implementation diary](reference/01-diary.md)
- [Tasks](tasks.md) and [change history](changelog.md)

## Project report

[Read the technical report in go-go-parc](https://github.com/go-go-golems/go-go-parc/blob/a908b11/Projects/2026/12/20/PROJECT%20REPORT%20-%20DC-022%20-%20Editing%20and%20measuring%20live%20inference%20programs%20in%20Relay.md).
