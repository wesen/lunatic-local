---
Title: Designing and verifying CUDA inference for Qwen35MoE GGUF
Ticket: GB10-016
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/flint_ops.cu
      Note: Selection, sigmoid gate and residual sum
    - Path: repo://crates/cuda/src/qsc_cuda.rs
      Note: Routing scratch and expert dispatch
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Shared and routed CUDA execution
    - Path: repo://crates/cuda/tests/tp2_qwen35_parity.rs
      Note: Oracle, storage and sharding checks
    - Path: repo://crates/model/src/qwen35.rs
      Note: |-
        Shared configuration and CPU reference
        Shared GGUF config and CPU reference
ExternalSources: []
Summary: Bring Qwen3.6-35B-A3B into the GB10 matrix. Check dense and routed Qwen paths independently using one device and the pinned model.
LastUpdated: 2026-12-13T22:15:45.63960664-05:00
WhatFor: ""
WhenToUse: ""
---
