---
Title: Compile checked decoding rounds with CTK and Rust
Ticket: DC-002
Status: complete
Topics:
    - inference
    - compilers
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/host.rs
      Note: Native and generated plan selection
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Fused GPU execution
    - Path: repo://tools/decoding-compiler/calculus/ir.ts
      Note: Fixed candidate rewrite and translation validation
    - Path: repo://tools/decoding-compiler/compile.mjs
      Note: Decision analysis and Rust generation
ExternalSources: []
Summary: Compile a fixed-candidate round and its width policy into the existing Qwen4 execution path.
LastUpdated: 2026-12-19T20:15:29.730576702-05:00
WhatFor: ""
WhenToUse: ""
---

# Compile checked decoding rounds with CTK and Rust

Compile a fixed-candidate round and its width policy into the existing Qwen4 execution path.

Target the single-slot path in DC-001. Use tools/compiler-toolkit/packages/toolkit from the Git submodule to build the compiler offline under tools/decoding-compiler. Retain the fused CUDA graph as a single backend operation because splitting it would change the execution being measured.

## Completion criteria

The compiler rejects the negative examples, reproduces native decisions and preserves the qualified output and state behavior without a JavaScript runtime in the server.

[Tasks](tasks.md) · [Diary](reference/01-diary.md)
