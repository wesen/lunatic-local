---
Title: Experiment log and numerical results
Ticket: GB10-032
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
LastUpdated: 2026-12-14T10:59:30.502367336-05:00
WhatFor: ""
WhenToUse: ""
---

# Raw indexer key ownership on the native Qwen4 CUDA path

## I01 · 2026-12-14 15:59–16:00 UTC · Reproduce overlap at the old addresses

Source at `d57cf0b`. Run `python3 00-addresses.py` in the scripts directory. The [probe](../scripts/00-addresses.py) checks the versioned Rust allocator and CUDA launch order and computes the number of keys sharing a row in one append. [Result](../scripts/00-addresses.txt). The compression ratio is four. The established shape uses 128 components in each raw key, ten QSA layers and one FP32 element per component. The short two-slot input contains 46 rows, of which 42 reuse previously written addresses before the next kernel can consume them. At position 3 a four-row append can overwrite all three older members of an incomplete group even without two new rows colliding. At position 4,095 a 4,096-row chunk needs 4,099 distinct addresses. A capacity of 4,098 aliases absolute keys 4,092 and 8,190. The old four-row capacity conflates the length of a compressed group with the number of live raw keys.

Let the chunk capacity be C and pool width be K. The latest incomplete group contributes at most K−1 live positions. The current append adds at most C, since the maximum verification width of 16 is below the minimum chunk length of 64. A consecutive interval of C+K−1 integer positions maps injectively modulo C+K−1. The host probe exercises the old and new mappings at three actual chunk sizes, including wrap, partial groups and all normal verify widths. It found zero collisions with the new bound across 288 cases. A fresh request and any later rejected predictions must still be checked on the GPU.

| Slots | Chunk | Old raw keys MiB total | New MiB total | Difference MiB |
|---:|---:|---:|---:|---:|
| 1 | 4096 | 40.000 | 20.015 | −19.985 |
| 2 | 4096 | 0.039 | 40.029 | +39.990 |
| 16 | 4096 | 0.313 | 320.234 | +319.922 |
| 17 | 2048 | 0.332 | 170.249 | +169.917 |
| 64 | 2048 | 1.250 | 640.938 | +639.688 |

These are allocation sizes, excluding allocator rounding. At over sixteen slots the existing chunk clamp decreases the per-slot requirement. The new fixed slot estimate uses this same allocation when calculating the admitted context.

## I02 · 16:01–16:03 UTC · Isolate the pool output and change its layout

Test `a8f2e73` adds `qwen4_indexer_pools_survive_prefill_and_overlapping_verification` to `crates/cuda/tests/qwen4_kernels.rs`. It leaves all unrelated head counts at zero to isolate the CTA that writes raw indexer keys. Each input activates one coordinate beyond the 64 rotary components. Compare 24 serial appends with three partial rows followed by a speculative width of 16 where only six rows survive and the next 15 overwrite the rejected choices. The six completed groups must have the same active coordinates, compressed values and scales. The test assigns 64 pool scale locations, distinct from a 19-row raw ring. Purely serial and pointer-table calls are both exercised.

`4c71f2f` uses the actual raw buffer byte length and row size to set `Q4QsaPrepArgs.tail_cap`. All rows use the same modulo, including when the physical buffer comes from `slot_kv_base`. The scale offset in the compact array comes from the byte distance between `idx_k_pscale` and `idx_k_pool`, two pointers into the same allocation at the dispatch site. Each slot has the identical internal layout. No change to the 184-byte kernel argument record or additional allocation type was required.

Use GB10-002's clean-tree script to prepare `qsa32` at the old code plus test and `pool32` at the revised version. Use [01-test.sh](../scripts/01-test.sh) with `qsa32 before` and `pool32 after`. The control must fail at the specific byte comparison. A compiler failure does not count. The revised test runs the full Qwen4 suite followed by memory, race and synchronization checks. Both jobs are ordered after GB10-031 and the 75-request service trial. Syntax probes with `bash -n` and `rustfmt +1.90.0 --edition 2021 --emit stdout` succeeded. Runtime results will be recorded separately.

## I03 · 16:03 UTC · Prepare a checkpoint test with restored physical slots

Run [02-run.sh](../scripts/02-run.sh) with `qsa32 pre` and `pool32 post`. Each tree also needs the GB10-024 harness generator and the GB10-022 input bundle at their pinned paths. The temporary [reader](../scripts/02-read.rs) captures the bytes for all completed pools in all ten layers. Each layer contributes N×128 FP8 code bytes followed by N×2 scale bytes for N complete groups. [The test](../scripts/00-probe.rs) runs one and two physical slots with recurrent precision held equal using `Q4_SSM_BF16=1`. One short prompt and two deterministic synthetic token prefixes of lengths 2,051 and 4,099 cross the model index budget and chunk boundary with three residual positions. Duplicate prompts should copy a consistent checkpoint. Advancing only the last slot for 16 steps must leave the first unchanged. Capture the original and final compressed pools, hashes and output IDs. Use [02-compare.py](../scripts/02-compare.py) after saving both transcripts and the compressed observations. Require both new topologies to match the original single-slot pools exactly.
