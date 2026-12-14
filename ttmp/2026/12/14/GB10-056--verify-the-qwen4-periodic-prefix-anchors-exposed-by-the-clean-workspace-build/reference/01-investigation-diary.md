---
Title: Investigation diary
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
Summary: "Explain a missed periodic checkpoint on Vulkan during the v0.4.8 qualification."
LastUpdated: 2026-12-14T18:08:29.374980242-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Restore periodic prefix saves on the fallback path

The clean host build exposed a missing intermediate state on Intel Vulkan. A cold replay still generated valid text, so testing generation alone would have missed the lost reuse. The first decisive observation was an empty list of periodic saves.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results
>
> ok, what is needed before we call this done?

**Assistant interpretation** — Treat the release comparison as a requirement to explain each failing native test on its own backend.

**Inferred user intent** — Give a future maintainer a reproducible test for a change observed while integrating upstream, without attributing host results to CUDA.

### What I did

- Reproduced the same failed assertion using the archived v0.4.8 release.
- Recorded lengths before each lookup and after periodic writes in an instrumented disposable build.
- Implemented the shared cadence and broadened the test in `6b04f76`. Corrected two diagnostic problems in `195a95f` and `1e3e1d2`.
- Ran the full Qwen4 target, the sentinel test and a second trace on the repaired source.

### Why

The one branch expected to hit token 64 evaluated the implementation's storage policy. An output match or a hit at 140 for an identical retry does not establish reuse of a partial prompt.

### What worked

Both 64 and 128 were saved. The 110-token branch resumed at 64 and returned the oracle's eight tokens. The sampled and ordinary prefill exercises reached the same result after independent resets.

### What didn't work

Without the cooperative path a cap override disappeared and fallback loops never considered saving. I also changed a shared shell file under an active reader. Its final command failed with status 127. The complete unchanged rerun passed.

### What I learned

History tokens identify a candidate. A usable checkpoint must cover its recurrent state, attention history and any active prediction head.

### What was tricky to build

State must correspond to the last prompt row that actually committed. An exact prompt retry additionally requires its saved prediction. The two cases have different retention needs.

### What warrants a second pair of eyes

Review the MTP history checks, ring-tail copies, and the condition excluding the exact prompt endpoint. Check that an unavailable optional snapshot remains harmless for ordinary generation.

### What should be done in the future

Measure the cooperative path on a compatible device when available. A host fixture cannot time production CUDA inference.

### Code review instructions

Review `PeriodicAnchors::after_commit` and its four families of callers, then trace the test through `restore_prefix_or_reset`. Run the commands in C01–C04. The two invalid heap diagnostics were removed and documented.

### Technical details

Host Iris Xe TGL GT2, 32-lane subgroup, four attention banks, 12 checkpoints. Cap 16, stride 64, fallback width eight. All nine enabled Qwen4 tests and the Vulkan diagnostic test passed.
