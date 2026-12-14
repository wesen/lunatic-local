---
Title: Experiment log and numerical results
Ticket: GB10-005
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
LastUpdated: 2026-12-13T19:54:51.150143017-05:00
WhatFor: ""
WhenToUse: ""
---

# DFlash2 integration experiments

## D01 · December 14 2026, 00:55 UTC · Freeze the inputs

On the isolated Spark run `bash repo/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/00-weights.sh`. The sibling directory `df2` holds [Inco's native draft checkpoint](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/tree/4f9088ea66c21f2b99ed657d1941c306b03e84d2). Compared the 989,975,616 bytes to the published LFS SHA-256 217980ab00d116693fa5946df7bbfd967caf5fac1f529afd541fbd470ddb54ee before using the file. [00-weights.txt](../scripts/00-weights.txt) includes the full JSON, 81 BF16 tensor entries, byte intervals and both hashes. The 1,311-byte config has SHA-256 d094e435eb939e01fca6297f637c5af35e3da4b552f8e1ab0a181cd278a1cefa. Weights remain on the Spark.

Local copies of external references live under `scripts/sources` as inert text, excluded from Git. Run `bash .../scripts/01-resources.sh` and `bash .../scripts/02-upstream.sh` to recreate them. [01-resource-map.txt](../scripts/01-resource-map.txt) and [02-upstream.txt](../scripts/02-upstream.txt) record pinned URLs, content digests and symbol locations. No program from a model repository was run. The GitHub API and git hash-object agreed on blob 532f83ff913abe05e5efacab9a3c18e9b0d3cd09 of z-lab/dflash/dflash/model.py, revision 1a3834c3bcadca24a3b996ef102ec8dd957514a0. The Inco compatibility patch has SHA-256 14223ae2f3aa1d661da67cf0143ec33070d952a6e28a119e6cec64fcc0bebe50.

| Observation | Implementation implication |
|---|---|
| `_attention_mask` at line 157 of [model.py](https://github.com/z-lab/dflash/blob/1a3834c3bcadca24a3b996ef102ec8dd957514a0/dflash/model.py) allows both directions within a noncausal window. | Attend to all eight noise rows. Context positions are still restricted to the sliding window. |
| Lines 238–253 use raw target embeddings and ignore the anchor's final hidden row when forming proposals. | Share the target embeddings directly and score rows 1 through 7. |
| Lines 474–508 use two dynamic taps in current, previous order, in groups of 16 channels. | For 2304 hidden channels, dynamic projection width is 576. |
| Lines 511–541 apply a dot product with the preceding chosen token and candidate. | Walk the candidates in order. The [Inkling-specific patch](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/blob/4f9088ea66c21f2b99ed657d1941c306b03e84d2/sglang_inkling_dflash2.py) adds the score cap after that correction and restricts vocabulary. |
| Config specifies 32 query heads, eight KV heads, head width 128, RoPE theta 10000 and four taps. | Launch four query warps per KV head. Parse the nested `rope_parameters`. Use visits 5, 23, 41 and final normalization at 48. |

No performance inference follows from the checkpoint's public H200 evaluation. The starting Spark engine with both attention changes is 1017fb0.

## D02 · December 14, 01:15:48–01:16:16 UTC · Compile the shared numerical path

Use an isolated tree `df` at the upstream revision with the GB10-003 and GB10-004 implementations through 1017fb0, the shared DFlash2 changes and the new pack kernel. Run `bash df/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/03-shared.sh df` from its parent. [03-shared.txt](../scripts/03-shared.txt) gives source digests, exact dependency versions and build times. CUDA test build finished in 17.34 s, 2/2 config tests passed (existing Qwen4 and Inco), 1 unrelated case filtered. Both optimized development clients built in 10.88 s. Only the existing unnecessary mutability warning in serve appeared. No GPU throughput or correctness claim in this entry.

Changes at this point include the parsed nested RoPE value and post-correction mode, typed 136-byte attention and 160-byte selection argument structs on both sides of the ABI, the shared KV commit, four or eight warps per key head, independent physical and valid vocabulary bounds, and conditional confidence returned alongside the seven guesses. The CUDA compiler's static assertions and Rust size assertions compiled together. We start with the full projection on a padded model to measure proposal quality before shortlist effects. Both previous Qwen4 batch callers pass a null confidence output. These checks do not constitute a Qwen4 model run.

## D03 · December 14, 01:30:38–01:33:13 UTC · Verification can hide a broken draft

The first implementation routed `--draft` for the native directory through the existing Inkling target in both clients. To reproduce the failed version, use a clean checkout of 8648477 with `gzip -dc 04-live.patch.gz | git apply` from the root, adjusting the path to this ticket. The archive includes exactly four modified files. Copy the scripts separately. In the Spark workspace, `df` is this disposable source tree, next to `df2` from D01. Run `bash df/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/04-live.sh df` in tmux. Unless specified, CUDA here uses the fast profile, one device, context 32768, no lossy margin. The instrumented development builds use Rust opt-level 1, debug info off, normal optimized CUDA images. See [04-live.txt](../scripts/04-live.txt).

The 39-token binary-search prompt with a 24-token warmup and 128 generated tokens measured 35.18 decode and 33.97 total tokens/s. There were **0 accepted out of 51 checked** in 126 rounds. Verification took 3633.0 ms and the first draft took 4.6 ms. Later drafts are inside the round graph. Even this model produced all 399 matching tokens in the five checks. It accepted 1/33, 0/52, 0/38, 0/45 and 0/48. The verifier can recover every bad guess at substantial cost.

Use [05-probe.sh](../scripts/05-probe.sh) with arguments `df trace-fast true`, including [05-probe.py](../scripts/05-probe.py) in the same directory. The script instruments a disposable tree, records a single proposal after a fixed 45-ID TLS prompt and restores the two sources on exit. [05-trace-raw.txt](../scripts/05-trace-raw.txt) records hashes for the intermediates. The first prediction after token 12 was 16. Plain generation chose 157444.

## D04 · 01:34:06–01:35:30 UTC · Which embedding is the input?

**Correction to D01**. The generic draft calls the target embedding API. Interpreting that API as the unmodified matrix lookup missed the learned norm specific to this target. I read the [TensorFold integration](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/blob/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a/tensorfold/patches/0018-mini-dflash2-drafter.patch#L1130) as an independent implementation reference. [06-resource.sh](../scripts/06-resource.sh) and [06-resource.txt](../scripts/06-resource.txt) pin the bytes and identify relevant lines, including 1360. Apply the existing Inkling RMSNorm to *both* the known anchor and the seven learned mask embeddings. Qwen4 continues to supply no optional embedding normalization. The remaining inputs and the verifier are identical to D03.

Repeat 04-live.sh and 05-probe.sh with `df trace-norm true` for the latter. The corrected pre-tail source is in [08-pre-tail.patch.gz](../scripts/08-pre-tail.patch.gz) relative to 8648477. It also includes initialization of the ring before the synthetic warmup. To reconstruct the earlier normalized run, remove the one-time `model.reset(&stream)?;` and its two preceding comment lines at load. Change `let mut model = Qwen4DFlash2` to `let model = Qwen4DFlash2`. In the doc comment on `generate_stream` replace `the loaded draft model for greedy verification` with `8-token DSpark speculative verify+draft when greedy & MTP loaded`. This reproduced the recorded runner digest 2524b108…0123ed on the Spark. Check the other source digests in [06-live-norm.txt](../scripts/06-live-norm.txt). The diagnostic still shows an incorrect first TLS guess, now 197033. It is one position in one request. [06-trace-norm.txt](../scripts/06-trace-norm.txt) identifies every recorded intermediate.

| Same test as D03 | With learned input norm |
|---|---:|
| Decode and total tokens/s | 118.12 and 104.88 |
| Accepted and rounds | 108/139 in 19 |
| Round total, first draft, prefill | 1078.7, 4.8, 136.8 ms |
| Accepted in five greedy checks | 27/43, 82/99, 40/98, 80/95, 52/111 |
| Total and equality | 281/446, 399/399 matching IDs |

## D05 · 01:35:31–01:36:09 UTC · Streamed responses

One earlier launch used the wrong tree for 04-live.sh and exited immediately ([06-client-error.txt](../scripts/06-client-error.txt)). From the workspace parent run `bash repo/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh df/target/debug df2`. Use GB10-004 scripts/21-verify.py with an argument `dev=/absolute/path/to/07-http-dev.txt`. The raw clock records, hashes and per-request server profiles are [07-http-dev.txt](../scripts/07-http-dev.txt). See [07-http-check.txt](../scripts/07-http-check.txt) for the unrounded results.

The 3 × 3 streaming median was 69.97154874534432 tokens/s with 147.74803 ms median time to first content or reasoning. Code, prose and math medians were 69.97154874534432, 66.71989257986515 and 98.47285930162376. No cached input, 9/9 matched the control. Across 429 rounds there were 1785 proposals checked and 1002 accepted. This gives 3.335664335664336 visible post-anchor tokens per round and 43.78461538461539 ms per reported round. The pooled request median cannot be recovered by dividing these two aggregate values. These development results guided the optimization work. A separate build provides release numbers.

## D06 · 01:36:14–01:39:21 UTC · Committed state after a tail

[09-state.sh](../scripts/09-state.sh) with argument `df` reuses the GB10-004 [continuation test](../../GB10-004--exact-greedy-verification-for-native-inkling/scripts/11-state.rs) with DFlash2 enabled and one extra assertion, `runner.mtp_len() == runner.pos()`. Include that sibling fixture in the disposable tree. The pre-tail source (08-pre-tail.patch.gz) failed at prompt length 45 and forced zero acceptance. After two successful cases the two positions were 68 and 69. [09-initial.txt](../scripts/09-initial.txt) gives the failure. A final ordinary decode consumed the input in the target alone. Route the single step through `step_m1_taps` when a speculative request reaches its last token or lacks room for a block. Repeat in the scripted, adaptive and fixed-width paths.

After that change [09-tail.txt](../scripts/09-tail.txt) gives 24/24 matches over six prompt lengths and four policies with four more plain steps after the generation. The final length is 8193, past both the draft ring wrap and two 4096-row prefill boundaries. The test took 55.70 seconds. A permanent assertion in `mtp_spec.rs` exercises the same exit with a toy DSpark model.

## D07 · December 14 · Independent numerical reconstruction

Run `OPENBLAS_NUM_THREADS=2 python3 repo/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/10-replay.py` with NumPy 1.26.4 on the Spark after recording both traces. No PyTorch install is required. [10-replay.txt](../scripts/10-replay.txt) reports discrepancies at each stage. [10-selections.tar.gz](../scripts/10-selections.tar.gz) includes the six small output and candidate arrays. Larger activation dumps stay on the test machine and are regenerable from the input IDs and the scripts.

For the corrected trace, all 18432 input elements match the independent BF16 embedding calculation. Both trials have identical captured target taps and identical context features. The BF16 weight reference for the context projection has cosine 0.9998276456074725 with the quantized calculation. Replaying attention **from captured Q and KV** in FP32 gives a minimum cosine 0.9999999860326194 over the five layers. All 112 top-16 candidate IDs and values match the saved logits. The independently corrected sequence is 12, 197033, 3884, 220, 16, 13, 18, 25. The largest absolute probability difference is 1.4521115579979593e-6. These are measured discrepancies on this input. The check does not reconstruct every earlier activation from unquantized weights.

## D08 · 01:42:34–01:45:45 UTC · Regression, selection and safety

Run [11-tests.sh](../scripts/11-tests.sh) with argument `df`. Compiled test binaries in the CUDA workspace with `LUNATIC_REQUIRE_GPU=1`. [11-tests.txt](../scripts/11-tests.txt) has the exact names and outcomes. CUDA library 3, kernels 15, MTP speculation 11, Qwen4 kernels 9, runner 7 and CLI library 5 passed, 50/50 total. The Qwen4 test inspects every architecture in the actual build table so a native-only Spark image can exercise the same symbol check as x86. The two help surfaces describe the option. The two-slot server rejected the draft with `Inkling DFlash2 requires one slot`, and passing the target itself as the draft failed the config check. Repeating with `--no-draft` loaded plain inference. The three-token call only tests option precedence.

Run [12-safety.sh](../scripts/12-safety.sh) with argument `df`. Compute Sanitizer 2025.3.1.0 memcheck and synccheck with kernel substring `df2` and error exit enabled each reported **0 errors** in [12-safety.txt](../scripts/12-safety.txt). The 24-token warmup exercised four rounds and the 16-token measurement exercised two (widths 8 and 12, including suffix lookup). Synthetic load-time warmup was disabled here. The sanitizer times cannot be used to compare throughput. This is one real-model fixture on one device and targets the new kernels, not the complete runtime.

## D09 · 01:36:10–02:01:01 UTC · Release builds and CLI crossover

The first release tree `native-df` used the pre-tail patch, compiled in 16m 01s ([build record](../scripts/08-pre-tail-build.txt)) and was excluded from timing. For the corrected tree, create an isolated upstream archive as in GB10-002 scripts/01-tree.sh, then overlay all implementation files of 1d37473. Equivalently use a source checkout of 1d37473 named `df-final` with a `.probe-root` marker at its root. From its parent run `bash df-final/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/08-release.sh df-final`. The earlier tree used the same script before the extra CLI help hash was added. The builds overlapped on the CPU, finished by 01:58:14 and used no inference GPU timing in D09. [Final build](../scripts/08-final-build.txt), 15m 59s, includes executable hashes 0def3a57…8064f and b5a97694…8d1b.

At 01:58:14 start [13-release-cli.sh](../scripts/13-release-cli.sh) with `df-final`. [Raw results](../scripts/13-release-cli.txt) give 5/5 exact for each drafter, 399 IDs each. The client includes the first prediction from prefill in the 128-token count while subtracting reported prefill time. Default model chunk is 4096. All numbers below are unprofiled. Each timing starts a new process, warms with 24 tokens and resets its state.

| Index | Mode | Decode tok/s | Total tok/s | Prefill ms | Rounds | Kept / checked |
|---:|---|---:|---:|---:|---:|---:|
| 1 | plain | 48.51 | 46.32 | 125.2 | | |
| 2 | DSpark | 107.57 | 97.30 | 125.5 | 25 | 102/160 |
| 3 | DFlash2 | 126.27 | 112.04 | 128.7 | 19 | 108/131 |
| 4 | DFlash2 | 123.59 | 109.86 | 129.4 | 19 | 108/139 |
| 5 | DSpark | 105.58 | 95.52 | 127.7 | 25 | 102/160 |
| 6 | plain | 47.59 | 45.43 | 128.1 | | |

The paired means are 48.05, 106.575 and 124.93 decode tokens/s, respectively. 124.93 / 48.05 = 2.6000 from rounded CLI values. The two DFlash2 runs accepted the same number of guesses although they verified different widths. The latter depend on the per-launch calibration.

## D10 · 02:01–02:03 UTC · Four release server launches

Use [14-release-http.sh](../scripts/14-release-http.sh) with `df-final g5http` in the workspace parent. It starts GB10-004 scripts/15-serve.sh with the common 14-http.py and captures each launch separately. The raw files below have been renamed on retrieval. The four arms use the same final executable, context 32768, one slot and one GPU. The [independent check](../scripts/15-check.txt) is made with GB10-004 scripts/21-verify.py followed by one argument per arm in the form `dspark=/absolute/path/to/14-1-dspark.txt`, with mode `df2` for launches 2–3. It recomputes every rate from integer nanoseconds and checks bytes against the original GB10-004 plain response hashes.

| Order | Mode | Median across nine requests, tokens/s |
|---:|---|---:|
| [1](../scripts/14-1-dspark.txt) | DSpark | 66.64863266446444 |
| [2](../scripts/14-2-df2.txt) | DFlash2 | 72.9295712016832 |
| [3](../scripts/14-3-df2.txt) | DFlash2 | 71.6753933411477 |
| [4](../scripts/14-4-dspark.txt) | DSpark | 65.56672500615164 |

36/36 hashes equal, 160 tokens each, finish reason length, no prefix hits. The 18-request medians were 66.03220577751313 and 72.39605352639697 (+9.6375%). Category medians with DSpark were 65.5548505760199, 65.69700964946365 and 81.11587661976131. With DFlash2 they were 72.39605352639697, 70.04436571033109 and 101.13199975540557. Median TTFT was 136.7770685 and 140.865332 ms. DSpark checked 3813 guesses and accepted 1725 in 1137 rounds with 40822.8 ms reported verify time. DFlash2 checked 3720 and accepted 2016 in 846 rounds with 36152.2 ms verify time. The workload is only three distinct prompts. Process repeats estimate stability of this fixture, not uncertainty over a population of questions. GB10-006 and GB10-009 examine broader and cross-engine comparisons.
