---
Title: Experiment log and numerical results
Ticket: GB10-056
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
LastUpdated: 2026-12-14T18:08:39.228309563-05:00
WhatFor: ""
WhenToUse: ""
---

## C01 · 2026-12-14 23:09:41 UTC · Reproduce the miss before attributing it to integration

The [release qualification](../../GB10-053--validate-the-integrated-dgx-spark-release-and-deliver-reviewable-benchmark-evidence/reference/02-experiment-log-and-numerical-results.md) reported a missed periodic prefix. Run `bash ttmp/2026/12/14/GB10-056--verify-the-qwen4-periodic-prefix-anchors-exposed-by-the-clean-workspace-build/scripts/00-run.sh upstream` from the research checkout. This [wrapper](../scripts/00-run.sh) calls [the shared test driver](../../GB10-053--validate-the-integrated-dgx-spark-release-and-deliver-reviewable-benchmark-evidence/scripts/04-model.sh) with `prefix`. The local Intel Iris Xe TGL GT2 device exposed Vulkan 1.4.318, a required subgroup of 32 and no cooperative matrix prefill. Rust 1.90.0, the lockfile and the isolated shader compiler from GB10-054 apply throughout. The [untouched release](../scripts/00-upstream.txt) passed a 292-file byte comparison with `9ce565ee775e8e487afc2bd94ff631d555b9a2e9` and failed at `crates/model/tests/qwen4_q4km.rs:568`. The integration build failed at line 570. Both returned zero for agent 1 after a common 75-token prefix. Both expected 64. Cargo exited 101.

## C02 · 23:10:44 UTC · Look for a save before blaming eviction

`bash "$D/scripts/00-run.sh" trace` applies [01-trace.py](../scripts/01-trace.py) to an isolated `f208b4c`. Here and below `D` is this ticket's directory. Capture the requested chunk limit and bulk prefill availability, the position and width of fallback prefill, and every stored checkpoint immediately before restore. On the [failing trace](../scripts/01-trace.txt) the engine received `Some(16)`. It had four attention banks and twelve recurrent checkpoints. The fallback width was eight. No periodic save executed. Immediately before the divergent request, the two recorded lengths were 140 and 147. Both exceeded the new prompt's 110 tokens. An earlier retry also showed length 145. The assertion failed after 3.95 s of test execution. No eviction policy could recover a checkpoint that had never been saved.

## C03 · 23:14–23:16 UTC · Restore the existing cadence at commit boundaries

In `6b04f7668ec8eda0c6ce6bbc8e7380a9f1f7a6c4` the engine owns the cap override even when `Qwen4Prefill` is absent. `PeriodicAnchors` reuses the original stride `clamp(4 × cap, 64, 8192)`. It starts relative to the restored position, checks the length after committed prompt rows only and leaves the end to the exact prompt checkpoint. Its only storage path is `save_periodic_prefill_anchor`. Existing bank binding and MTP key checks still apply. There is no additional forward pass. The [unmodified assertion](../scripts/02-fixed.txt) passed in 5.87 s. Added two cases that reset the engine, separately prefill using ordinary or sampled MTP generation, require a hit of 64, and compare eight greedy tokens against an independently reset single-slot oracle. The [expanded target](../scripts/02-extra.txt) passed in 7.33 s. Run `bash "$D/scripts/00-run.sh" fixed` on the repaired source.

The [complete target](../scripts/02-suite.txt) passed nine tests in 40.42 s with two opt-in hardware benchmarks ignored. Its diagnostic regression also passed in 0.03 s. Run `bash "$D/scripts/02-suite.sh"`. These are correctness test durations, with shader compilation and potential host contention. They establish no inference speedup.

## C04 · 23:16–23:29 UTC · Correct misleading Vulkan device information and trace the repaired lifetime

The trace exposed reports of heap entries 14 and 15 beyond the declared count. The two entries came from the unused tail of a fixed array. `195a95f0da5b0ff8ac9ef5efb60e7ab1c68bf00b` uses the Vulkan counts and tests that sentinel values in unused slots have no effect. Two invalid lines were removed from the archived C02 log. The original file SHA-256 was `23049b4070a78ba8e3f9e4efe76d9489860bee892e24ba62e39b8783c21530a9`. Diagnostic instrumentation now prints only device, API and subgroup lines. The old line describing 65,535 compute units was also misleading. The underlying field is [VkPhysicalDeviceLimits.maxComputeWorkGroupCount](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceLimits.html), an X/Y/Z dispatch bound. Print all three values under their correct name. No kernel uses this log output.

Run `bash "$D/scripts/00-run.sh" tracefixed`. On the [instrumented b940090 copy](../scripts/03-trace.txt) the engine saved positions 64 and 128 with MTP, then the exact prompt of 140 and the turn of 147. The divergent call started at 64, processing the last 46 of 110 tokens. Later starts of 147, 140 and 185 exercise distinct longer histories. The two reset cases saved positions 64 and 128 independently, first without MTP and then with it. All assertions passed in 14.74 s. The independent oracle used cap 2,048 and stride 8,192. No periodic checkpoint was due on its short prompts.

[03-checked.txt](../scripts/03-checked.txt) contains a failed orchestration run. I extended the shared wrapper while a shell was still consuming the older file. Both test commands passed, then Bash read a partial command (`.90.0: command not found`) and returned 127. The completed file passed `bash -n`. With the script held fixed, the [independent rerun](../scripts/03-repeat.txt) from 23:28:09 to 23:29:39 returned 0. The Vulkan diagnostic test passed in 0.20 s and all nine enabled Qwen4 tests passed in 88.80 s with two benchmarks ignored. Commit `1e3e1d2324fd776cf1ee3bcaed6217b2d20d53f8` covers only the diagnostic label and assertion. Test runs overlapped host validation, so wall times here are unsuitable for comparisons.
