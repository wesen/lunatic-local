---
Title: Investigation diary
Ticket: GB10-053
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Qualify a single named build after integration and identify what the measurements establish for one DGX Spark."
LastUpdated: 2026-12-14T16:52:14.964533159-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Define the acceptance and reproduction checks before the final measurements

I separated the criteria for a completed port from the throughput target. A fair local deficit is a result to publish. An unresolved repeatability regression is a defect to investigate.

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

**Assistant interpretation** — Record what is left to accept or reject each change and to finish the research record.

**Inferred user intent** — Give the user a short list of verifiable conditions that prevent open-ended tuning or a premature PR.

### What I did

Created GB10-053, wrote the V01 matrix and checked the fork receipts. Added B09 and B10 to the parent ledger and reran its relative-link checker. Verified the previous corpus driver and its pinned input generator.

### Why

Most earlier tests used isolated copies. A clean build from a commit is needed to establish that the measured kernels and serving fixes coexist.

### What worked

The code projection and research history both have remote verification receipts. All 37 parent ledger links resolved. The base benchmark can be reconstructed from the pinned NInfer revision using GB10-022.

### What didn't work

The independent NInfer server and the final revision have no paired full-corpus result yet. Current results combine different checkpoints, different serving protocols and different levels of optimization. They cannot support a global ranking.

### What I learned

GB10-022 deliberately regenerates the ignored `inputs.json` from Git objects at `c64a4600f9603ab41c2455845907d754b33c495b`. The portable test has to recreate that file before importing the reducer.

### What was tricky to build

Two logical ranks on one GPU validate some index arithmetic and cannot establish transfer performance across cards. Keep the release claims limited to the tested devices.

### What warrants a second pair of eyes

Check the server arguments, sampling options, number of output transitions and the final commit behind each measurement. Read the initial benchmark's warmup and timer definitions.

### What should be done in the future

Finish the open correctness and candidate tests, then freeze one candidate for the release matrix and public workload. Update the branch receipts after the last report.

### Code review instructions

Read V01, the GB10-022 input and reduction scripts and the GB10-050 build scripts. Verify that `ttmp` is present only on the public research branch among the new local commits.

### Technical details

The first code checkpoint is `119906e`, and the paired research checkpoint is `59583e5`. The reviewed input SHA-256 is `394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51`.
