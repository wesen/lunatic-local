---
Title: Parallelize Qwen4 DFlash2 ring attention on GB10
Ticket: GB10-029
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Shorten Qwen4 draft attention by splitting the ring across cooperating threads. Confirm the final choices of the independent target.
LastUpdated: 2026-12-14T10:44:31.882004699-05:00
WhatFor: ""
WhenToUse: ""
---

# Parallelize Qwen4 DFlash2 ring attention on GB10

The GB10-028 trace found five ring attention calls consuming more than six milliseconds per iteration at a full window. This ticket measures one kernel in isolation and then repeats the verification workload with the winning implementation.
