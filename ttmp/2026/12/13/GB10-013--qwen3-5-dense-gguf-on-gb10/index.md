---
Title: Qwen3.5 dense GGUF on GB10
Ticket: GB10-013
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Validate the 4B dense hybrid on the same Spark, quantify representative operations and distinguish shared CUDA behavior from model-specific work.
LastUpdated: 2026-12-14T11:26:14.605882809-05:00
WhatFor: ""
WhenToUse: ""
---

# Qwen3.5 dense GGUF on GB10

Use the pinned Q4_K_M file in GB10-011 and the existing CUDA command line clients. This ticket covers one GPU, a single user, greedy generation and the hybrid attention and recurrent prefix paths. Record exact input, cache status, outputs and timings separately for each test. Reopen the relevant work if a shared optimization can be measured on a second family.
