---
Title: Experiment log and numerical results
Ticket: GB10-043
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
LastUpdated: 2026-12-14T13:11:27.259814978-05:00
WhatFor: ""
WhenToUse: ""
---

## B01 · 2026-12-14 18:10–18:12 UTC · Inspect the dimensions without launching an undersized batch

Supported input for this investigation is the native one-GPU Qwen4 worker, with one through 64 configured slots, an effective chunk in the existing range starting at 64, and the built-in DFlash2 with eight proposal rows and an optional sixteen-row history extension. The batch API requires at least two active slots for speculative calls. Prompt-only work and plain sampling use the same storage plan. The GGUF engine and Inkling have separate allocators.

Run `python3 ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/00-rows.py` from the checkout. The [row model](../scripts/00-rows.py) pins `8d3b984` and checks the original expressions. For each active count `b` and width `w`, the verification trunk before acceptance processes `m=b*w`. The draft commits through `commit_context_batch`, which checks that same product. At 64 prompt rows, the old target can run out of room at b=5, w=16. At b=9, w=8 even the ordinary draft block exceeds the target's 64 allocated rows. At b=8, w=16 both the original trunk and draft commit capacity are 64. The separate allocation for the layer-specific proposal buffers simultaneously reserves 1,024 rows, even for two slots.

The [enumeration](../scripts/00-rows.txt) finds 3,426 of 4,032 combinations of configured slots, active batch and width exceed 64 at this minimum chunk size. This is a count of combinations, not a measured incidence in production. At the 2,048-row chunk used in many earlier runs all these cases already fit. I did not issue an oversized GPU call on the old binary. The model reads the old Rust source and uses 30 recurrent layers, 10 attention layers, 16 key heads and 32 value heads with 128 components, and a 248,320-row vocabulary. I rechecked these dimensions on the Spark against `weights/q4/config.json`. The 16 attention heads share two key/value heads.

## B02 · 18:12–18:14 UTC · Use one verification-row capacity

Commit `3a33c2663fe8bfbd9f18a1cf` introduces `verification_rows` in `crates/cuda/src/qwen4_runner.rs`. It retains the existing minimum for the largest ordinary batch and the single-sequence tap stride. With a loaded drafter the maximum speculative requirement is slots × 16. The general activation capacity and the draft commit capacity both cover the larger of this value and the prefill chunk. The logit workspace only needs the smaller of that verification bound and the existing 256-row greedy tile. No changes to launch arithmetic or the external API are required. The simplest alternative of always allocating 1,024 rows wastes 1,736,935,680 verification bytes for two slots. Increasing the requested prefill chunk instead would change how the model splits the prompt, which can affect its output.

The [host test](../scripts/01-host.py) compiles the same Rust source function and test via `rustc +1.90.0 --edition 2021 --test` inside a temporary ticket subdirectory and checks the binding sites in the loader. One test [passed](../scripts/01-host.txt), covering all configured and active counts. The initial extraction included two unrelated constants which triggered unused-item warnings. Omitting them removed the warnings. `git diff --check` and rustfmt parsing passed.

## B03 · 18:14–18:16 UTC · Register a safe, matched GPU comparison

The [launcher](../scripts/02-batches.sh) runs the normal crate test before adding diagnostic code in `batch43`. A control build uses the original runner, recovered by `git show 8d3b984:crates/cuda/src/qwen4_runner.rs >ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/old.rs`. This generated copy is ignored. The rest of both trees uses the changed crates from `3a33c26` over `3b3fc97`. Stage the GB10-024 harness and GB10-022 inputs as in R03 of GB10-042. Queue in tmux as `gb43-batches`, then from the Spark experiment parent run `bash batch43/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/02-batches.sh batch43 >gb43-batches.log 2>&1`.

The [small probe](../scripts/00-probe.rs) begins each request with the same short input. For each configured size 2, 8 and 64, exercise one eight-row draft, one sixteen-row extension, and a final eight-row round consuming the previous state. At 64 configured slots also check active counts 5 and 9 (both first oversize cases), 16 and 32 (intermediate graph buckets). The [instrumentation](../scripts/02-instrument.py) substitutes a repeat of the valid initial block on the extension. It controls proposals only. The existing forward, verifier and device commit functions remain intact. Compare old and new with chunk 2,048 and only the fixed build at 64. The [memory observation](../scripts/02-measure.rs) sums logical Rust buffer lengths for the changed verification allocations. This excludes allocator rounding and device-wide occupancy. The smaller chunk can change trunk bytes separately.

Both injected runners and the CLI parsed with Rustfmt and the shell parser accepted the launcher. From the local scripts folder use `python3 03-compare.py 02-batches.txt >03-summary.txt`. The [probe](../scripts/03-probe.py) accepted six synthetic comparisons and rejected a changed output and an undersized trunk. [Host output](../scripts/03-probe.txt). The [comparison](../scripts/03-compare.py) requires every step, width, resulting position and token ID to agree.

## B04 · 22:33:24–22:35:46 UTC · Distinguish an allocation comparison from a chunk change

The [original run](../scripts/02-batches.txt) completed the Rust unit check and all nine processes on the GB10. The pre-registered [strict comparison](../scripts/03-compare.py) failed at two slots, chunk 64. Keep [the failure](../scripts/03-failure.txt) and its [partial stdout](../scripts/03-summary.txt). The first comparison (2,048 chunk before and after) passed. Do not combine different prefill chunks in a claim about the allocation change.

I extracted the parser as `read(path)` while preserving the exact assertion and ran `python3 03-probe.py` again. Six synthetic comparisons passed, both corrupt cases failed. Use `python3 04-chunks.py 02-batches.txt >04-initial.txt` for the [length and prefix audit](../scripts/04-initial.txt). At fixed chunk 2,048, every width, resulting position and complete return vector matches. The two columns on the right count only the same-chunk comparison once.

| Configured slots | Old verification bytes | New bytes | Saved | Verified rows | Returned IDs |
|---:|---:|---:|---:|---:|---:|
| 2 | 1,903,587,328 | 166,651,648 | 1,736,935,680 | 64 | 22 |
| 8 | 1,903,587,328 | 333,303,296 | 1,570,284,032 | 256 | 112 |
| 64 | 1,903,587,328 | 1,903,587,328 | 0 | 4,032 | 1,892 |

The 64-row prefill chunk on the fixed allocation changed the third round's acceptance length on all seven active batch sizes. Every output agrees until the shorter side ends. For example at two slots the two paths return 11 and 9 tokens, including the prefill anchor. Their three rounds have lengths 4/3/3 and 4/3/1. At eight slots the smaller chunk returns an extra token. The 46-token prompt fits both chunks. The HC down projection uses `m * 4 <= self.chunk` as a split-K dispatch condition for m > 16. This can change floating-point reduction order even when prompt boundaries and buffer contents are otherwise identical.

## B05 · 22:39–22:41 UTC · Register controls for the last step

[04-controls.sh](../scripts/04-controls.sh) repeats the matrix with `Q4_NO_HC_DOWN_SK=1` and the same two hashed binaries, then separately rebuilds the original pair with all seven proposals in round three replaced by the first seven continuations in the original 64-slot large-chunk record. The [second control](../scripts/04-force.py) asserts the previous anchor 550. It writes the same tokens for PLE host assembly and the GPU input. It retains the original verifier, comparisons, state commit and subsequent return values. Rustfmt parsed the old and fixed source copies, and `bash -n` accepted the control launcher. The interactive zsh probe initially expanded `$ref:c` as a modifier. Bracing the variable in `git show "${ref}:crates/cuda/src/qwen4_runner.rs"` selected the intended revisions.

From the Spark parent run `bash batch43/$D/scripts/04-controls.sh batch43 nosplit` followed by `bash batch43/$D/scripts/04-controls.sh batch43 forced`. These tmux windows are after the GB10-054 release build and before GB10-040 corpus. Run both `03-compare.py` and `04-chunks.py` on each resulting transcript. Test whether changing the projection reduction path removes the disparity and whether the verification results agree on the same candidate block.

## B06 · December 14 23:45:49–23:49:33 UTC · Hold proposal IDs and reduction policy constant separately

The [unsplit run](../scripts/04-nosplit.txt) ended at 23:47:45. The [fixed proposal run](../scripts/04-forced.txt) started then. Run these in the scripts directory. The second strict comparison intentionally exposes the original failure, so run the diagnostic command even if it fails.

```sh
python3 03-compare.py 04-nosplit.txt
python3 03-compare.py 04-forced.txt
python3 04-chunks.py 04-nosplit.txt 04-forced.txt >04-summary.txt
```

| Control | Old vs new at chunk 2,048 | New chunk 64 vs new chunk 2,048 | What it tests |
| --- | --- | --- | --- |
| Disable HC down splits | All seven batch sizes agree | All seven agree | Fix reduction policy, allow the drafter to choose proposals |
| Supply identical third-round proposals | All seven agree | Five agree, two differ | Fix candidates, preserve the normal reduction policy |

The [strict first comparison](../scripts/04-nosplit-check.txt) passed. The [second comparison](../scripts/04-forced-check.txt) failed at the assertion on steps and answers. [Per-batch table](../scripts/04-summary.txt) shows why. With 8 active out of 8 configured and 5 active out of 64 configured, the default and minimum chunk share 14 tokens including the anchor. At position 14 the default returns 18904. The smaller chunk accepts 14856 and appends 1120. The final blocks have lengths seven and eight. Both used the same candidates. This contrast does not rely on a change in drafter confidence.

The capacity patch satisfies the allocation comparison in all three protocols. In the original natural third round at the default chunk this covered 4,352 verifier rows and 2,026 returned IDs. Verified savings for two slots, eight slots and 64 slots are unchanged in B06. Keep `3a33c26`. [GB10-058](../../GB10-058--separate-qwen4-batched-verification-arithmetic-from-prefill-chunk-size/reference/02-experiment-log-and-numerical-results.md) records an independent correction for the pre-existing chunk-dependent reduction. Keeping a full 64-slot allocation would not remove that dispatch condition. Do not disable split-K throughout the runner on the basis of this control.
