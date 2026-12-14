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

## I04 · 17:55:30–17:56:17 UTC · Validate the isolated test on GB10

The [old kernel](../scripts/01-before.txt.gz) failed the pointer-table comparison at offset 64 of the serialized pool. The outer script returns 0 only for the intended failure. The [changed code](../scripts/01-after.txt) passed 14/14 Qwen4 tests in 2.98 s. The focused case also passed memcheck in 0.80 s, racecheck in 1.22 s and synccheck in 0.72 s, with zero reported errors, hazards or warnings. Both logs include test binary or input digests. The control log uses gzip without timestamps to preserve the Rust failure's trailing space. The uncompressed SHA-256 hashes are `ba809e91069d2ad960153e5ca76bab59d08016d1e3ec7547cfe7d99d0d8251d8` and `32f62026e55646e6c6884db47ea084bd14e5ca285c9d9947e229ce88761de53b`.

## I05 · 17:56:18–17:59:36 UTC · Detect a second defect in the original comparison path

Both [control](../scripts/02-pre.txt) and [repaired](../scripts/02-post.txt) checkpoint runs exited with 0. Preserve the 24 compressed snapshots in `scripts/observed`. The first [comparison](../scripts/02-compare.py) stopped on a bad assumption. It expected the old one-slot path to be a reliable source of reference bytes even after calling `step_batched_slots`. The [partial result](../scripts/02-early-stop.txt) reports 120 differing bytes in the first layer of the short prompt and the [assertion](../scripts/02-assert.txt) failed. The original check is still runnable. Its main loop now runs only on direct invocation, so subsequent reducers can reuse the same digest and extraction logic.

Run `python3 03-localize.py >03-localize.txt` from `scripts`. The [localization](../scripts/03-localize.txt) compares the same prompt, 17 total greedy IDs and per-layer slices of 128 FP8 bytes plus two scale bytes per complete group. The first ID follows prefill. The other 16 come from individual calls to the batch API, even when only one slot is configured. In two-slot runs the other clone remains untouched. All raw digests matched. The unequal byte counts below use the repaired one-slot run as an internal point of comparison.

| Prompt | Pool bytes at prefill | Original two-slot unequal | Original one-slot unequal after steps | Original two-slot unequal after steps | Repaired two-slot unequal either time |
|---:|---:|---:|---:|---:|---:|
| 46 | 14,300 | 13,766 | 1,250 | 13,766 | 0 |
| 2,051 | 665,600 | 634,902 | 1,270 | 637,807 | 0 |
| 4,099 | 1,331,200 | 1,268,276 | 1,273 | 1,272,502 | 0 |

Every recovered ID agreed even with the old implementation. The original one-slot prefill alone matched all the new bytes. All mismatches after stepping that original slot occurred in exactly one group per layer, at group numbers 11, 512 and 1,024 respectively. These are the groups interrupted at the end of each prompt. The old one-slot prefill wrote positions 44 and 45 at indices 44 and 45 modulo 8192 in the short case. The subsequent calls used the batched kernel which looked up those two positions at indices 0 and 1 modulo four. The failure is reproducible even though the test never reassigns a physical slot.

## I06 · 17:59:36 UTC · Establish a separate original serial reference

Keep the original arithmetic and model path intact. The additional `serial` mode in [02-run.sh](../scripts/02-run.sh) on `qsa32` calls `generate_stream` with an always-true sink and 17 requested tokens, one slot, BF16 state, ordinary greedy selection and no drafter. It never switches the indexer to pointer-table mode. Its 16 forward steps should agree with both patched layouts. For the copy prior to adding this option, the original probe hash starts `7c1aaf13`. The comparison [04-verify.py](../scripts/04-verify.py) checks exact inputs, sizes, digests, IDs and all bytes for each of the three prompt lengths. Run it from this ticket's scripts directory after retrieving `02-serial.txt` and `observed/serial-1-*-post.bin.gz`.

## I07 · 22:05:51–22:06:04 UTC · Compare the original serial API directly

Run `bash qsa32/$D/scripts/02-run.sh qsa32 serial` in the parent of the Spark checkouts. The [serial capture](../scripts/02-serial.txt) includes all input IDs, 17 generated IDs per prompt, and SHA-256 for all three uncompressed dumps. Preserve the outputs as [46](../scripts/observed/serial-1-46-post.bin.gz), [2,051](../scripts/observed/serial-1-2051-post.bin.gz) and [4,099](../scripts/observed/serial-1-4099-post.bin.gz) in the same `observed` directory as the prior captures. Locally in the ticket scripts directory run `python3 04-verify.py >04-serial-check.txt`. The [result](../scripts/04-serial-check.txt) checks the exact source hashes, sizes and previous inputs before comparing the bytes. At this point we have 27 stored snapshots.

| Prompt IDs | Committed groups per layer | Serial bytes | Original one-slot batch differences | Original two-slot differences | Repaired one / two |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 46 | 15 | 19,500 | 1,250 | 13,766 | 0 / 0 |
| 2,051 | 516 | 670,800 | 1,270 | 637,807 | 0 / 0 |
| 4,099 | 1,028 | 1,336,400 | 1,273 | 1,272,502 | 0 / 0 |

Each size is `floor((prompt + 16)/4) × (128 + 2) × 10`. The 17th generated token is the prediction from the last step. It has not itself been consumed. Both repaired paths reproduced all 2,026,700 bytes and 51 output IDs for this panel. Prior to repair the original single-slot path that switched to a batched step was also a bad reference. Its token IDs agreed in spite of the corrupted bytes. This check concerns the pooled keys in ten layers. It does not establish identical arithmetic in other batched computations. See [the slot isolation experiment](../../GB10-031--reconcile-native-qwen4-cuda-decoding-across-request-slots/reference/02-experiment-log-and-numerical-results.md).
