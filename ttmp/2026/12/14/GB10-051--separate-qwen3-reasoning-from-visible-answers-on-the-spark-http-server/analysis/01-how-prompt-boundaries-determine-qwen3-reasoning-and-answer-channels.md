---
Title: How prompt boundaries determine Qwen3 reasoning and answer channels
Ticket: GB10-051
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http.rs
      Note: Prompt selection and shared stream decoder
    - Path: repo://crates/serve/src/lib.rs
      Note: Qwen assistant suffix
    - Path: repo://crates/serve/tests/pure.rs
      Note: Byte tokenizer and channel regression cases
ExternalSources: []
Summary: Track Qwen3.6's duplicate answer and closing marker through the model prompt, decoder and HTTP event handling.
LastUpdated: 2026-12-14T16:12:08.765850939-05:00
WhatFor: ""
WhenToUse: ""
---
