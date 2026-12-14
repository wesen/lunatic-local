---
Title: Experiment log and numerical results
Ticket: GB10-004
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
LastUpdated: 2026-12-13T19:47:59.51208238-05:00
WhatFor: ""
WhenToUse: ""
---

# Numerical comparisons for GB10-004

All timestamps are UTC from the Spark unless specified. The engine begins at 327d51a. Its code is upstream 3b3fc97 plus the GB10-003 port. The isolated Spark checkout's Git HEAD stays at the upstream revision. File checksums in the logs identify precisely which sources were overlaid. Model, driver, configuration and script conventions are in GB10-002 B00. These are diagnostics, with additional synchronizations. No speed claim is based on them.

## P01 · December 14, 00:43:24–00:44:27 · Common input at the second decision

**Question.** Is the first different token caused by the verifier, or by subsequent prefix selection and cache management?

**Method.** In the parent of a Spark checkout called `repo`, run `bash repo/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/01-run.sh tr-first control`. The runner copies an upstream tree into `probe`, overlays the working files and applies [00-probe.py](../scripts/00-probe.py). It builds optimized dev with CUDA, native default architecture, one device, context 32768. Input is the third stock parity prompt (TLS), 45 tokens after rendering. [03-first.txt](../scripts/03-first.txt) has every input ID, all five pairs of generated vectors, checkpoints, tool output, digests and times. [03-first.csv](../scripts/03-first.csv) records each of 2,312 row traces with the SHA-256 of the little-endian BF16 bytes and, when they differ, first index, two values, maximum absolute difference and unequal count.

For each trial reset, prefill and write the anchor to all positions. Width 0 in the data denotes standalone M=1 decode. Positive widths are 1, 2, 4, 8, 10, 11 and 16. These cover the first change to batched execution, intermediate powers of two, the last three-head width fitting 32 queries and the first beyond, and the maximum width. Rows after the first cannot influence the first prediction. Read the actual greedy output without asking for alternative logits. Capture normalized Q input, packed query, attention output, projected attention, normalized MLP input and output residual for all 48 visits. Read the final normalized row too. Per trial there are $48(4·2304+2·3072)+2304=739584$ BF16 values. The probe keeps original raw `rows-*.dat` in the Spark trial directory. [02-compare.py](../scripts/02-compare.py) generates the portable comparisons from those files.

**Observation.** The anchor was 12. M=1 and verification width 1 chose 157444. All six wider configurations chose 149917. The first recorded difference is at zero-based visit 5 after attention. Element 3 changes from 0.002349853515625 to 0.0023651123046875. Of 3072 elements, 559 differ with a maximum of 0.00390625. At the residual, 2102 of 2304 differ, maximum 1. At the final normalized row, 2272 differ and the maximum is 2.75. Each wider pass differs at 634192 of the 739584 inspected positions. This happens before acceptance. The live greedy test agrees on 3/5 prompts with common lengths 34/34, 96/96, 1/77, 96/96 and 26/96.

## P02 · Use tensor cores for all global attention

`bash .../scripts/01-run.sh tr-attention attention` disables the one-row global SIMT branch in the diagnostic checkout. Outputs [04-attention.txt](../scripts/04-attention.txt) and [04-attention.csv](../scripts/04-attention.csv). All widths gave 149917 and all five paired strings of IDs agreed internally. Against the original plain vectors, only three agreed. TLS changed length from 77 to 95. The first traced row differed from the original in 257 of 289 tensors. This is an effective causal intervention and an unsuitable change to the reference.

## P03 · Use the existing single-row kernel across the x grid

`bash .../scripts/01-run.sh tr-simt simt` extends the global SIMT branch to verification and sizes both grids by the row count. [05-simt.txt](../scripts/05-simt.txt) and [05-simt.csv](../scripts/05-simt.csv) record the result. The new answer is 157444 for every width. Every sampled tensor digest agrees with the original plain row. All 399 generated IDs across the five prompts match their original plain references, with lengths 34, 96, 77, 96 and 96. Run `python3 .../scripts/06-check.py` to recompute the cross-build checks in [06-check.txt](../scripts/06-check.txt). The P03 behavior is restricted to GB10 in the production patch.

## P04 · First small fixture

The first production-source test used `bash .../scripts/07-tests.sh` on the overlaid `probe` checkout. Six queries and two KV heads, 256 hidden units, two loops, a 45-token prefix and 16 consecutive verification inputs. It failed at row 0 tap 2 column 5 with -0.072753906 versus -0.072265625. Do not infer exactness for arbitrary model geometry from P03. The next trial isolates geometry and scheduling using `08-toy.sh`.

## P05 · Isolate the model geometry

[07-initial-test.txt](../scripts/07-initial-test.txt) records P04. For [08-geometry.txt](../scripts/08-geometry.txt), `08-toy.sh` starts with P04's original rank-16 test. To recover that source from the global-only checkpoint, remove the new assignment `cfg.text.loop_config.as_mut().unwrap().gate_rank = 64;`. The script restores its input after all cases. Looped rank 16 failed for six heads (row 0 tap 2 column 5) and 24 heads (column 0). Without loops all rows matched, and restoring the old dispatch made that case fail again at row 0 tap 2 column 0. Rank 64, the value in the actual model, passed at six and 24 heads. In run_layer_gpu, the small controller changes implementation above eight rows, while rank 64 stays on its fast path through the tested width 16. We target the native model and keep this small-model result separate.

[09-regression.sh](../scripts/09-regression.sh) ran the rank-64 six-head test with only the old dispatch predicate restored, then the production path. [09-negative-and-production.txt](../scripts/09-negative-and-production.txt) shows the old mismatch -0.23046875 vs -0.24023438 at row 0 tap 2 column 0, then 16 rows matched, 11 MTP and seven runner cases passed and full model parity was 5/5. No timings from this optimized development build enter the release performance table.

## P06 · Long continuations

[11-state.sh](../scripts/11-state.sh) compiled [11-state.rs](../scripts/11-state.rs) as a temporary integration test. [11-global-only.txt](../scripts/11-global-only.txt) shows **15/24** cases matching. Each prefix starts a fresh prefill. For each of six lengths, compare a 25-token sequential reference, its final position and four more M=1 steps to three scripted proposal policies and live DSpark. No failures at 45, 248 and 2041. At each of 1019, 4093 and 8193 the full script, corrupt-every-third script and live drafter failed. Corrupt-every-first passed everywhere. At length 1019 even 21/21 successful proposals and identical first 25 output IDs left an incorrect next token (68014 instead of 198). This test catches state errors hidden by output comparison alone.

## P07 · December 14, 00:54:16–00:55:46 UTC · Match each sliding window

**Intervention.** Start with the global-only commit `98eb5b4`. In the same single-slot GB10 verifier, give each local query row its own z slice. Both `ink2_gqa_verify_tc_splitk` and `ink2_gqa_splitk_reduce` add the row to the device position when flag 0x40000 is set. Each row uses its own moving window origin and the same tile and split decisions it would make alone. A slice with one query token has three heads per KV head, so the existing two-warp launch for at most 32 query heads suffices. Prefill, multi-slot and alternate GPU paths are unchanged.

Run GB10-002 `01-tree.sh rows` and overlay the next implementation files listed in [12-per-row.txt](../scripts/12-per-row.txt) plus GB10-003's architecture mapping. `bash rows/.../scripts/12-rows.sh rows` runs a rank-64 regression across the toy model's 64-token window starting four positions before it, then the same immutable integration test as P06. File digests are in the first lines. The CUDA module is recompiled from the changed .cu file. No prebuilt patching.

**Results.** All 16 positions matched the captured features in the small test. All 24 native comparisons matched exact IDs, position and all four additional predictions. The 1019 full case now continues with 198, 149862, 150644, 220. The initial case and the native control show the difference when responses appear identical but continuation state has changed. Native state test time 61.58 s includes loading and concurrent work and is not a decode benchmark. No changes to `11-state.rs`. First release of these changes uses [13-row-release.sh](../scripts/13-row-release.sh).

## P08 · Streaming control

[14-http.py](../scripts/14-http.py) validates SHA-256 47a1ada8082a615aa24a4f05323378e51595da09270d18635595994c1073e7aa before taking the three literal prompt pairs from the pinned sxuff client. The request protocol includes the multiplication canary, snow warmup and three serial repeats per question. The elapsed interval is the last minus first nonempty content or reasoning SSE event. Divide reported completion count minus one by this interval. The digest covers the concatenated reasoning channel, NUL and concatenated answer. This measures decoded bytes and is separate from the vector comparison in P01–P07. Reported counts, finish reason, cache usage, deltas and nanosecond timestamps are retained.

[15-serve.sh](../scripts/15-serve.sh) acquires its own local server, checks `/v1/models` and stops it on exit. The `info` command in this revision opens only GGUF, so this native run uses the earlier verified checkpoint, slot count and context. First control on the unmodified GB10-003 binary [14-plain-control.txt](../scripts/14-plain-control.txt) at 01:02:52 UTC returned 160 tokens for all nine requests. Pooled median 48.05911777830342 tok/s. Code 48.010054211201904, prose 47.933719264408566 and math 48.12944940300367. Release compilation continued concurrently. The paired test uses independent launches.

## P09 · Global-only release control

The global-only build combines 327d51a and 98eb5b4. [10-release.txt](../scripts/10-release.txt) identifies the release binaries and build. Start [17-release-sequence.sh](../scripts/17-release-sequence.sh) in the workspace parent with the two build jobs and earlier control named as in that script. For independent replay after the builds, run [16-eval.sh](../scripts/16-eval.sh) with the desired tree name, then [15-serve.sh](../scripts/15-serve.sh) with that tree's target/release directory and mode. Ensure no other GPU consumers overlap. Release Rust compilation on the other tree overlapped P09.

From 01:06:21–01:07:14 UTC the [CLI control](../scripts/18-global-cli.txt) returned 107.95 decode and 97.69 total tok/s, prompt 39, 128 measured output tokens, 102/164 accepted in 24 rounds, reported verify 1183.7 ms and draft 1.8 ms. It passed all five greedy comparisons. The [HTTP control](../scripts/18-global-http.txt) finished at 01:07:53. Median 65.91645124876746 tok/s, with 65.91645124876746 code, 65.41178845895246 prose and 81.28167405617451 math. Recomputing this launch with `python3 21-verify.py global=18-global-http.txt` gave 9/9 matches to P08. Its failures in P06 still disqualify the implementation. All three public prompts are short enough to miss the window effect.

## P10 · December 14, 01:12:04–01:15:47 UTC · Release with both changes

[13-row-release.txt](../scripts/13-row-release.txt) contains the source hashes and build outcome for 1017fb0. Elapsed 955.497 seconds. [19-exact-cli.txt](../scripts/19-exact-cli.txt) gives 107.32 tok/s decode, 96.93 tok/s total for 39 prompt and 128 generated tokens, 102/161 accepted, 25 rounds. Reported verify 1190.7 ms, draft 1.8 ms, prefill 127.8 ms. The verify timer includes pipelined work. This single run passed the five CLI prompts at common lengths 34, 96, 77, 96, 96.

[19-sequence.txt](../scripts/19-sequence.txt) confirms launch order. Each cell below starts a new server. For each launch, the named client in P08 performs the same warmup and nine measured requests. Nominal cap 32768, single slot, single GPU. The endpoint is loopback. The sequence brackets DSpark with two plain launches, reducing systematic order effects. One sequence does not establish a confidence interval. This was the only test using the GPU during these four launches.

| Order | Mode | Overall | Code | Prose | Math | Raw file |
|---:|---|---:|---:|---:|---:|---|
| 1 | plain | 48.270814394824505 | 48.098907878842574 | 48.27954487578717 | 48.27235012201497 | [20-01-plain.txt](../scripts/20-01-plain.txt) |
| 2 | dspark | 67.681090229068 | 65.68223257352084 | 67.681090229068 | 81.5505028256803 | [20-02-dspark.txt](../scripts/20-02-dspark.txt) |
| 3 | dspark | 65.91304493429571 | 65.91304493429571 | 65.47498428736269 | 80.8376668703359 | [20-03-dspark.txt](../scripts/20-03-dspark.txt) |
| 4 | plain | 48.313981693646376 | 48.26738193065793 | 48.39821979269355 | 48.313981693646376 | [20-04-plain.txt](../scripts/20-04-plain.txt) |

Run `python3 21-verify.py >21-verify.txt` in the scripts directory. [21-verify.py](../scripts/21-verify.py) checks all timings and lengths, compares each measured digest against P08 and also reads the original plain continuation records from P06 and P07. Its first draft missed the first row in each Rust log because the test harness prints its name on the same line. Stripping that exact prefix recovered the matching sixth row. [21-verify.txt](../scripts/21-verify.txt) retains the original precision. All 36 measured results match their original plain counterparts. All report 160 tokens, finish on length and have zero cached prompt tokens. Both single-row continuation controls match at all six lengths.

| Metric | Plain (18 requests) | DSpark (18 requests) |
|---|---:|---:|
| Pooled median tok/s | 48.27456189377531 | 66.77962557075541 |
| Minimum to maximum | 48.04251043530085 to 48.61087914575372 | 65.38794812323515 to 82.00319576871927 |
| Median first event ms | 135.668365 | 135.8133025 |
| Code median tok/s | 48.18314490475025 | 65.74978554123044 |
| Prose median tok/s | 48.33888233424036 | 66.65937556103279 |
| Math median tok/s | 48.29316590783067 | 81.00609547784958 |

Ratio of medians 1.383329500. The DSpark runs consumed 1128 rounds, 3912 drafted, 1734 accepted, and 40544.9 reported verify ms. After excluding the first token of each request, $18(160-1)/1128 = 2.5372340$ positions per round. Dividing by mean round cost 35.94406 ms gives 70.59 tok/s. This ratio of sums has different weighting from the client median and ignores other time.

## P11 · Window regression and CUDA checks

[22-sanitizer.sh](../scripts/22-sanitizer.sh) temporarily disables just the per-row local branch. [22-sanitizer.txt](../scripts/22-sanitizer.txt) shows the toy test first fails at row 4, tap 0, column 0, 0.13476563 vs 0.13671875. Position 60 plus row 4 reaches the first shift in a 64-token window. Restoring the branch passes. NVIDIA Compute Sanitizer 2025.3.1.0 resides in /usr/local/cuda/bin. Its first memcheck found a CUDA_ERROR_INVALID_VALUE setting the maximum dynamic shared memory. The runner intentionally retries a smaller size, so the ordinary Rust test passed. It stopped the sanitizer script before synccheck.

Inspected `Kernels::load_auto`. It tried 98,304 dynamic bytes on `q4_gdn_prefill_chunk32` even though that function uses 15,488 static bytes and the only launcher requests zero dynamic bytes. Removed that one function from the opt-in set, preserving the rows kernels. The existing release measurements above precede this loader cleanup. [23-rescan.sh](../scripts/23-rescan.sh) rebuilt the toy and ran it with the same sanitizer, with driver errors still enabled. [23-rescan.txt](../scripts/23-rescan.txt) shows zero errors from both memcheck and synccheck, then 15/15 kernel smoke tests passed. Scope is this fixture. No full-model sanitizer claim. The first raw log is stored with the one empty separator's trailing space removed.
