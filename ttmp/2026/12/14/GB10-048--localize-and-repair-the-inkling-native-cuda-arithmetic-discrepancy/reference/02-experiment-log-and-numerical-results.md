---
Title: Experiment log and numerical results
Ticket: GB10-048
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Chronological test inputs, raw artifacts, controls, numerical results and limits."
LastUpdated: 2026-12-14T14:23:34.092015997-05:00
WhatFor: ""
WhenToUse: ""
---

# Instrumented Inkling measurements

All times in this document use UTC on 2026-12-14. Path `$D` refers to this ticket. The disposable tree `ink48` is an archive made with GB10-002 `scripts/01-tree.sh` at `3b3fc97` with the code diff through `7b3d29a` overlaid. Run the commands in the Spark scratch parent in separate tmux jobs. The first two jobs require the GB10-045, GB10-046 and GB10-048 scripts under the corresponding tree, and the later answer checks also require GB10-047. Source digests are in the logs. Never run the instrumenter against a working checkout. `00-trace.sh` rejects a tree without `.probe-root`.

## A01. Observe native activations before scratch reuse

At 19:28:52–19:29:37 `bash ink48/$D/scripts/00-trace.sh ink48 base` inserted [synchronous snapshots](../scripts/00-instrument.py) into the CLI, runner and runtime, rebuilt the CLI and restored all three files after execution. Local substitution-anchor checks and actual compilation passed. The runtime copy calls the same `cuMemcpyDtoH_v2` used by `DeviceBuffer::read` on pointers to live arrays. The [trace log](../scripts/00-trace.txt) contains binary and data hashes. The historical fixture is GB10-045 `00-fixed.json`, math prompt, 44 input IDs followed by four fixed single-row steps. Masks 0 and 15 each emitted 4,320 snapshots, 294 MiB each on disk. The binary data are at `ink48/$D/scripts/base-{0,15}/` on the Spark. The exact generators, input and checksums plus every comparison's sufficient statistics are archived here. No model weights were copied back.

The mask-0 logits for IDs 171960 and 159306 were 27.800045 and 27.895530. The mask-15 values were 27.840757 and 27.968637. Their differences reproduce the earlier ranking and agree with the saved GB10-045 gaps to the displayed precision. This checks that synchronization and instrumentation did not reverse that outcome.

## A02. Replay each stage against its actual inputs

At 19:31:40–19:33:00 the command was `bash ink48/$D/scripts/01-align.sh base:0:both:local base:0:both:free base:15:both:local`. The pinned offline image mounted the fixed IDs, the model and GB10-046 `02-math.py` (SHA-256 `52e73a646c447d30e6c05bfdcaa99c07a2b365c05c43cb72f1ede3f5425091da`) read-only. [The instrumentation](../scripts/01-align.py) checks all injection anchors and verifies little-endian BF16 and signed integer reads with a known pattern. It uses the same layer equations in all arms. The local setting feeds each observed output back into the next checkpoint operation. The free setting records the discrepancy and leaves the checkpoint result in place. The comparison is limited to observation boundaries, so for example the attention output includes any unobserved K/V projection, convolution and cache differences.

From `scripts` run `python3 02-summary.py 01-align.txt.gz >02-summary.txt`. The [compressed run](../scripts/01-align.txt.gz) contains sums of squared expected and observed elements, squared differences, maximum absolute difference, exact count and dot product. The [table](../scripts/02-summary.txt) reports square root of summed squared differences divided by the Euclidean norm of the expected vector. The per-row-group summaries include all 44 prefill rows, four decode rows and the final disputed row. Medians are over 48 visits, with one norm per group per visit.

| Mask 0 localized, prefill | Visit 0 | Median | Maximum |
|---|---:|---:|---:|
| Normalized Q input | 0.00001363664 | 0.00003465965 | 0.00027101767 |
| Clipped Q | 0.00008716074 | 0.1484651942 | 0.5007310803 |
| Clipped R | 1.429184 | 0.7836632200 | 1.7522976370 |
| Attention on injected Q/R | 0.0001865747 | 0.0002882622 | 0.0007414481 |
| Individual expert contributions | 0.02411253 | 0.0326207697 | 0.0442525232 |

The first layer's relative head was already far from its scaled clipped result. Visit 5 gave the largest prefill discrepancy for both Q and R. The localized expert sets agreed on all 18,432 memberships across both precision masks individually. The free calculation shared 16,158. Consequently a later changed expert set was not sufficient evidence against the router.

## A03. Isolate the order of clipping and scaling

`git blame -L 105,130 crates/cuda/cu/inkling2_attn.cu` identified `fe650b8` from 2026-12-01. The pre-existing code reduced raw squared components and multiplied by the learned scale afterward. The standalone function in `inkling2_norm_res.cu` and test oracle in `crates/cuda/tests/oracle.rs` did the same. In contrast the scalar `model::inkling::l2_clip` and the pinned vLLM `nvidia/ops/norm.py::_l2_clip` measured the scaled norm. The discrepancy predates this GPU port. An independent threshold crossing is required because older CPU and CUDA tests copied the same interpretation.

At 19:34:35–19:34:50 `bash ink48/$D/scripts/03-test.sh ink48 red` ran only the new test against pre-change kernels, with no data dependency on a model. The [failure](../scripts/03-red.txt) was exact. With a scaled two-coordinate vector of norm ten and radius five, the first coordinate was −6 rather than −3. The script required failure at the recorded head, dimension, token and coordinate.

## A04. Repair the common operation and validate the device

Commit `cd83701` changes the fused and standalone CUDA kernels, shared helper and CUDA test reference. At 19:35:29–19:36:16 `bash ink48/$D/scripts/03-test.sh ink48 green` produced [this result](../scripts/03-green.txt). The new test exercised two directions of threshold crossing, sign, coordinates at opposite ends of the reduction, 16- and 64-coordinate R, 128-coordinate Q, unit and non-unit position multipliers. The launch uses the same 128 threads as the runner. The BF16 comparison is exact for every element on these fixtures. Memcheck reported zero errors. Racecheck reported zero hazards, errors and warnings. Synccheck reported zero errors. The remaining run passed 16 kernel smoke tests, 11 speculative tests, 11 QSC parity tests and 7 runner parity tests including the scalar CUDA oracle, 45 cases including the new one. These are SM121a results.

## A05. Replay both sets of 160-token histories

At 19:36:17–19:38:25 `bash ink48/$D/scripts/04-recheck.sh ink48 fixed` built the same teacher-forcing CLI as GB10-045. Compare [the fixed run](../scripts/04-fixed.txt.gz) with `python3 05-compare.py 04-fixed.txt.gz >05-summary.txt`. First I passed the GB10-045 pre-change log as both operands. All reported changes were zero. Every new tap-enabled score row matched its no-taps row. All 100 duplicate positions in each source were identical. The [joined results](../scripts/05-summary.txt) use vLLM prompt scoring (PF) from GB10-045. The GPU also shared host memory bandwidth with compilation and artifact transfer. No time measurement in A01–A05 serves as a performance result.

| Reference top choice over 860 prefixes | Old default | Corrected default | Old mask 0 | Corrected mask 0 | PF |
|---|---:|---:|---:|---:|---:|
| FP32 | 752 | 816 | 753 | 828 | 827 |
| Expert activations quantized | 756 | 820 | 760 | 824 | 820 |
| BF16 boundaries | 754 | 821 | 755 | 833 | 831 |
| Both | 757 | 814 | 751 | 829 | 822 |

Correcting the default changed 110 token choices. The FP32 calculation favored 82 new choices, 18 prior ones and ten third candidates. The mean reference top-two margin among the remaining 44 misses was 0.2121950930 nats. The largest fell from 3.4957790412 to 0.5599708557. With optional FP8 conversions disabled the reference favored our choice 19 times, PF 18 times and another choice four times on the 41 disputed prefixes. The one-count advantage is immaterial for ranking models. On the original 480 recorded speculative rows the default improved from 433 to 457 matches. Under the first-disagreement-only method the default would look perfect (3/3). This is precisely why the whole replay matters.

## A06. Repeat the layer-aligned trace on the corrected binary

Immediately after A05 and through 19:40:16, `bash ink48/$D/scripts/04-recheck.sh ink48 trace` captured a second native run under `fixed-{0,15}`. Reproduce the [post-repair measurements](../scripts/05-stages.txt) with `python3 02-summary.py 04-trace.txt.gz >05-stages.txt` using the [combined capture and replay log](../scripts/04-trace.txt.gz). The layer-aligned equations and inputs are unchanged. Mask 0 prefill R fell from 1.429184 to 0.000004429075 at the first visit. Across visits its median fell from 0.7836632200 to 0.0000869366. Q fell from 0.1484651942 to 0.0001097895. The maxima after the fix were 0.0002837628 on R and 0.0002647913 on Q. Both Q and R at the first visit on the disputed row matched exactly.

The free calculation now shared 17,589 of the 18,432 expert memberships, up from 16,158. Localizing still yielded all memberships. On the disputed final row, mask 0 logits were 28.153300 and 27.658178 for IDs 171960 and 159306. Mask 15 gave 28.059502 and 27.483614. Both now chose ID 171960, reproducing the change without relying on a token-text interpretation. This evidence supports the specific operator diagnosis. It leaves the smaller differences introduced elsewhere open to measurement.

The tracked failing test log removes one trailing space emitted by the Rust test harness. The strings, line order and numeric values are unchanged.

## A07. Recheck generated answers against the precommitted keys

Run `bash ink48/$D/scripts/04-recheck.sh ink48 direct` followed by `bash ink48/$D/scripts/04-recheck.sh ink48 draft` on the same isolated tree with the A04 correction. The [direct](../scripts/04-fixed-direct.txt.gz) and [draft](../scripts/04-fixed-draft.txt.gz) runs spanned 19:40:17–19:42:17 and 19:42:18–19:43:23 UTC. Replay `python3 ../../GB10-047--*/scripts/02-score.py ../../GB10-047--*/scripts/04-{direct,draft}.txt.gz 04-fixed-{direct,draft}.txt.gz >06-answers.txt` from this scripts directory. The [results](../scripts/06-answers.txt) cover 18,000 identical prompt IDs per arm. Both corrected modes produced the same 4,138 IDs and 39/40 exact answers. Both former modes had 40/40. No answer was truncated. The changed arithmetic answer was 5616. The key 5577 is the sum of the 26 multiples of thirteen between 42 and 389 inclusive. The 39-point excess is compatible with including the preceding multiple. The final number alone cannot establish the cause. See [GB10-047 Q04–Q06](../../GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/reference/02-experiment-log-and-numerical-results.md) for comparison to both vLLM modes, exact scoring and channel separation. These were correctness replays with concurrent host compilation. They do not measure throughput.

## A08. Include live last-row vLLM choices in the repair check

At 20:45 UTC run `python3 05-compare.py 04-fixed.txt.gz ../../GB10-045--*/scripts/02-ordinary.txt.gz >05-live.txt` in `scripts`. The [complete reduction](../scripts/05-live.txt) confirms 960/960 monitored native rows agree with the control without taps, and all 100 duplicate histories agree within every execution mode. Default versus FP32 rose from 752 to 816 of 860. Removing the four optional conversions raised 753 to 828. The live comparison reached 823, prompt scoring 827. The corrected default and live comparison disagreed on 44, split 16, 23 and five other winners in FP32. All three initial divergence positions now match the FP32 choice with default precision. This panel was used for debugging. [A separately frozen evaluation](../../GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/reference/02-experiment-log-and-numerical-results.md) measures generalization beyond those positions.

## A09. Isolate the decode cost of the arithmetic change

2026-12-14 21:43:52–21:45:02 UTC build and 21:45:03–21:48:57 UTC measurement on the GB10. Stage `clock48` from `a0dbbdd6f0061c045f9555ecb294914c672c7e68`. Put GB10-045 `01-build.sh`, GB10-049 `02-build.sh`, `05-clock.rs` and the original fixed IDs in their ticket paths. Run `bash clock48/$D/scripts/07-time.sh clock48 build`. The [script](../scripts/07-time.sh) checks and applies [the reverse patch](../scripts/07-before.patch.gz) for `6771267` in the isolated tree. Uncompressed SHA-256 `1d1dad2b2ed391083cdd03d42dab1c8f0926a535ef26e80ba9a77aaae63d290c`. It builds ordinary release binaries using GB10-049's same clock loop, restoring and checking all three CUDA file hashes before compiling the second arm. The [build record](../scripts/07-build.txt.gz) includes the instrumented source hashes. Use the [two binary hashes](../scripts/07-cost.txt.gz) to identify the comparison.

From the Spark parent run `bash clock48/$D/scripts/07-time.sh clock48 measure`. The script requires exit zero in `gb48-costbuild.rc`, set by the tmux command after building. The first process spent 21.45 s loading, while the last separate build on the machine completed at 21:45:21. The first measured section followed loading and warmup after that time. Timed sections exclude model loading. The order original, corrected, corrected, original, corrected, original, original, corrected reverses the initial ABBA block. Use the default four-conversion mask 15, prefix cache off, one GPU, no draft, 32,768-token capacity and graph warmup. For each of three fixed 512-token histories per process time a 255-token prefill and the 256 calls at positions 255–510 for the following token. Restore the saved input after each prediction, preventing text divergence from altering the workload.

In the ticket scripts directory run `python3 07-reduce.py 07-cost.txt.gz >07-summary.txt`. [All 6,144 choices](../scripts/07-summary.txt) matched the independently captured score winner of their own arithmetic mode at the corresponding position. For each phase divide total tokens by total time. Equal counts per arm make this the harmonic mean of rates. Pair each consecutive original and corrected process, always using original as denominator.

| Phase | Original | Corrected | Pooled change | Four paired percentage changes |
| --- | ---: | ---: | ---: | --- |
| Prefill tokens/s | 1309.616088 | 1322.353106 | +0.972576% | +0.808619, +1.679616, +1.033663, +0.372474 |
| M=1 steps/s | 47.477466 | 47.480300 | +0.005969% | +0.389169, +0.896245, −0.140758, −1.114770 |

The observed step effect is much smaller than the 0.859653 percentage-point sample standard deviation across the four pairs. The prefill pairs all favor the correction for this particular length. The test cannot establish long-prompt behavior, speculative acceptance or general model quality.
