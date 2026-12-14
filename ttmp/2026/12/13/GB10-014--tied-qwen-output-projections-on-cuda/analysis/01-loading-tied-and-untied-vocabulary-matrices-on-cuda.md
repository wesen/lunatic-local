---
Title: Loading tied and untied vocabulary matrices on CUDA
Ticket: GB10-014
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Select the original GGUF tensor before loading either vocabulary layout
    - Path: repo://crates/cuda/tests/tp2_qwen35_parity.rs
      Note: Shared oracle exercise for both layouts
    - Path: repo://crates/model/src/qwen35.rs
      Note: CPU contract and output_weight_name
ExternalSources: []
Summary: Fix the missing output tensor on dense Qwen checkpoints whose vocabulary projection uses the input table.
LastUpdated: 2026-12-13T22:02:36.723401255-05:00
WhatFor: ""
WhenToUse: ""
---
