---
Title: Experiment log and numerical results
Ticket: GB10-008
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
LastUpdated: 2026-12-13T20:55:45.746291478-05:00
WhatFor: ""
WhenToUse: ""
---

# Compact proposal experiments

All times in this record are UTC on 14 December 2026. Run Spark shell scripts in the parent of the isolated source trees. Save stdout and stderr. GPU measurements are serialized in tmux. The checkpoint, validation path and public request clocks are unchanged from GB10-005. GB10-007 measured the proposal vocabulary projection at approximately 2.04 ms per verification round. Every experiment here preserves the complete target projection, including the unpadded token bound.

## P01 · 02:05:21 and 02:06:03–04 · Rank candidate tokens offline

Copy GB10-007 `scripts/03-fp8.txt` unmodified to `gb7-fp8.log` alongside the `df2` directory. Run `bash repo/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/00-recall.sh`. The SHA-256 of the input is `8df776ea921e58c42d83bea7a1b2cf47594b981d37cde6d4e977207a0aa4f195`. NumPy 1.26.4 reads only the relevant BF16 tensors from the target's MTP and the Inco drafter. Rank unpadded IDs by the indicated score, ties by smaller ID. The initial [screen](../scripts/00-recall.txt) tested seven scores. [The extension](../scripts/01-inverted.txt) adds inverse magnitudes and relative norms. The saved script includes both.

For each of 1,081 anchors in seven existing cases, count all seven selected guesses and their 16 candidates, including guesses past the final output. A correct prefix at depth j requires every earlier guess through j to match an available truth position. For the context column add all prompt and earlier generated IDs including the current anchor. No case needed ring eviction. There were 7,567 guesses, 3,596 correct prefix positions and 121,072 candidate occurrences. Counts below are omitted occurrences. These are diagnostic statistics over overlapping histories, not independent trials.

| Score | Static size | All guesses | After adding context | Correct after adding context | Top 16 occurrences absent from static |
|---|---:|---:|---:|---:|---:|
| Qwen style | 36,864 | 3,767 | 1,725 | 616 | 72,348 |
| Markov W1 row norm | 28,672 | 160 | 116 | 17 | 4,584 |
| Markov W1 row norm | 36,864 | 51 | 46 | 10 | 2,390 |
| Markov W1 row norm | 61,440 | 7 | 7 | 0 | 585 |

At 61,440 every omitted guess also lies outside the seen context. Thus a fully static head loses zero of these correct guesses. This implication is valid here because the omitted counts agree before and after context. Missing other candidates can change selector normalization and paths. CPU NumPy summation and native scalar accumulation may break close ties differently. Confirm with the full implementation.

## P02 · 02:13:41–02:14:34 · Materialize and compile three tables

Create the isolated tree `compact` with GB10-002 `scripts/01-tree.sh` and overlay the changed sources including `crates/cuda/src/mtp.rs`. Run `bash compact/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/02-build.sh compact` once per clean tree. [Build hashes and output](../scripts/02-build.txt) include the tied-row and padded-ID unit test. These are development binaries with optimization level 1 for Rust, optimized CUDA kernels, no Rust debug sections. The initial source set a provisional cap of 36,864, equal to the existing Qwen static size. The sweep replaces that one number in a disposable tree, copies each binary and restores the source. After selecting the default the reproduction script was generalized to find either initial cap. The final production branch additionally requires SM 12.1.

The other two capacities use the same 4,096-row gather chunks. They leave one such chunk below 32,768 and 65,536 respectively, the context reserve in the original design. We dropped the context ring for Inkling once P01 showed why it added little. The code still uses the same gather for a fully initialized static table. The target uses none of these choices.

## P03 · 02:18:05–02:22:43 · Reverse-order HTTP measurement

Run `bash repo/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/03-sweep.sh compact g8` from the parent with the GB10-004 server scripts in the same staging tree. [Run order, file hashes and launch medians](../scripts/03-sweep.txt) correspond to `03-1-full.txt` through `03-8-full.txt`, copied from `g8-1-full.txt` through `g8-8-full.txt`. The order is full, 36,864, 28,672, 61,440, 61,440, 28,672, 36,864, full. The control sets `INK_FULL_MTP=1`. Run GB10-004 `scripts/21-verify.py` with one `mode=/absolute/log` argument per file in that order. [All group and case metrics](../scripts/04-check.txt) refer to the nine measured streams in each launch. No warmup or canary enters the medians.

| Draft rows | Pooled tokens/s | Code | Prose | Math | Rounds | Drafted | Accepted | Total verification ms | ms/round |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Full | 73.346931 | 73.346931 | 71.000901 | 101.711032 | 849 | 3,654 | 2,013 | 35,719.6 | 42.072556 |
| 36,864 | 76.346464 | 76.346464 | 74.548694 | 104.036826 | 855 | 3,762 | 2,007 | 34,392.5 | 40.225146 |
| 28,672 | 76.957918 | 76.957918 | 74.857664 | 105.791226 | 849 | 3,714 | 2,013 | 34,039.9 | 40.094111 |
| 61,440 | 77.608937 | 77.608937 | 73.891140 | 106.442356 | 858 | 3,591 | 2,004 | 34,105.9 | 39.750466 |

All 72 response hashes match their plain controls. The 61,440 choice gained 5.81% on the pooled median despite nine extra rounds over 18 responses. The 28,672 choice used 66 ms less summed verification time across those 18 responses, with higher omissions. Choose 61,440 for coverage. The narrow range between compact configurations deserves less weight than coverage on the independent cases. Require separate release and safety measurements.

## P04 · 02:27:55–02:31:54 · State, model parity and Compute Sanitizer

Run `bash compact/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/06-tests.sh compact` from the isolated parent. The [complete transcript](../scripts/06-tests.txt) includes the hashes from 08d119c and per-suite results. Required sibling fixtures are GB10-005 `scripts/{09-state,11-tests,12-safety}.sh` and GB10-004 `scripts/11-state.rs`, placed at the original paths relative to the tree. This mode sets `LUNATIC_REQUIRE_GPU=1` for the CUDA tests. Test counts are 4 library, 15 kernel smoke, 11 MTP, 9 Qwen4, 7 runner and 5 CLI, 51 total. The one compiler warning is the existing unused mutable binding in the CUDA-only server build.

The additional generated CUDA state test passed all 24 continuations at six prefix lengths. For each prefix, the script compares the greedy tokens, position, draft length and continuation after the presented guess sequence. Compute Sanitizer ran memcheck and synccheck once each on names containing `df2` and once each on `mtp_shortlist_gather`. All four reported zero errors. This is targeted coverage of those launches, not a device-wide sanitizer result. Every compact run logged 61,440 rows.

The explicit model comparison matched 34/34, 96/96, 77/77, 96/96 and 96/96 tokens. Acceptance counts were 27/41, 82/102, 41/101, 80/93 and 52/111. This is 399 output positions and five exact sequences. The long-running release compilation started at 02:22 UTC on a separate tree. No other GPU consumer from this investigation overlapped P04.

## P05 · 02:22:50–02:38:54 UTC · Freeze the production build

From the GB10-002 isolated workspace run `bash repo/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/05-release.sh slim` after overlaying the production sources in 08d119c on the archive at 3b3fc97. [Complete log](../scripts/05-release.txt) records the ordered source digests, output digests and build time. All launches in P06 used this one pair of binaries. Setting `INK_FULL_MTP=1` selects the control at load time. The GB10-011 extension added other binaries only. Verify the two digests against the first lines of P06 before reusing incremental builds.

## P06 · 02:42:26–02:50:32 UTC · Confirm under release settings

Run `bash repo/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/07-confirm.sh slim confirm8` once with an unused file prefix. Preserve `confirm8-*.txt` under the `07-` prefix in this ticket. See [complete direct output](../scripts/07-confirm.txt), [HTTP aggregates](../scripts/08-check.txt) and [category aggregates](../scripts/08-types.txt). From the repository root rerun the two reducers with absolute paths, setting `D=ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10`.

```bash
python3 ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/21-verify.py full="$PWD/$D/scripts/07-1-full.txt" compact="$PWD/$D/scripts/07-2-compact.txt" compact="$PWD/$D/scripts/07-3-compact.txt" full="$PWD/$D/scripts/07-4-full.txt"
python3 ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/03-summary.py "$PWD/$D/scripts/07-types-full.txt" "$PWD/$D/scripts/07-types-compact.txt"
```

Both release parity suites scored 5/5. At 39 input and 128 generated tokens, direct full rates were 125.56 and 124.46 tokens/s (mean 125.01), compact 128.45 and 128.01 (128.23, +2.58%). See GB10-004 for the stream timer and GB10-006 for the eight-category estimator. All 36 measured short outputs matched the control. No measured prefix hit the cache.

| Mode, 18 streams each | Pooled median | Code | Prose | Math | Median first ms | Rounds | Drafted | Accepted | Verify ms | ms per round |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Full | 72.470184 | 72.470184 | 69.859242 | 101.536969 | 139.579 | 855 | 3,645 | 2,007 | 36,142.9 | 42.2724 |
| Compact | 74.988192 | 74.988192 | 71.158436 | 105.135578 | 141.821 | 855 | 3,669 | 2,007 | 35,146.1 | 41.1065 |

The release short median gained 3.47%. First content arrived about 2.24 ms later at the median. On the native 40 prompts the mean of category medians increased from 105.5375 to 108.6000 (+2.90%). Full and compact each emitted 7,773 tokens with 40 natural stops and the same 40 response hashes as the GB10-006 plain control. Coding, math, JSON, HTML, prose, narrative, summary and counting medians were respectively 138.8/143.8, 120.1/125.2, 125.9/131.8, 112.3/116.6, 60.5/62.3, 57.3/59.9, 65.8/66.5 and 163.6/162.7 tokens/s. Counting declined slightly.

The longer set needed 1,967 vs 1,985 rounds, with 9,219 vs 9,066 guesses and 5,877 vs 5,860 accepts. Total verification cost fell from 85,699.9 to 82,471.8 ms (43.569 to 41.548 ms per round). This saves 3,228.1 ms even after the additional 18 rounds. The long set ran once per configuration in full-first order. Use it as a check on the direction of the effect. Repetition over more independently drawn requests is needed for a precise estimate.
