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

## B03 · Integrate the Inco proposal model

Reconstructed from [GB10-005 native parity and timing](../../GB10-005--native-inkling-dflash2-drafting-on-gb10/reference/02-experiment-log-and-numerical-results.md) on 2026-12-14. The control after `5f0628a` preserves the ordinary output. Commits `8648477` and `1d37473` added a five-layer block drafter, noncausal draft attention, a corrected candidate walk, and the final target step. Paired means on the short direct control were 48.05 tokens/s plain, 106.575 with DSpark and 124.93 with Inco DFlash2. At 160 completion tokens across the three-question streaming test, the DSpark and DFlash2 medians were 66.03220578 and 72.39605353. All 36 speculative reply hashes equal the corresponding ordinary hashes. The streaming improvement was 9.6375% over DSpark. The 2.60× figure is direct decode relative to ordinary inference only.

## B04 · Reconcile the work unit

[GB10-006 forty-question study](../../GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/reference/02-experiment-log-and-numerical-results.md) preserves the public requests and timing rule. Each cell has distinct units even when the numerator is described as tokens/s. In the category column, each of eight groups receives equal weight after taking its median. The pooled column divides total measured decode tokens by total measured decode time. The final column includes serving and prompt costs for the full run.

| Native mode | Mean of category medians | Median over 40 | Pooled decode | Whole request |
| --- | ---: | ---: | ---: | ---: |
| Plain | 47.35 | 47.45 | 47.460817 | 45.927128 |
| DSpark | 88.2625 | 90.25 | 81.678191 | 76.942195 |
| DFlash2 | 106.0875 | 105.85 | 90.726560 | 84.793134 |

Moving the final time boundary to the last emitted delta changed 106.0875 to 106.2125. Changing only the aggregation changed 106.0875 to 90.726560. Preserve the prompt template, generation limits, stop counts and denominator alongside every comparison.

## B05 · Attribute and reduce speculative work

[GB10-007 graph attribution](../../GB10-007--cost-and-acceptance-of-gb10-verification-widths/reference/02-experiment-log-and-numerical-results.md) retained the 113 graph spans. Mean elapsed time was 41.39510 ms. Summing kernels without subtracting overlap gave 42.04253 ms. Routed projections accounted for 23.23108 ms and target vocabulary work for 2.04174 ms. Raw confidence width selection increased accumulated verification time from 17,859.6 to 18,172.4 ms. Disabling suffix extensions increased it to 18,565.8 ms.

[GB10-008 compact draft head](../../GB10-008--compact-draft-projections-for-inkling-on-gb10/reference/02-experiment-log-and-numerical-results.md) tested a 61,440-row prior drawn from the model's Markov weights. Commit `08d119c` selects it for the measured hardware and precision. `INK_FULL_MTP=1` requests the full draft projection. The target head remains complete. Five of five parity controls passed in each mode. Direct tg128 on the 39-token prompt moved from 125.01 to 128.23 tokens/s. Short streamed output moved from 72.470184 to 74.988192, median first event from 139.579 to 141.821 ms, and mean of category medians from 105.5375 to 108.6000. The longer run actually took 18 more verification rounds while spending 3,228.1 ms less on them.

[GB10-010 grouped projections](../../GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/reference/02-experiment-log-and-numerical-results.md) measured another 0.40821 ms per round saved by grouping tiles. Two launches per candidate gave short medians of 74.47003 and 74.60077 tokens/s across the pooled replies, only 0.176% apart. The two control process medians differed by 1.0233 tokens/s. The operator improvement is credible, the system benefit remains uncertain. No dispatch was added.

## B06 · Hold the input tokens constant

[GB10-009 matched checkpoint renderer and independent vLLM test](../../GB10-009--matched-spark-requests-and-independent-vllm-control/reference/02-experiment-log-and-numerical-results.md) validated all 3,870 prompt IDs over 40 requests. The local vLLM category score was 84.425. Our full projection with the explicitly matched template reached 102.875 and the compact projection reached 106.5125. Both native projections produced 24,184 completion tokens. The independent runtime produced 23,684. Thirty-nine decoded answers differed. This tests performance under matched inputs. Lossless comparisons use the same engine’s ordinary output, since independently quantized runtimes can produce different continuations. The matched-template experiment left the shipped formatter unchanged.

## B07 · Prefill and repeated requests

[GB10-012 long-context checks](../../GB10-012--inkling-prefill-and-long-context-release-checks/reference/02-experiment-log-and-numerical-results.md) verifies a 3,257.88-token/s uncached prefill in the final replay. After explicit normalization of turn endings, two follow-up comparisons gave 106.48 versus 45.45 tokens/s at 8,192 and 90.33 versus 41.92 at 31,744. The one-run speed estimates are sensitive to run conditions. The answer and turn IDs were unchanged.

[GB10-018 prefix snapshot](../../GB10-018--restore-inkling-dflash2-across-reused-prompt-prefixes/reference/02-experiment-log-and-numerical-results.md) confirmed the cost and benefit of retaining the draft rings with the target. Commit `9243e64` adds 40 MiB of draft state to the bounded 844.328125 MiB snapshot, allocated when requested. Reusing 6,144 positions out of a 6,956-token follow-up reduced complete follow-up time from about 2,414 to 528 ms. The first request became about 65.81 ms more expensive. The four arms agree on 14 checks each, except the intended accounting of reused tokens.

## B08 · Cross-model findings and open questions

[GB10-011 validation matrix](../../GB10-011--gb10-validation-across-cuda-model-families/reference/02-experiment-log-and-numerical-results.md) records the release inventory, pinned inputs and shared clients. [GB10-023 memory admission](../../GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/reference/02-experiment-log-and-numerical-results.md) explains why GB10 derives a usable context budget from available unified memory separately from raw CUDA telemetry. [GB10-029 paired query attention](../../../14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/reference/02-experiment-log-and-numerical-results.md) reduced Qwen4 draft attention cost on a full window. The original Inco configuration in [00-inputs.txt](../scripts/00-inputs.txt) has 32 query heads and 8 KV heads, a noncausal eight-token draft, head dimension 128 and window 2,048. These are sufficiently close to test the shared reduction. The dispatch used in the earlier Inkling results still used the serial ring. [GB10-036 Inco transfer experiment](../../../14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/reference/02-experiment-log-and-numerical-results.md) owns that hypothesis and any new measurements. The numerical results above describe single-user behavior. [GB10-031 slot investigation](../../../14/GB10-031--reconcile-native-qwen4-cuda-decoding-across-request-slots/reference/02-experiment-log-and-numerical-results.md) treats concurrent and isolated output independently.

Cross-check on 2026-12-14 at 16:59 UTC. [02-check-record.py](../scripts/02-check-record.py) validated all 22 local links and recalculated eight ratios from the transcribed figures. [Output](../scripts/02-check-record.txt) records numerators and denominators. The original child logs remain authoritative for unrounded data, launch order and exact run conditions.

## B09. Separate arithmetic, draft and precision effects after integration

On December 14 UTC the following independent questions were resolved. Do not divide rates across rows of this table. Only compare the two cells within one row, using the linked inputs, timer and source versions.

| Study | Control | Intervention | Interpretation |
| --- | ---: | ---: | --- |
| [Paired draft attention, streamed workloads](../../../14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/reference/02-experiment-log-and-numerical-results.md) | 98.01 | 102.13 | Pooled category decode. Both HTTP panels gave the same text in 196 of 196 comparisons on the repaired target. |
| [Paired draft attention, direct 8,192-token prefix](../../../14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/reference/02-experiment-log-and-numerical-results.md) | 108.655 | 117.400 | Matched device result, +8.05% |
| [Paired draft attention, direct 31,744-token prefix](../../../14/GB10-036--transfer-the-gb10-draft-attention-optimization-to-inkling-inco/reference/02-experiment-log-and-numerical-results.md) | 92.47 | 97.64 | Matched device result, +5.59% |
| [Apply the learned scale before clipping, FP32 top choice](../../../14/GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/reference/02-experiment-log-and-numerical-results.md) | 752/860 | 816/860 | Fixed shared histories with the four default conversions |
| [Same change, exact answers](../../../14/GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/reference/02-experiment-log-and-numerical-results.md) | 40/40 | 39/40 | Changed multiple-of-thirteen sum. Both speculative modes matched their corresponding plain mode. |
| [Same change, forced graph steps/s](../../../14/GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/reference/02-experiment-log-and-numerical-results.md) | 47.477466 | 47.480300 | Four pairs, no resolved difference |
| [Default and closest native distribution, steps/s](../../../14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/reference/02-experiment-log-and-numerical-results.md) | 47.665742 | 34.432724 | Mask 15 to 12 reduces divergence with a substantial cost |

The reference is [an independent implementation of the checkpoint arithmetic](../../../14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/reference/02-experiment-log-and-numerical-results.md). The [answer keys and free-generation controls](../../../14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/reference/02-experiment-log-and-numerical-results.md) are separate. The operator correction reduces a systematic difference between the checkpoint and the CUDA computation. Remaining discrepancies between implementations require more than a token trace to assign to a particular operation.

## B10. Preserve a reviewable branch and establish closure criteria

The public [review branch](https://github.com/wesen/lunatic-local/tree/gb10-spark) excludes the ticket directory. The [complete research branch](https://github.com/wesen/lunatic-local/tree/gb10-research) includes the full ticket history following explicit authorization. [The pre-rebase code](https://github.com/wesen/lunatic-local/tree/gb10-spark-v045) and [pre-rebase history](https://github.com/wesen/lunatic-local/tree/gb10-research-v045) preserve the original commits referenced in older entries. [The rebase audit](../../../14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/reference/02-experiment-log-and-numerical-results.md) maps all 148 original commits. At 21:51 UTC [the code receipt](../scripts/03-indexer.txt) verified 43 patches through `119906e`. [The full receipt](../scripts/04-indexer.txt) verified 164 commits through `59583e5`. The current experiment set includes a separate [integrated qualification and comparison](../../../14/GB10-053--validate-the-integrated-dgx-spark-release-and-deliver-reviewable-benchmark-evidence/reference/02-experiment-log-and-numerical-results.md). Keep the full benchmark schedule frozen regardless of the observed speed difference.

## B11 · 2026-12-14 22:58 UTC · Preserve both v0.4.8 heads

Ran `bash "$D/scripts/03-fork.sh" push` and `python3 "$D/scripts/04-research.py" push` after the [integration](../../../14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/reference/02-experiment-log-and-numerical-results.md) and [Vulkan lifetime repair](../../../14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/reference/02-experiment-log-and-numerical-results.md). Both used ordinary fast-forward updates. The [code receipt](../scripts/03-after048.txt) verifies [48 local commits](https://github.com/wesen/lunatic-local/tree/f208b4c7c213278c2b93d44ab7a14eed83ced3b0). The [research receipt](../scripts/04-after048.txt) verifies [183 local commits](https://github.com/wesen/lunatic-local/tree/e9fdbafc7916c0c6579daa6a5406cfaf42360bbe). The scan examined 2,401 blobs including 98 gzip objects, 190,338,110 bytes after inspection, with no flagged matches. The automated scan is limited to its configured rules.

Checked both v0.4.7 ancestors with `git merge-base --is-ancestor` and ran `git diff --exit-code f208b4c7c213278c2b93d44ab7a14eed83ced3b0 e9fdbafc7916c0c6579daa6a5406cfaf42360bbe -- . ':(exclude)ttmp'`. All three commands returned zero. The shared crates tree is `ca6880c1819487fff31c1de4d0cf4b3f33fce7a1`. The upstream ancestor is `9ce565ee775e8e487afc2bd94ff631d555b9a2e9`. The earlier v0.4.5 and v0.4.7 branch names remain available. The [release checks](../../../14/GB10-053--validate-the-integrated-dgx-spark-release-and-deliver-reviewable-benchmark-evidence/reference/02-experiment-log-and-numerical-results.md) use a clean copy with no ticket directory in the build tree.

## B12 · 2026-12-14 23:25–23:39 UTC · Advance the public branches after host qualification

Published [the first Vulkan repair bundle](../scripts/03-vkfix.txt) at `b9400908278560c352a0470f38b26450b6fc4c0e`. A clean clone passed 134 default workspace tests, with 33 ignored. See [V03–V05](../../../14/GB10-053--validate-the-integrated-dgx-spark-release-and-deliver-reviewable-benchmark-evidence/reference/02-experiment-log-and-numerical-results.md), [the Qwen4 checkpoint study](../../../14/GB10-056--verify-the-qwen4-periodic-prefix-anchors-exposed-by-the-clean-workspace-build/reference/02-experiment-log-and-numerical-results.md) and [the Inkling shader study](../../../14/GB10-057--explain-the-inkling-vulkan-all-quantization-parity-failure-during-release-validation/reference/02-experiment-log-and-numerical-results.md). The later Vulkan dispatch label and regression assertion were verified separately.

At 23:39 UTC ran `bash "$D/scripts/03-fork.sh" push` and `python3 "$D/scripts/04-research.py" push` again. [The code publication](../scripts/03-vkdiag.txt) verified `b57d47acbc4d14c991561a5d4eb98e18731726db` on `gb10-spark`, 52 commits above the frozen base. [The research publication](../scripts/04-vkfix.txt) verified `d24c4dc49b484cc92c8ec28158f9255f40deda3c` on `gb10-research` after checking 195 commits, 2,505 blobs and 101 compressed streams, zero findings. `git merge-base --is-ancestor` confirmed both preceding tips are ancestors. `git diff --exit-code gb10-spark d24c4dc -- . ':(exclude)ttmp'` returned zero and both `crates` trees are `6e21c41f10c046009a9a0296e6792c088de1626e`. This is a recovery point during ongoing device verification. No pull request was opened.

The 23:40 UTC estimate to a review recommendation was seven to nine hours based on the remaining serialized jobs. A usable single-user build is already available for evaluation. The recommendation depends on correctness and disclosed performance, without requiring a public record. A precision experiment that loses most of the existing service rate or does not close the parity gap remains experimental.

## B13 · December 15 00:39 UTC · Preserve the integrated code behind the public workload

[Code publication transcript](../scripts/03-batch.txt). The clean code tip advanced by fast-forward from b57d47a to [c7f0b78](https://github.com/wesen/lunatic-local/commit/c7f0b780403ebb36ecc27d2c6511b5119cceae0d). The 54 commits above 9ce565e omit lab records. The research files remain on gb10-research. Compared against 8e60ddd, `git diff --exit-code gb10-spark HEAD -- . ':(exclude)ttmp'` exited zero. The GB10-058 joint patch and the equivalent Git diff have identical SHA-256 `d5226432520e81299cb24dd67b442dfc5ce7bd61add0b68c401f34e22435ae56`. The uninstrumented runner source used in that treatment matches the public blob byte for byte. [V06 documents the archive and release command](../../../14/GB10-053--validate-the-integrated-dgx-spark-release-and-deliver-reviewable-benchmark-evidence/reference/02-experiment-log-and-numerical-results.md).

The [research publication](../scripts/04-batch.txt) verified 810f983 on gb10-research. The two public heads matched outside ttmp. The user subsequently requested an interactive server. Stopped the remaining benchmark queue and delivered the single-user configuration documented in GB10-053 V07.
