---
Title: Where single row and speculative Inkling predictions diverge
Ticket: GB10-004
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: Greedy verification fixtures
    - Path: repo://crates/cuda/cu/inkling2_attn.cu
      Note: Row and reduction indexing
    - Path: repo://crates/cuda/src/runner.rs
      Note: Single slot attention dispatch and regression test
    - Path: repo://ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/06-check.txt
      Note: Cross-run bit and token validation
ExternalSources: []
Summary: Find the first numerical divergence when the same target sees a single token or a speculative block. Check token IDs, state and latency after a repair.
LastUpdated: 2026-12-13T19:40:23.901409303-05:00
WhatFor: ""
WhenToUse: ""
---
