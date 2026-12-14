---
Title: Diagnosing and correcting multi-request Qwen4 target state on GB10
Ticket: GB10-031
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Native slot selection and verifier
    - Path: repo://crates/serve/src/lib.rs
      Note: CUDA admission and seed handling
    - Path: repo://ttmp/2026/12/14/GB10-031--reconcile-native-qwen4-cuda-decoding-across-request-slots/scripts/00-probe.rs
      Note: Reproducible worker calls
ExternalSources: []
Summary: Trace the first differing target state in the native Qwen4 CUDA service and validate concurrent requests.
LastUpdated: 2026-12-14T10:47:18.582617588-05:00
WhatFor: ""
WhenToUse: ""
---
