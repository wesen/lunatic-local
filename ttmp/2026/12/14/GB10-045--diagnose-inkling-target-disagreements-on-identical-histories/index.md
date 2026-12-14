---
Title: Diagnose Inkling target disagreements on identical histories
Ticket: GB10-045
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Check how often and why Inkling targets differ when both engines consume precisely the same tokens."
LastUpdated: 2026-12-14T13:32:36.525828401-05:00
WhatFor: ""
WhenToUse: ""
---

# Diagnose Inkling target disagreements on identical histories

## Question

GB10-009 matched all 3,870 prompt tokens and found one matching digest among forty longer completions. An equality check between our two decode paths is not an independent target check. Use controlled, fixed histories, weight and tokenizer fingerprints, logit ranks and margin measurements to decide whether an engine error is plausible. Retain exact commands, raw evidence and individual adverse cases.
