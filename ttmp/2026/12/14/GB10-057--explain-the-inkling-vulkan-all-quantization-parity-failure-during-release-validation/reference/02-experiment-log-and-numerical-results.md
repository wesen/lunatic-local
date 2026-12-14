---
Title: Experiment log and numerical results
Ticket: GB10-057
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
LastUpdated: 2026-12-14T18:08:52.957480646-05:00
WhatFor: ""
WhenToUse: ""
---

## K01 · 2026-12-14 23:09:45 UTC · Check the original release

The [clean build](../../GB10-053--validate-the-integrated-dgx-spark-release-and-deliver-reviewable-benchmark-evidence/reference/02-experiment-log-and-numerical-results.md) found `inkling_all_23_quants_decode_batch_and_prefill_parity` failing alongside an unrelated Qwen4 test. From the repository root let `D` name the GB10-057 directory. Run `bash "$D/scripts/00-run.sh" upstream`. The [wrapper](../scripts/00-run.sh) delegates to the [common Cargo driver](../../GB10-053--validate-the-integrated-dgx-spark-release-and-deliver-reviewable-benchmark-evidence/scripts/04-model.sh). Rust 1.90.0, Intel Iris Xe TGL GT2, Vulkan 1.4.318, required subgroup 32. The [record](../scripts/00-upstream.txt) includes the byte match for 292 files of `9ce565ee`. The failure was already present in upstream. The integrated `f208b4c` and upstream returned cosine 0.5169749652058645 where the original assertion requires greater than 0.985. CPU, sequential GPU and prefill argmax were 38. Evaluation and the two-row path returned 99. Exit 101.

The fixture constructs one small deterministic model with mixed quantized tensors. It does not represent a benchmark of 23 production checkpoints. The tokens are `[3, 7, 11, 5, 19, 2]`, context 128, batch width two. The comparison uses the fixed history, independent of earlier predicted tokens.

## K02 · 23:11:09 UTC · Compare all five adjacent windows

Run `bash "$D/scripts/00-run.sh" trace` on the isolated `f208b4c` copy. [01-trace.py](../scripts/01-trace.py) computes each sequential output and the CPU reference. For each adjacent pair it clears state, replays the preceding positions and records two sets of logits with `read_softcapped_logits_slot`. Both the returned ID and the argmax of the readback agree in all ten cases. The [row trace](../scripts/01-trace.txt) records one match to the sequential GPU path in ten positions, minimum cosine 0.418731742 at the very first query, maximum 0.829250247. The final sequential cosine against CPU was 0.993465715, while the final paired cosine against sequential was 0.795295992. The original assertion still failed.

Two entries from the unused tail of the Vulkan heap array were removed from this log as in [the device diagnostics investigation](../../GB10-056--verify-the-qwen4-periodic-prefix-anchors-exposed-by-the-clean-workspace-build/reference/02-experiment-log-and-numerical-results.md). SHA-256 before removal was `dcaf06b8dc7c94b8712d5ac1f826dc8f82bd98382229b7f74fcd0b02e63f3e01`. The script now prints only the first three device identification lines.

## K03 · 23:17:10–23:19:10 UTC · Separate the first divergence from downstream changes

[02-stage.py](../scripts/02-stage.py) inserts marks into the existing schedule, with [02-stage.rs](../scripts/02-stage.rs) submitting groups of the original operations and reading only the initialized first causal row at each boundary. The diagnostic deliberately returns after comparison. A successful process here means the comparison completed.

1. `bash "$D/scripts/00-run.sh" coarse`. The [initial trace](../scripts/02-stage.txt) saw a difference in 256 of 512 packed Q8 attention words from index 256. Reconstructing this coarser trace using the retained `--coarse` option gave SHA-256 `5bcb25c7d344d68e7b8abf38a6eb4f1248d2f17204c369a5035bb6d841a70891` and `66ab9caa5e9123d002ca06b791eb7df0be70be130cc049a04d0540290df4afc6` for the two modified sources, exactly matching the original build.
2. `bash "$D/scripts/00-run.sh" stages`. The [expanded trace](../scripts/02-kv.txt) showed the first difference in gate element 1,024 of 2,048, values 5.1255283 and 1.6806087. The query and the 128 inspected key and value words each agreed. There were 129 unequal comparisons among 140.
3. `bash "$D/scripts/02-q8.sh"`. The [width control](../scripts/02-q8.txt) had zero unequal comparisons at `LUNATIC_Q8_TWO_ROWS=0` and the same 129 discrepancies at 1. In both cases the first causal row had the same predecessor state.

## K04 · 23:19:56–23:21:43 UTC · Reproduce missing coverage directly

In `crates/kernels/src/inkling.rs` the shader gets specialization pairs `[(0, M), (2, TWO_ROWS)]`. The shader leaves ID 1 at its default. The original shared pipeline builder packed two 32-bit values but mapped the second to byte 8. The [Vulkan specification](https://docs.vulkan.org/refpages/latest/refpages/source/VkSpecializationInfo.html) requires each byte offset to lie within the data, under VUID-VkSpecializationInfo-offset-00773. Here dataSize is 8. The [map entry definition](https://docs.vulkan.org/refpages/latest/refpages/source/VkSpecializationMapEntry.html) separates ID from byte offset. The observed execution covered half the expected rows. Other drivers may respond differently to the invalid map.

Run `bash "$D/scripts/03-kernel.sh"` with the extended kernel test and previous pipeline builder. A 17-row output is one row larger than the first two-row-per-subgroup workgroup can cover. Initialize every element to NaN so an unwritten value cannot pass an absolute error comparison. The [failed run](../scripts/03-red.txt) had `M=2 two_rows=true missing row at Some(16)` and code 101. I refined the assertion's diagnostic after capturing this result. Commit `ce1b6c391158bb3ff6869e4b23fefcdf42c1197d` calculates offsets from the enumerated position with `size_of::<u32>()`. Shader IDs, arithmetic, existing tolerance and launch size are unchanged.

`bash "$D/scripts/03-both.sh"` on the repaired source passed the [isolated regression and model target](../scripts/03-both.txt). The kernel test took 0.29 s. The four model tests passed in 78.15 s. The Inkling evaluation cosine measured 0.993466, and all five decisions were 38.

## K05 · 23:25:30–23:32:21 UTC · Replay the original diagnostics after the fix

The [single-file repair control](../scripts/03-fixed.txt), `bash "$D/scripts/00-run.sh" stagesfixed`, takes only the corrected `pipe.rs` into the earlier tree, then applies the expanded marks. All 140 first-row comparisons matched bitwise. The [repaired row test](../scripts/03-rows.txt), `bash "$D/scripts/00-run.sh" tracefixed`, used the entire `b940090` tree. Every one of the ten paired decisions agreed with the sequential GPU choice and each cosine printed 1.000000000. This printed value alone is not a bitwise test. The CPU and sequential GPU still disagreed at some earlier prompt positions. The final evaluation met the existing CPU quality requirement.

Run `python3 "$D/scripts/04-check.py"`. The [reducer](../scripts/04-check.py) verifies all pair positions, the equality of the sequential references, the sequence and widths of the marked buffers, the same set of failing gates in the unmodified and forced-wide cases, and the two normal test results. The [summary](../scripts/04-check.txt) includes input hashes and the resulting counts. No kernel timing claim follows from these checks. The diagnostic runs include readbacks and overlapped the host build. The clean default workspace separately passed 134 tests with zero failures.
