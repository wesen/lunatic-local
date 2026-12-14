---
Title: Testing greedy Inkling answers across native CUDA and vLLM
Ticket: GB10-047
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/runner.rs
      Note: Native generation and stop callback
    - Path: repo://ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/00-cases.json
      Note: Frozen independent keys
    - Path: repo://ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/02-score.py
      Note: Primary and secondary metrics
ExternalSources: []
Summary: Compare completed answers on deterministic tasks where correctness is independent of either inference runtime.
LastUpdated: 2026-12-14T13:39:56.976532639-05:00
WhatFor: ""
WhenToUse: ""
---
