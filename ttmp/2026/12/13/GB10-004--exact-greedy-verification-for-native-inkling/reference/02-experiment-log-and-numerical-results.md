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
