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

## Step 2: Run the complete host suite from two code-only commits

The first release clone passed the portable tests and the focused server suite. Two default-backend integration tests failed, so I isolated each in its own ticket before repeating the same clean build.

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

**Assistant interpretation** — Require a release built from published code to pass the complete applicable host tests before accepting the performance comparisons.

**Inferred user intent** — Keep the large record of experiments independent of the source a reviewer will actually build.

### What I did

- Staged a single-branch clone with no ticket directory, pinned the exact source archive and ran the Rust 1.90.0 phases.
- Traced the Qwen4 partial-prompt miss in GB10-056 and the Inkling Q8 batch discrepancy in GB10-057 back to the upstream release.
- Pushed the repaired code and qualified a new clone. Added `05-host.py` to compute per-phase results.
- Excluded generated, untracked dependency trees from the document index after the workspace matcher probe.

### Why

An API-only check would have missed both problems. A source-only clone also verifies that untracked experiments are unnecessary to compile and run the project.

### What worked

Portable 105/105 enabled, server 22/22, full default workspace 134/134. Exit 0 on `b940090`. The ignored counts were unchanged.

### What didn't work

On `f208b4c` the default workspace failed two out of 133 executed tests. A standalone ignore flag did not keep the upstream README out of the index. The workspace rule did.

### What I learned

The server can start correctly even if an infrequently selected inference path computes a different result. Test all supported entry points that are already exercised in the workspace.

### What was tricky to build

Comparing two source archives while retaining warm Cargo outputs required checking each archived file's bytes independently. Tar ownership was unrelated to source identity.

### What warrants a second pair of eyes

Check the `git diff` exclusion for `ttmp`, the list of staged source paths, and the separate result groups. These suites overlap.

### What should be done in the future

Repeat the exact-revision check after the final CUDA decision. Obtain hardware results on the Spark before closing this ticket.

### Code review instructions

Read V03–V05. Reproduce `05-host.txt` and inspect either failed target by searching the first compressed run for `test result: FAILED`.

### Technical details

Tested `f208b4c7c213278c2b93d44ab7a14eed83ced3b0` and `b9400908278560c352a0470f38b26450b6fc4c0e`. Both derive from the pinned v0.4.8 base. The subsequent display-label correction passed the targeted suite separately.

## Step 3: Hand the Spark to the chat UI and Pi

The user ended the benchmark phase and requested a usable LAN service. Qwen4 is running in tmux on bling.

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
>
> what's cuda graphs?
>
> is this about quality of the resullts? what are we iterating on for so long?
>
> those are upstream bugs?
>
> ok, so are we good now?
>
> what's the latest benchmark numbers yuo have
>
> what abut SOTA
>
> what about comparablle setups / baseline?
>
> ok let's wrap it up. How can I run this as a server I can run my chat UI against ?
>
> you can expose it to the LAN, it's fine, it's behind a  firewall
>
> can you add settings to my pi coding agent? for the different models too, even if only one is loaded

**Assistant interpretation** — Stop the competing benchmark queue and verify an OpenAI-compatible client.

**Inferred user intent** — Use the Spark interactively with a choice of five model profiles.

### What I did

I saved the interrupted measurements, built the code-only tip, staged the checkpoints outside temporary storage and connected Pi over the LAN.

### Why

The existing server loads one target. A separate port per Pi entry prevents a request intended for a different model from silently reaching the active backend.

### What worked

The source manifest checked, the host tests passed and Pi returned 408. The workstation tunnel also returned the q4 listing.

### What didn't work

Port 8080 was occupied. Browser preflight returned 404. The info command did not accept the native directory. The simulated PP test remains open.

### What I learned

Pi supports model-specific endpoints. Its profile list is independent of the model actually resident on the Spark.

### What was tricky to build

The service needed a new LAN binding and a revised SSH destination. Waiting for the models endpoint avoids timing a partially loaded server.

### What warrants a second pair of eyes

The LAN endpoint is unauthenticated. Keep exposure restricted. Review any changes to the LAN IP in both scripts.

### What should be done in the future

Use switch.sh to change models. Resume the remaining experiments only if requested.

### Code review instructions

Review scripts/07-switch.sh and scripts/08-pi.py, then follow V07. Preserve settings.json and do not commit any user configuration.

### Technical details

Installed version 0.4.8 at c7f0b78. One slot, 32,768 context, DFlash enabled on q4. Pi sets an 8,192 output budget to leave room for conversation and tool context.

## Step 4: Check thinking controls and distinguish request-local KV use from prompt reuse

The user noticed the missing reasoning levels and latency on long turns.

### Prompt Context

**User prompts (verbatim)**

> what about th ereasoning levels though? is q4 not reasoning?
>
> do we do KV cache? the prefll seems kind of long / time to first token? not sure
>
> so why d we not have KV cache? doesn't lunaroute make it work out of the box?

**Assistant interpretation** — Check the actual server, template selection and client configuration.

**Inferred user intent** — Establish which costs recur during coding conversations.

### What I did

I checked the installed Pi schema, applied the missing effort settings, tested the off and high requests and replayed a long synthetic history over LAN.

### Why

The UI flags, time spent thinking and prompt processing are independent.

### What worked

The config update passed twice on an isolated fixture. Pi returned the correct answer in both modes and emitted thinking only at high.

### What didn't work

Native Qwen4 returned no cached prompt tokens on repeat or append. I had overlooked this difference between loaders.

### What I learned

The original upstream implementation resets native Qwen4 on each request.

### What was tricky to build

A streamed role announcement can precede real content. The client ignores empty updates.

### What warrants a second pair of eyes

Verify model format when interpreting generic cache claims.

### What should be done in the future

If requested, address the complete native prefix state separately. Leave the live service running.

### Code review instructions

Compare upstream 9ce565e and c7f0b78 as described in V08. Rerun 10-first.py and 11-pi-check.py.

### Technical details

The 9,534-token repeat took 2.797 s. The appended turn took 2.817 s.
