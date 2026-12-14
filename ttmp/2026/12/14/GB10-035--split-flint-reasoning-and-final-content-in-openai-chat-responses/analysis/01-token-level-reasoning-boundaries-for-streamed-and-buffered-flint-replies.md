---
Title: Token-level reasoning boundaries for streamed and buffered Flint replies
Ticket: GB10-035
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http.rs
      Note: Shared reply phases and both response modes
    - Path: repo://crates/serve/tests/pure.rs
      Note: Regression cases
    - Path: repo://crates/tokenizer/src/lib.rs
      Note: Exact control token lookup
ExternalSources: []
Summary: Return Flint answer text through content and optional model-generated reasoning separately in streaming and buffered chat.
LastUpdated: 2026-12-14T11:49:58.713401496-05:00
WhatFor: ""
WhenToUse: ""
---
