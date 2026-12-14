---
Title: Compare Inkling answer correctness with independent task checks on GB10
Ticket: GB10-047
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compare completed answers on deterministic tasks where correctness is independent of either inference runtime."
LastUpdated: 2026-12-14T13:39:56.666831804-05:00
WhatFor: ""
WhenToUse: ""
---

# Compare Inkling answer correctness with independent task checks on GB10

## Scope

Run the same greedily decoded chat questions through both engines. Confirm input-token identity. Use independent literal and semantic checks, including arithmetic, JSON, copying, and retrieval across the local attention window. Keep this separate from GB10-046 numerical fidelity and GB10-009 speed measurement.
