---
Title: Experiment log and numerical results
Ticket: GB10-031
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
LastUpdated: 2026-12-14T10:47:20.076220551-05:00
WhatFor: ""
WhenToUse: ""
---

# Native Qwen4 slot comparisons

## M01 · 2026-12-14 15:49 UTC · Confirm the earlier discrepancy

The [GB10-020 trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/05-parallel.txt) covers two 128-token greedy requests with two active slots and DFlash2. The [GB10-023 trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/scripts/08-inkplain.txt) uses the same prompts on Inkling with speculation disabled. Run `python3 00-revisit.py` in this ticket's scripts directory. [Source](../scripts/00-revisit.py), [reduction](../scripts/00-summary.txt). Within each pair the complete request SHA-256, history SHA-256, prompt length, generation cap and delivered length agree. The model, request order and scheduling path are independent axes. A fixed request produced different text on overlap.

| Engine | Prompt | Equal leading characters | Serial / simultaneous total characters |
|---|---|---:|---:|
| Qwen4 | Python LRU | 57 | 490 / 551 |
| Qwen4 | Customer records | 137 | 295 / 295 |
| Inkling | Python LRU | 48 | 436 / 435 |
| Inkling | Customer records | 24 | 258 / 261 |

These are Unicode character positions, not token indices. The Qwen4 completions first disagree at an import and within the numeric fields respectively. They are sufficient to reproduce the user-visible observation. They cannot distinguish different target arithmetic from erroneous memory references. The Inkling comparison requires separate controls because the two implementations do not use the same batching code.

## M02 · 15:55–15:57 UTC · Freeze a deterministic experiment

At `d57cf0b` the native `Qwen4Cuda` stores recurrent state in BF16 when multiple slots are allocated, even with only one request active. The hyper-connection projection uses the two-way reduction on one row and on single-request speculative blocks, but a different reduction on batches. In `step_batched_slots` a short-context bucket chooses the graph branch even if graph capture is disabled, leaving no launch in the empty graph case. The indexer's ring capacity differs at multi-slot prefill and at single-slot prefill. Those observations give separate candidate explanations. This stage does not attribute any result to them.

The existing GB10-024 build script accepts a replacement `00-probe.rs` fragment at the parity branch. The minimal host probe `printf 'fn main() {println!("ok");}\n' | rustfmt +1.90.0 --edition 2021 --emit stdout` produced a formatted function with rustfmt 1.8.0. The combined Rust source parsed successfully. An [archived syntax-check source](../scripts/00-joined.rs.gz) has uncompressed SHA-256 `33814037baa02d8570fea7fe864dae727aab208c9687023a1085a68fcd2de08f`. The injector adds a separating newline. Use its recorded hash for the actual build. `bash -n` accepted all three shell scripts and Python compiled the reducer. This establishes syntax only.

[00-probe.rs](../scripts/00-probe.rs) uses the native tokenizer, chat renderer and worker APIs. It sets the slot count separately for each test process. The serial reference is `generate_stream` with no draft. The scheduled calls use `reset_seq_slot`, `prefill_ragged_slots`, `step_batched_slots` and `step_batched_spec_slots`. Distinct runs place the same request in slot zero and one, swap physical slots while retaining active order, swap order while retaining slots, and duplicate the input to test prefix cloning. Each returns raw ID lists without stopping on text. The case limits reproduce the archived requests or use shorter diagnostics for dispatch and long contexts. Group sizes test two and three, graph buckets 4 and 8, then optionally the sixteen-row arithmetic switch and maximum capacity.

[01-build.sh](../scripts/01-build.sh) preserves the original server source and restores it on exit. The four variants change neither the CUDA kernels nor the checkpoint. They test the original, the two-way row reduction for up to sixteen batched rows, FP32 recurrent storage, and their combination. [01-run.sh](../scripts/01-run.sh) adds controls for explicit eager execution, a batch spanning the 2,048 attention boundary and positive-temperature selection with a presence penalty. The per-position sample step is the production increment with wrapping addition. [01-matrix.sh](../scripts/01-matrix.sh) orders these calls. Run `bash <ticket>/scripts/01-matrix.sh penalty` from the experiment parent with the GB10-024 injection harness and GB10-022 input bundle available. The Spark tmux session `gb31-matrix` waits for `gb22-corpus` to end before beginning even the first build. No timing samples from the two tickets should overlap. The complete ID list and timing are compared by [01-analyze.py](../scripts/01-analyze.py). Include the original references first.

## M03. Move the graph-mode test to the branch that selects execution

At `6e08dfd1d002c51bb56f61b1523aa21d56a101f5` the short batch bucket is selected only when the request has short context and graphs are enabled. Before the change, a recognized bucket followed the graph branch even when `ensure_graph_batch_short` returned successfully without capturing. The optional graph was then absent. Only the other branch executed the eager forward. `sample_logits_gpu` could read stale scratch. A batch size of one does not exercise this path because the smallest captured bucket is two.

The final patch removes the redundant inner flag test and uses the same branch decision as the other batch paths. The Rust file parsed under rustfmt 1.90 and `git diff --check` passed. Hardware comparison queued at 17:08 UTC on the `slots37` Spark tree. From the parent use `bash slots37/$D/scripts/02-graph.sh slots37` with the original matrix inputs. It runs the same 16-step direct client four times across graph and eager with greedy and seeded sampling. The two single-slot replays, two ordinary reference streams and one two-row call produce six streams per setting. `python3 02-graph.py 02-graph.txt` compares the two executions for all 12 combinations. A passing result here would not establish numerical agreement between different batch shapes.

## M04 · 2026-12-14 17:38–17:39 UTC · Separate equal inputs and equal physical shapes

Run `python3 03-probe.py` in the scripts directory. A [stand-in matrix](../scripts/03-probe.py) with swapped rows and exact duplicate IDs [produced](../scripts/03-probe.txt) one interval/s from two one-interval completions sharing the same two-second timer. The swapped pair was equal and the duplicate check found one distinct row. `python3 03-reduce.py 01-matrix.txt` checks all ten sections before invoking the original `01-analyze.py` once in acquisition order. Temporary split files stay inside this ticket. That keeps the same reference map across variant builds and uses the prompt token sequence and sampling regime as the key. [03-reduce.py](../scripts/03-reduce.py) reports permutations and duplicates separately from matches to the isolated single-sequence reference. The empirical intervals/s include paired step overhead and CUDA graph setup. They exclude prefill and have a different time boundary than client rates.

## M05 · 17:48:37–17:55:29 UTC · Direct multi-slot matrix

Tmux `gb31-matrix` returned 0. [Raw data](../scripts/01-matrix.txt), SHA-256 `1ceb12067c2c886a6a66dbcb495534c19ba353a4c5a2ca254d736ae7bd059637`. Run `cd scripts && python3 03-reduce.py 01-matrix.txt >03-summary.txt` from this ticket. The [comparison](../scripts/03-summary.txt) found 17/17 permutations and 20/20 repeated-row groups stable within a fixed physical layout. The latter include two or four instances per group. Equal outputs in this sample only cover the exercised placements and prompts.

| Build and case | Total rows | Same as reference | Same as local control |
|---|---:|---:|---:|
| Stock primary | 30 | 8 | 14 |
| Stock eager | 6 | 4 | 4 |
| Stock short and long | 6 | 2 | 5 |
| Stock sampled | 14 | 6 | 9 |
| Rowwise HC only | 10 | 0 | 8 |
| FP32 state only | 10 | 4 | 7 |
| Both primary | 30 | 28 | 28 |
| Both short and long | 6 | 4 | 4 |
| Both sampled | 14 | 14 | 14 |
| Both through eight | 48 | 38 | 38 |

Control rows count in the totals. These rows are dependent comparisons, not an accuracy sample. The ordinary reference is indexed by full input token list and greedy or sampled mode. The 2,049-token input has no dedicated single-slot run in this version. Its reference is the first two-slot native sequential result at BF16, so the mixed comparison must be rerun. In the draft-enabled case without native controls, the local control for a pair is its own ordinary batch. The `RATE same_as_native` field only compares within a single process. The `CASE ordinary_prefix` field follows the reference across builds.

With both changes, the two primary mismatches come from two identical code inputs with DFlash2, at generated index 56. The eight-slot experiment finds the same two mismatches plus duplicated code rows for three, four and eight active slots. At three slots even the default width eight exceeds the sixteen-row precision boundary. At two slots the history extension can select sixteen and pass 32 rows. Test that explanation by preventing a wider dispatch at two active slots. On the original forced-eager two-row test both requests disagreed immediately after prefill, at generated index one, consistent with M03.

One sampled pair took 254 intervals / 2.858783 s = 88.8490 intervals/s originally and 254 / 2.621303 s = 96.8984 with both changes. At eight slots, ordinary and draft runs took 1.611600 s and 0.968747 s for 504 intervals each. Their 312.7327 and 520.2594 aggregate rates are short, unreplicated development diagnostics on repeated direct API input. They include the CPU batch loop and omit prefill. They should not be compared with a published service wave.

The extra recurrent state for the native 40-layer checkpoint is 30 GDN layers × 32 heads × 128 × 128 elements × two extra bytes = 31,457,280 bytes per slot. An unguarded blanket change would charge 1,920 MiB across 64 slots. Verify allocation and arithmetic together. GB10-032 changes the layout of the long input, so recheck both with the corrected indexer.

## M06. Test the change of arithmetic above sixteen rows

At 18:30 UTC queued `gb31-width` on a clean `equal31` tree with the engine at `738b1c0`. The updated `01-build.sh` still implements the earlier four variants. A fifth, `wide`, keeps the rowwise HC projection and bypasses MXFP8 activation scratch in the trunk and vocabulary projection up to 64 rows. This is the first full tile of `ink2_w8a16_gemm_m64`, and it fits the two partitions of the 128-row minimum HC temporary. Above 64 rows the test deliberately retains the existing implementation. No assumption of identical accumulation order follows from that choice. There are no new public flags. A dry substitution test found the expected three HC site changes and two activation scratch changes only in the wide build. Bash parsing passed.

Execute `bash equal31/$D/scripts/04-width.sh equal31`. The baseline uses both changes up to sixteen. Compare the short and 2,049-token pair against a one-slot reference, the native and repeated pair with and without the extended proposal width, and mixed sizes 3, 4 and 8 with the original 64-token sweep. All runs use the corrected QSA layout from GB10-032. The prior matrix remains valid for the earlier layout only.

## M07. Verify the repaired no-graph control

The [eager check](../scripts/02-graph.sh) spanned 19:16:53–19:18:37 UTC on the Spark, after `6e08dfd`, with `LUNATIC_SLOTS=2` and the same short no-draft harness as M05. It enabled and disabled `Q4_NO_GRAPH` for both greedy and sampled cases. Use `python3 02-graph.py 02-graph.txt >02-check.txt` in this scripts directory. The [raw output](../scripts/02-graph.txt) has SHA-256 `f6a0d999229db360afa6820ed66771137f35354932163e3006e8b3cd044784bd`. All [12 pairs](../scripts/02-check.txt) agree on all 192 tokens, including the comparisons for individual slots. This isolates the execution switch. Agreement across different execution widths remains a separate test.

## M08 · 23:01 UTC · Reuse the stream comparator before opening the width result

The original comparator expects nine sections in one exact order. The [new switch](../scripts/03-reduce.py) checks the six registered sections for the two variants in M06, then uses the original per-row and within-shape calculation. Run `python3 03-reduce.py 01-matrix.txt | cmp - 03-summary.txt` and `python3 03-probe.py | cmp - 03-probe.txt` from the scripts directory. Both comparisons returned zero, with identical bytes. For the new run, use `python3 03-reduce.py 04-width.txt.gz --width >04-summary.txt`. The names `both` and `wide` denote experiments. No production choice follows solely from the matrix.

## M09 · 2026-12-14 23:05:35–23:10:33 UTC · Reject an indiscriminate extension to 64 rows

Use the procedure in M06 and M08. [Recorded stream](../scripts/04-width.txt.gz) and [derived table](../scripts/04-summary.txt). For the 2,049-token partner, each variant preserved seven of eight single-stream comparisons. The short code row at index 31 produced 198 instead of 78994 under both variants only when paired with the long prompt. Comparing cross-width references and within-batch consistency led to different results.

| Group | `both` exact streams | `wide` exact streams |
|---|---:|---:|
| Mixed short and 2,049-token input, through 64 outputs | 7/8 | 7/8 |
| Two slots, paired, swapped, duplicated, with and without W16, through 128 | 32/34 | 34/34 |
| Sweep, through 64 outputs | 38/48 | 40/48 |

Under `both` only the two duplicated code rows in `verify specclone` differed in the twin series, at index 56. They agreed with one another. All 18 order checks and 32 duplicate sets across the full experiment were consistent within the same execution shape. Across shapes the wide intervention did not preserve the ordinary reference at batch sizes three, four or eight. At eight slots, 504 measured generation intervals took 0.934483 s under `both` versus 2.504175 s under `wide`, respectively 539.3354 and 201.2639 intervals/s. This is a single directional screen. The broader policy both failed the equality objective and imposed a substantial cost.

## M10 · 23:25 UTC · Register controls against the integrated code

The GB10-054 merge changed the runner. Use `bash precision31/$D/scripts/05-paired.sh precision31` on the isolated `f208b4c7c213278c2b93d44ab7a14eed83ced3b0` tree, with the ticket probe, the GB10-024 build script and GB10-022 inputs. [The controller](../scripts/05-paired.sh) compares the original and the narrow combined intervention on primary, sampled, long-partner and sweep inputs. The extra controls disable W16, the small MoE implementation or graphs individually on the same combined build. The expected section order is explicit in `03-reduce.py --paired`. Replaying both archival reductions with the extended script produced identical output. Do not infer a shipping policy before the paired checks.

## M11 · December 14 23:58:46 UTC · Rebuild the probe for the upstream runner

[First attempt](../scripts/05-failure.txt) failed before any inference. The v0.4.8 `crates/cli/src/bin/perf_qwen4_cuda.rs` dispatcher now opens an enum with `Tp1` and `Tp2` variants. Injecting the old direct-worker experiment yielded 20 compile errors, including E0609 on `cfg`, `n_slots` and `chunk`. The benchmark was accessing fields of the outer enum. The application still compiled.

Use [05-run.sh](../scripts/05-run.sh) instead, invoking `bash precision31/$D/scripts/05-run.sh precision31` on the same archive. It creates a disposable copy of the probe in the ticket and applies [05-tp1.py](../scripts/05-tp1.py) before the usual injection. A refutable Rust pattern selects the existing single-device worker, so the direct probe uses the same object as it did at v0.4.7. This is a test-only choice. The production CLI retains its multi-GPU interface. GB10-058 uses the same helper to inject its own worker experiment. Its successful compilation is an independent check of the insertion site.

## M12 · December 15 00:12:06–00:20:17 UTC · Separate reference rows from nontrivial comparisons on v0.4.8

The amended M11 launcher completed eleven sections. [Paired transcript](../scripts/05-paired.txt.gz) SHA-256 `72aaf28b4487b335c1a6e479dbef10ca41e551d33e188dbda8f31137b44336ba`. In the scripts directory run `python3 03-reduce.py 05-paired.txt.gz --paired >05-summary.txt` and `python3 05-review.py >05-review.txt`. The former includes the reference rows and the latter excludes them. [Detailed rows](../scripts/05-summary.txt), [fixed-reference counts](../scripts/05-review.txt). The seven distinct reference keys are prompt IDs, sampling mode and output length. All repetitions of a single-slot reference agreed on the full sequence, so the second analysis keeps the first as a fixed reference.

| Run | Single-slot controls | Other ordinary matches | Drafted matches |
| --- | ---: | ---: | ---: |
| Base primary | 2 | 0/22 | 0/6 |
| Base sampled | 2 | 4/12 | — |
| Base long partner | 2 | 2/6 | — |
| Base sweep | 2 | 0/25 | 9/21 |
| FP32 state and rowwise HC, primary | 2 | 22/22 | 4/6 |
| Same, sampled | 2 | 12/12 | — |
| Same, long partner | 2 | 6/6 | — |
| Same, sweep | 2 | 25/25 | 11/21 |
| Same, primary without W16 | 2 | 22/22 | 6/6 |
| Same, long partner without MoE M8 | 2 | 6/6 | — |
| Same, long partner without graphs | 2 | 6/6 | — |

The base primary code rows first diverged at index 31 for ordinary and 7 for speculative. The corresponding structured rows first diverged at 51 and 80. The combined arithmetic change left two identical speculative code rows diverging at 56. Suppressing the 16-position extension recovered both. The sweep still had eight additional code rows diverging at 14. All 35 within-batch duplicate groups and all 25 same-shape permutations matched. This pattern supports a shape effect. It does not show cross-request contamination or establish a quality ranking.

| Same probe and timer | Base intervals/s | Combined | Combined without W16 |
| --- | ---: | ---: | ---: |
| Two slots, 254 ordinary intervals | 96.5305 | 95.5264 | 96.4549 |
| Two slots, 254 drafted intervals | 102.1556 | 134.2336 | 146.4189 |
| Two slots, 254 sampled intervals | 85.6967 | 95.3239 | — |
| Eight slots, 504 ordinary intervals | 337.7687 | 320.1437 | — |
| Eight slots, 504 drafted intervals | 447.0316 | 506.9950 | — |

Each cell is a single directional screen. The direct probe times generation after prompt processing, sharing one timer across simultaneously active rows. Different continuations can change acceptance. No production arithmetic policy follows from this result alone. [GB10-060](../../GB10-060--evaluate-two-slot-qwen4-parity-and-throughput-on-one-dgx-spark/reference/02-experiment-log-and-numerical-results.md) tests whether the exact two-slot result transfers to other prompts. The independently reproduced eager graph defect was corrected in `6e08dfd`. GB10-043 and GB10-058 separately own capacity and per-chunk reduction behavior.
