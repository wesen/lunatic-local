---
Title: Measure adaptive verification and expert costs on Spark
Ticket: DC-003
Status: complete
Topics:
    - inference
    - cuda
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/rounds.rs
      Note: Live comparison arms
    - Path: repo://crates/cuda/src/host.rs
      Note: Expected progress and relative cost
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Graph bindings for confidence
    - Path: repo://tools/decoding-compiler/routes.json
      Note: GB10-028 parameter estimates
    - Path: repo://ttmp/2026/12/19/DC-003--measure-adaptive-verification-and-expert-costs-on-spark/scripts/00-fit.py
      Note: Rebuild route model from historical traces
ExternalSources: []
Summary: Compare confidence and expert-aware policies with the native and generated baselines on complete requests.
LastUpdated: 2026-12-19T20:26:29.304850724-05:00
WhatFor: ""
WhenToUse: ""
---

# Measure adaptive verification and expert costs on Spark

Compare confidence and expert-aware policies with the native and generated baselines on complete requests.

Use DC-001 workloads and DC-002 policies on the single-slot Spark path. Vary the four-versus-eight decision first and preserve the existing history extensions and clamping. Historical replay fixes the starting positions, so it cannot measure end-to-end throughput.

## Completion criteria

Publish the paired results and a deployment recommendation even if the new policies lose.

[Tasks](tasks.md) · [Diary](reference/01-diary.md)

## Outcome

Keep the native default. The corrected panel matched 90 of 90 token streams, including 30 warmups. Confidence improved aggregate delivered throughput by 2.26% on six measured requests per arm. Expert predictors made identical choices to one another and added no gain over confidence. The pilot failed the schedule comparison and is excluded. See [measurements](scripts/summary.txt), [reproduction](scripts/01-reproduce.sh) and [pilot diagnosis](reference/01-diary.md).
