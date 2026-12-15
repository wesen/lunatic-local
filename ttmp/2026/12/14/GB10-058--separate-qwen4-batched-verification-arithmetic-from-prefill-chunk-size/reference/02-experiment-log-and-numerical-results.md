---
Title: Experiment log and numerical results
Ticket: GB10-058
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
LastUpdated: 2026-12-14T18:51:12.691621772-05:00
WhatFor: ""
WhenToUse: ""
---

## H01 · December 14 23:51–23:54 UTC · Drive the original reduction through the same rows

Start at `db9d965`. [GB10-043 B06](../../GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/reference/02-experiment-log-and-numerical-results.md) fixed the final candidate block and found a changed answer at active sizes five and eight. The 46-token prompt fits in the smallest chunk. Disable HC down splitting and the original mismatch vanishes on all seven sizes. Preserve the ordinary Spark launch at chunk 2,048 as the comparator. Enlarging all verifier tensors to the full prompt-chunk size would waste the memory saved in GB10-043. Disabling split-K for all batched work would change the default output.

The first source probe extracted the new tests and the old rule, represented as `hc_batch_limit(chunk, verify_rows, spark) = chunk`. Running [01-host.py](../../GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/01-host.py) from the repository root with Python 3 and rustc 1.90.0 gave one pass and [one failure](../scripts/00-red.txt) at m=32, chunk=64. The requested split was one versus four at the reference. At 23:53:27 the [same tests](../scripts/00-green.txt) both passed using `8b837d615b95ff034d5ad6509f54ece990f24ddd`. Rustfmt parsed `crates/cuda/src/qwen4_runner.rs` with `+1.90.0 --edition 2021 --emit stdout`. This is a syntax check. The subsequent device build executes the tests inside the real crate.

For an ordinary single-device SM121a multi-slot batch, let V be the largest supported row count for the configured slots and draft, M the actual rows, C the effective prompt chunk. For V ≥ M, `4*M <= 4*min(V,512)` is equivalent to `M <= 512`. The literal 512 comes from the prior condition `4*M <= 2048`. Preserve the small-row branch for M ≤ 16. For all other runners and for prompt work retain C. The split implementation still tests the feature flag, supported hidden size and GEMM capability at launch.

## H02 · December 15, before 00:03:31 UTC · Prepare the paired device build

Create `reduce58` from `git archive 8b837d6 Cargo.toml Cargo.lock README.md crates` and place the complete commit ID followed by a newline in `.probe-root`. Overlay these files at their checkout paths inside it.

- [Reverse patch](../scripts/00-control.patch.gz), [probe](../scripts/01-probe.py) and [launcher](../scripts/01-trial.sh) from this ticket. Generate the patch from the repository root with `git diff -R db9d965 8b837d6 -- crates/cuda/src/qwen4_runner.rs | gzip -n`.
- GB10-043 `00-probe.rs`, `02-instrument.py`, `02-measure.rs` and `04-force.py`.
- GB10-024 `00-build.sh`, GB10-022 `inputs.json` and [the v0.4.8 TP1 selector](../../GB10-031--reconcile-native-qwen4-cuda-decoding-across-request-slots/scripts/05-tp1.py). The latter is required by the new CLI dispatcher.
- Run `bash reduce58/$D/scripts/01-trial.sh reduce58` from the Spark parent containing `weights/q4` and `weights/draft`. The launcher refuses an unexpected source blob, injects the same test code into both runners and restores the archived file on exit. Apply the inverse patch from the root of the isolated tree. Running Git from a nested directory can skip paths outside it.

Run two third-round protocols. The middle round exercises 16 positions by extending a history. The final eight positions use either pinned candidates or the real drafter. At 2 and 8 configured slots test chunks 64 and 2,048 in the control, then add 4,096 for the fix. At 64 configured slots the effective chunk has a 2,048 ceiling. This yields 28 separate launches. For 64 slots use active counts 5, 9, 16, 32 and 64. These preserve the original divergent cases, include intermediate split and allocation boundaries, and exercise the 1,024-row maximum.

## H03 · December 15 00:03:31–00:09:23 UTC · Reject the batch-only correction

Both native shape tests passed. All 28 instrumented runs terminated successfully. [Transcript](../scripts/01-trial.txt.gz), uncompressed SHA-256 `661a33ea4d24eeb09890530e3a56e7f22b73b9d035192a4752e4b580f23e667f`. Run the strict reducer and diagnostic separately in the ticket scripts directory.

```sh
python3 02-report.py 01-trial.txt.gz
python3 03-cross.py 01-trial.txt.gz >02-diagnostics.txt
```

The first reduction required a newline after `ENDTEST` that the section splitter had already consumed. Check for exactly one complete line instead. The corrected [strict failure](../scripts/02-failure.txt) is substantive. At eight slots and chunk 64 the reference chose 18904 at index 14, and `8b837d6` accepted 14856 and continued with 1120. [The diagnostic](../scripts/02-diagnostics.txt) shows that all comparisons at chunk 2,048 and, where available, 4,096 passed. At chunk 64 the previous program matched four of seven forced groups and one of seven natural groups. The batch-only change matched **one of seven in each protocol**. These are comparisons to the v0.4.8 control at 2,048. Do not substitute the earlier v0.4.7 control from GB10-043.

`prefill_ragged_slots` groups identical prompts. One lead slot invokes `prefill_slot`, which calls `forward_body` with `batched=false`. `clone_seq_slot` propagates its state to all duplicates. A 46-row prefill needs 184 rows for the four-way reduction. A chunk limit of 64 selects a single pass even though there is no prompt split. The v0.4.8 verifier received a different initial state. Correcting its arithmetic alone leaves this state difference in place.

## H04 · December 15 00:10 UTC · Complete the factorial experiment

Run [03-cross.sh](../scripts/03-cross.sh) after H02 with `bash reduce58/$D/scripts/03-cross.sh reduce58`. Keep the 46-token prompt and chunk 64, reuse the two fixed buffers and change just the test selecting a split. The prompt-only control uses the default criterion in the unbatched prefill. The joint control uses it in both phases. The largest new partial use for prefill is 184 rows, below the 256-row minimum HC capacity in this specific experiment. The same dispatch would not by itself cover a larger prompt. A production correction needs to size the partials for all reachable prompt sizes.

## H05 · December 15 00:20:17–00:22:43 UTC · Joint dispatch restores both protocols

[Raw second half](../scripts/03-cross.txt.gz) uncompressed SHA-256 `026a8c02856341769c87dfc5f96cd4a48213ef8e32e61c5451a380ed96ae7648`. Run `python3 03-cross.py 01-trial.txt.gz 03-cross.txt.gz >03-comparison.txt`. [Factorial table and first differing IDs](../scripts/03-comparison.txt). Each cell counts complete matches against the ordinary 2,048 control at identical active and configured slots. A match requires the same prompt anchor, accepted tokens, per-round widths and end positions. The underlying Rust test checks every member of a duplicate group before printing one row.

| Default-equivalent prefill | Default-equivalent verification | Forced pass count | Natural pass count |
| --- | --- | ---: | ---: |
| No | No | 4/7 | 1/7 |
| No | Yes | 1/7 | 1/7 |
| Yes | No | 4/7 | 0/7 |
| Yes | Yes | **7/7** | **7/7** |

The initial partial fix was insufficient. Changing only the lead state can even make all seven natural groups disagree. For this fixed prompt, reserving partial rows for both stages is the first intervention that reproduces every original result. Cross-slot equality to a single-user oracle is a different property and remains the subject of GB10-031 and GB10-060.

## H06 · December 15 00:19:32–00:24:02 UTC · Cover longer prompt shapes in the actual allocation

Extend `native_qwen4_batch_hc_preserves_default_reduction` to visit every prompt length through the selected capacity. The [original capacity](../scripts/04-red.txt) failed at 65 positions for a chunk of 65. The first two-slot verifier needs only 64 rows, which cannot cover a prompt of 65 rows at four partials each. The fixed rule is `4 * min(max(C,V),512)`. For a reachable M the inequality `4*M <= 4*min(max(C,V),512)` holds exactly through M=512. This applies to lead-slot prefill as well as batched work. Rowwise reductions and unsplit rows retain their original buffer minima. The Rust [shape tests](../scripts/04-green.txt) passed and Rustfmt parsed the production file. Commit `1336786b4e3f19ff38d4f692e91c4de0d623f7be` replaces the partial fix from H01. The runner source blob is `9e1833920596ba709329a3dbb4466c4ac223a66d`.

A minimal Rust probe confirmed that cycling a token vector and applying the explicit length produces exactly 513 IDs. [04-replay.sh](../scripts/04-replay.sh) takes `reduce58` and applies [04-joint.patch.gz](../scripts/04-joint.patch.gz) to the original `8b837d6` source. It reruns the native shape tests and all sixteen treatment launches, then compares additional two-slot prompts of lengths 65, 512 and 513 at the matching chunk and at the original default. Each prompt fits in one chunk. Splitting a longer prompt across chunks changes the mathematical execution shape, which is a separate experiment.

## H07 · December 15 00:31:52–00:35:58 UTC · Replay the complete treatment on GB10

Run [04-replay.sh](../scripts/04-replay.sh) against the archived 8b837d6 tree. The joint patch reproduces the change committed in `1336786b4e3f19ff38d4f692e91c4de0d623f7be`. The artifact contains two passing CUDA crate shape tests, sixteen trials of the treatment and three additional pairs at the prompt boundaries. The [compressed replay](../scripts/04-replay.txt.gz) expands to SHA-256 `89ff1731fd27966bbfc95b1166f8eb16978c3a871e65d6b363481795b2b2678c`. Inside scripts run

```sh
python3 04-check.py 01-trial.txt.gz 04-replay.txt.gz >04-summary.txt
```

The [checked table](../scripts/04-summary.txt) requires ordered equality of widths, consumed positions, per-round outputs and complete responses against the original 2,048-row reference for each group. Each response includes the first anchor from prefill. The device harness asserts equality of every duplicate slot before printing one representative sequence per group. Counts weight that representative by the number of slots. These are repeated positions, not independent prompts.

| Configured slots | Active slots | Effective chunk limits | Verified rows per limit and mode | IDs per forced run | IDs per ordinary last round run | Additional bytes at 64 |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 2 | 2 | 64, 2,048, 4,096 | 64 | 30 | 18 | 133,120 |
| 8 | 8 | 64, 2,048, 4,096 | 256 | 120 | 112 | 399,360 |
| 64 | 5, 9, 16, 32, 64 | 64, 2,048 | 4,032 | 2,011 | 1,892 | 1,064,960 |

All 3 × (30 + 18 + 120 + 112) + 2 × (2,011 + 1,892) = **8,646** returned positions matched. The old 64-row setting differed in five of six mode-by-capacity trials and nine of fourteen active groups. For prompts of 65, 512 and 513 tokens, respectively 8, 14 and 12 returned positions also matched the corresponding unmodified default. Their measured partial buffers used 270,400, 2,129,920 and 2,129,920 bytes. The logits capacity did not change. A prompt crossing multiple chunks, mixed prompt lengths and equality with a one-slot greedy runner remain separate questions.

### Origin of the condition

`git show 9ce565e:crates/cuda/src/qwen4_runner.rs` at lines 948–950 still gates the split reduction on `m * 4 <= self.chunk`. The original source predates this port. This experiment establishes a change in numerical behavior on our GB10 branch when an allocation setting changes. It does not demonstrate a memory safety issue, nor was a stock upstream GPU tested. The test on this branch passes with the public implementation at `c7f0b780403ebb36ecc27d2c6511b5119cceae0d`.
