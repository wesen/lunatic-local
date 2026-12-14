---
Title: Why Inkling evaluation disagrees with sequential decode on the synthetic checkpoint
Ticket: GB10-057
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/kernels/src/inkling.rs
      Note: Sparse shader IDs
    - Path: repo://crates/kernels/tests/inkling_ops.rs
      Note: NaN tail sentinel
    - Path: repo://crates/model/tests/all_models_23_quants.rs
      Note: Mixed model parity fixture
    - Path: repo://crates/vk/shaders/gemv_q8.comp
      Note: Rows per subgroup
    - Path: repo://crates/vk/src/pipe.rs
      Note: Shader specialization map construction
ExternalSources: []
Summary: Audit Inkling's CPU, sequential, batched and prefill arithmetic after the clean workspace test exposed low cosine agreement.
LastUpdated: 2026-12-14T18:08:43.270789085-05:00
WhatFor: ""
WhenToUse: ""
---
