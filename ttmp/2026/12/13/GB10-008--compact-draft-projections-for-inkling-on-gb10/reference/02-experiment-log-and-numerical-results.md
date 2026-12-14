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
