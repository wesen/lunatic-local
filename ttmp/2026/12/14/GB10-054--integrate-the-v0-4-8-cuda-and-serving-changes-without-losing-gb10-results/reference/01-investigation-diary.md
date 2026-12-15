---
Title: Investigation diary
Ticket: GB10-054
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Review v0.4.8 CUDA and server changes against the measured Spark kernels and keep both pre-integration baselines addressable."
LastUpdated: 2026-12-14T17:27:27.065988849-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Preserve the published v0.4.7 baselines while inspecting v0.4.8

Upstream moved by another eight commits during the measurement campaign. I checked both histories and saved the current branch heads under two additional v0.4.7 names before any integration.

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

**Assistant interpretation** — Review the new upstream release before shipping a result measured against an earlier base.

**Inferred user intent** — Keep the public branch recoverable while learning from each upstream change that affects Spark.

### What I did

Fetched only the public upstream main reference, reviewed the diff, simulated the merge in the object store, verified the historical scan and pushed both snapshots.

### Why

The CUDA code and API handlers changed in the new release. Keeping old experiments pinned makes them interpretable. A new integrated build needs a measured baseline of its own.

### What worked

The tree comparison outside ttmp was empty. The archives returned exactly the original object IDs. No upstream edit changes the native single-slot Qwen4 projection or selection source files.

### What didn't work

A clean textual merge is impossible in four files. Upstream extended the stream driver while the Spark work expanded reasoning parsing. An unchanged signature on one side alone would hide a regression.

### What I learned

The most visible conflicts lie in HTTP and tests. The large CUDA additions concentrate on a different model packaging and parallel configuration.

### What was tricky to build

Preserving both public heads while keeping ticket history out of the code branch requires checking the filtered commit graph as well as the tree.

### What warrants a second pair of eyes

Review the two hashes in [00-freeze.txt](../scripts/00-freeze.txt) and the overlap list in [00-review.txt](../scripts/00-review.txt). Pay particular attention to guard lifetime and delimiters.

### What should be done in the future

Combine cancellation and reasoning, then run the host tests, real device tests and the paired request probes. Keep the main corpus pinned to a named release.

### Code review instructions

Run [00-review.sh](../scripts/00-review.sh) from the project root. Inspect the exact base in A01. Read each conflict before accepting a side.

### Technical details

Public 0.4.7 snapshot branches gb10-spark-v047 and gb10-research-v047. New target 9ce565ee775e8e487afc2bd94ff631d555b9a2e9. Thirteen shared files, four conflicted files, eight conflict regions.

## Step 2: Preserve cancellation and reasoning, then qualify default features

Integrated v0.4.8 in be2a8b830ce60da836114e18a72013eda0c19434. Retained a reproducible resolver, a dry run of the code-only history and both failing host tests. The new server test exposed a real Vulkan lifetime issue after a valid response.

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

**Assistant interpretation** — Investigate the changes that intersect with our Spark work and isolate any newly visible faults.

**Inferred user intent** — Keep a usable, reproducible implementation and the original measurements while following upstream.

### What I did

I reviewed eight conflicts, saved all four output digests, ran the host suite and tested the default feature set with the exact shader compiler used in CI. I added native request and build regressions on isolated trees.

### Why

The new release edits cancellation, conversation preparation and arithmetic tests. Blindly choosing either side would lose behavior. A CPU-only test build misses both stale GPU test literals.

### What worked

The two heads share a forward path. The host-only suite passed 105 tests and the repaired Vulkan server passed all 22. GB10-055 proves the teardown defect independently.

### What didn't work

Ubuntu glslc compiled the basic probe but failed the project shader. A missing sampling field then stopped a Vulkan test build. The first integrated default-feature service run segfaulted after returning HTTP success.

### What I learned

The client response is an incomplete test of server lifecycle. The upstream issue 27 fixture also exercises dependent resources as the worker exits.

### What was tricky to build

Qwen4 tool formatting and Qwen3 reasoning share some parsing code. I kept independent conditions for the two decisions and carried the disconnect handle through the shared paths.

### What warrants a second pair of eyes

Inspect guard disarming in buffered Responses and Chat Completions and the Qwen4 Anthropic stream. The preserved merged release precedes the host-only lifetime repair and test-only edits.

### What should be done in the future

Compare the CUDA smoke suite and exact endpoint results with the two previous frozen heads, and use the final source for release qualification.

### Code review instructions

Diff the merge against both parents. Read 01-resolve.py alongside crates/serve/src/http.rs. Verify hashes and replay 02-stack.sh before inspecting the device logs.

### Technical details

Rust 1.90.0 on x86-64 Linux. See A03–A05 for the exact staged tree, toolchain probes and each raw log. The first build and tests are separate from the alternate-architecture CUDA checks.

## Step 3: Run both API revisions and isolate the new device test stall

The first merge built the server on GB10 but failed to compile the pipeline test. After correcting the initializer the test ran and stalled in its four-stage simulation. I kept both failures separate from the endpoint results.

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
>
> how much until we're good enough?

**Assistant interpretation** — Check the first merged executable against the pinned v0.4.7 Spark build and follow up every mismatch.

**Inferred user intent** — Identify meaningful upstream behavior changes before accepting a benchmark.

### What I did

I compiled both releases, reran the repaired native suite, captured worker state and ran the five configurations in A08 with the same request hashes. I checked the differences against `3b91532`.

### Why

The template selects the tokens served to the model. A code change there can change a test without changing CUDA arithmetic.

### What worked

All 60 Chat and Responses requests on the merged binary agreed with their earlier counterparts. The four enabled Messages cases exposed the newly requested channel, with the same final answer. Each interrupted stream admitted the next request.

### What didn't work

One simulation stalled. I stopped only that test after checking identity and progress. The retest exited 101, with 141 passes outside it. GB10-059 contains the follow-up.

### What I learned

Passing the first logit comparison proves only initial prompt agreement. Persistent stage state and communication still need a generation check.

### What was tricky to build

The Messages fixture includes two widths, two output modes and an explicit thinking budget. Counting raw JSON equality alone would hide the reason for the four mismatches.

### What warrants a second pair of eyes

Check that enabled thinking selects the intended Qwen4 prompt when a client supplies both an explicit effort and a budget. This particular fixture tests the budget alone.

### What should be done in the future

Repeat the repaired entire target in GB10-059 and the full native suite on the final clean code branch in GB10-053.

### Code review instructions

Start with `04-summary.txt`, then read the Messages entries in `04-http.txt.gz` alongside `crates/serve/src/http.rs`. Check the last logit comparison in `03-stall.txt` separately.

### Technical details

Release controls use different archives from the test retest. The endpoint comparison predates the final arithmetic and scratch patches. A07 and A08 retain the exact commands, digests and endpoints.
