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
