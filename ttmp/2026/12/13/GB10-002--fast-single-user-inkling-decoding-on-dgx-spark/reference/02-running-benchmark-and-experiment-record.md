---
Title: Running benchmark and experiment record
Ticket: GB10-002
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: ""
LastUpdated: 2026-12-13T19:28:50.209128112-05:00
WhatFor: ""
WhenToUse: ""
---

# Benchmark and experiment record

Each entry identifies its own revision or exact source change, input, controls, data files and limitations. All times on this page use the date printed by the Spark unless a timezone is stated. Append corrections with their provenance. Keep attempts with changed output separate from exact comparisons.

## B00 · Prior baseline and new input probe · 2026-12-13

The control is upstream `3b3fc97b35c64f1d2980006cc24f518d61032932` with GB10-001's `00-sm121a.patch`. See [the earlier logbook](../../GB10-001--gb10-decode-kernel-study/reference/02-experiment-logbook-and-numerical-results.md) E13–E16. Release, single slot, context 32768, greedy, native target. Binary search tg128 plain 48.74 and DSpark 99.27 tok/s. Three questions times three 160-token HTTP streams gave 48.91457763095487 and 68.75674973716765 tok/s medians. The two modes gave different digests for every question. The five CLI fixtures agreed on three. These are historical controls, not certified exact speedups.

[00-inputs.sh](../scripts/00-inputs.sh) runs on the Spark from a clean clone. It recorded the device, tools, target config and tokenizer hashes plus public DFlash2 config and tensor header in [00-inputs.txt](../scripts/00-inputs.txt). The pinned draft has 81 tensors, five attention layers and four target features. No timed model execution in this entry. The earlier data remain in GB10-001. New instrumented trials will use separate files from uninstrumented release runs.

## B01 · Native CUDA dispatch and causal trace · 2026-12-14 UTC

The first implementation commit is 327d51a. [GB10-003 native matrix](../../GB10-003--native-cuda-module-selection-for-dgx-spark/scripts/02-native.txt) shows 15 CUDA smoke, 11 MTP, seven runner and one CLI test passed on Sm121a. Toolchain rustc 1.100.0, CUDA 13.0.88. The control release is built independently of the diagnostic checkout.

[GB10-004 P01–P04](../../GB10-004--exact-greedy-verification-for-native-inkling/reference/02-experiment-log-and-numerical-results.md) isolate the first divergent activation. The result was 3/5 on the original, 5/5 but two changed references with tensor cores throughout, and 5/5 against original plain tokens with multi-row global SIMT. The first trial of a new small 3:1 model still differed at a hidden feature. Further investigation is required. No timing comparison uses these traced binaries.
