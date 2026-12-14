---
Title: Matched Spark requests and independent vLLM control
Ticket: GB10-009
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Reconcile published and local Inkling requests, isolate the effect of template changes and compare model execution on the same Spark.
LastUpdated: 2026-12-13T22:26:33.039699335-05:00
WhatFor: ""
WhenToUse: ""
---

# Matched Spark requests and independent vLLM control

GB10-006 keeps the production request comparison. This ticket tests how much the chat template, target numerics, speculation and timing boundary change the result. Keep candidate configuration changes out of the shipped renderer.
