---
Title: Presence penalties in sampled native Qwen4 generation on GB10
Ticket: GB10-025
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Match the public Qwen4 sampler’s presence term across ordinary and speculative generation."
LastUpdated: 2026-12-13T23:55:10.508532025-05:00
WhatFor: ""
WhenToUse: ""
---

# Presence penalties in sampled native Qwen4 generation on GB10

Apply the existing OpenAI presence_penalty field on the requested positive-temperature single-user native Qwen4 path for the GB10 workload. Match the generated-only history of the reference benchmark. Use distinct histories per request, ensure the sampler can never read a rejected future, and leave the zero-penalty fast path intact. The benchmark sets frequency_penalty to zero.
