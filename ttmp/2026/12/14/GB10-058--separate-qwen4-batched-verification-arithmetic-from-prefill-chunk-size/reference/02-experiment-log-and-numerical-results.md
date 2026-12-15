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
