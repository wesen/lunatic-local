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

## B02 · December 14 UTC · A reference for exact performance comparisons

GB10-004 [P05–P11](../../GB10-004--exact-greedy-verification-for-native-inkling/reference/02-experiment-log-and-numerical-results.md) separate the controller-rank effect from the native target. The global and per-row changes are 98eb5b4 and 1017fb0. Plain output remained the original 399 IDs on the five fixture prompts. The scripted and live 25-token continuations plus four additional predictions improved from 15/24 to 24/24. A release CLI run recorded 107.32 decode tok/s and 96.93 total on binary search. Four independent HTTP launches in plain, DSpark, DSpark, plain order returned 36/36 identical digests to the original plain server. Pooled median 48.27456189377531 plain and 66.77962557075541 DSpark over 18 requests each. DSpark emitted 2.5372340 post-anchor tokens per round at mean recorded 35.94406 ms. Release binaries precede the startup-only dynamic memory fix 5f0628a. The small test passed memcheck and synccheck afterwards.

In [GB10-005 D01](../../GB10-005--native-inkling-dflash2-drafting-on-gb10/reference/02-experiment-log-and-numerical-results.md) the official DFlash2 weights are verified against the LFS digest. [GB10-006](../../GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/index.md) opens a separate 40-prompt comparison. Our three-question measured ratio between modes is 1.38333. The external DSpark result of 66.69 and our 66.78 differ by less than the change between our two launches. The next performance objectives are 83.34, then 98–102 on that same streaming median. The second band corresponds to the 17–22% LunaRoute versus Siphon advantage reported on 5090 at tg128. It is a planning target. The instruments and hardware differ. See reference/03 for sources.
