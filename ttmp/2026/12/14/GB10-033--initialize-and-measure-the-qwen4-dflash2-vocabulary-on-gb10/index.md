---
Title: Initialize and measure the Qwen4 DFlash2 vocabulary on GB10
Ticket: GB10-033
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Separate the draft vocabulary initialization defect from its effect on speculative acceptance and optimize the useful rows under the same target."
LastUpdated: 2026-12-14T11:34:41.733676709-05:00
WhatFor: ""
WhenToUse: ""
---

# Initialize and measure the Qwen4 DFlash2 vocabulary on GB10

The current native DFlash2 selector projects 36,864 static rows plus 4,096 recent slots. Look at initialization of the unfilled suffix and the fact that only prompts enter the current ring. Record generated token coverage and complete output equality under representative public structured, reasoning, story, translation and code requests. Work on the existing shared selector. Keep Inkling's fixed prior separate.
