---
Title: Routed Qwen3.6 experts on the GB10 CUDA path
Ticket: GB10-016
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Bring Qwen3.6-35B-A3B into the GB10 matrix. Check dense and routed Qwen paths independently using one device and the pinned model.
LastUpdated: 2026-12-14T00:26:50.220701867-05:00
WhatFor: ""
WhenToUse: ""
---

# Routed Qwen3.6 experts on the GB10 CUDA path

The existing CUDA qwen35 branch loads dense blocks. The qwen35moe family has a shared recurrent and attention structure with a separate expert feed-forward path. Reuse the model's current CPU definition and any suitable CUDA operations, with a small independent test of each inferred layout. Start with TP1 and the source checkpoint from GB10-011. Record any additional significant optimization as its own ticket.
