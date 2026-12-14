---
Title: Split Flint reasoning and final content in OpenAI chat responses
Ticket: GB10-035
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Return Flint answer text through content and optional model-generated reasoning separately in streaming and buffered chat.
LastUpdated: 2026-12-14T13:42:56.185367426-05:00
WhatFor: ""
WhenToUse: ""
---

# Split Flint reasoning and final content in OpenAI chat responses

GB10-017 measured a correct final answer inside a string with an explicit leading reasoning span. Reuse the existing decoder for both modes and preserve stops and accounting. Constrain this change to OpenAI chat on a Flint model. Leave raw completions and generation alone.
