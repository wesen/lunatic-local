---
Title: Investigation diary
Ticket: GB10-011
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compare actual CUDA model paths on the same Spark and prepare a portable evidence record for future work."
LastUpdated: 2026-12-13T21:44:38.769730089-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Define the coverage matrix and repair incomplete architecture checks

I started the broader model study by enumerating the representations the implementation actually supports. The first issue appeared before loading another model. Separate CUDA tests still required two desktop modules in an ARM64 build.

### Prompt Context

**User prompts (verbatim)**

> how does this compare to internet benchmarks ?
>
> do you think we can beat them?
>
> how does that compare to lunaroute's advantage on other hardwares? are we making the project proud?
>
> (yet)?
>
> ok, thn go for it.
>
> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> how far are we currently? big picture
>
> what do you think makes the difference? is it just the test dataset?
>
> you can also just clone the repos in ~/code/others/llms
>
> how are things going?
>
> big picture, where are we?
>
> before we can do a PR, what would you do? other models? what's next?
>
> what about other models, if we do want to do broad feature coverage? do you think we're at diminishing returns for Inkling rn?
>
> ok, continue keeping regular vault reports, and make sure we document our work so that we can benefit from the knowledge gained down the road for more models (and potentially coming back to inkling as we work on other models and find some promising avenues). ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Establish reusable evidence for the shared runtime and test representative model paths before recommending a PR.

**Inferred user intent** — Keep the work useful across architectures, including failed experiments and conditions for returning to Inkling.

### What I did

I reviewed the shipped recipes and benchmark tools, selected the native Qwen4 pair and representative dense, MoE and Flint GGUF formats. I retained the upstream manifests, wrote a data-only download script, probed the GGUF header and queued transfers outside the timed run. I reproduced all six architecture failures and changed the affected tests to iterate the actual module tables.

### Why

The first shared DFlash2 integration changes a code path that already has an existing user. A real Qwen4 run and the full kernel suite are higher-value next checks than another isolated Inkling percentage.

### What worked

All six targets that previously failed because of a missing desktop cubin passed with the standalone GB10 module. Each symbol list is still checked. The separate smoke test guards expected build targets.

### What didn't work

Offline x86 Cargo resolution initially lacked cudarc. I reran with the lockfile and normal dependency retrieval. The first range header probe imposed a limit on redirects as well as the file.

### What I learned

An architecture port needs to check every consumer of the module list, including tests that never create a GPU context. The stored metadata also showed why native Qwen4 is much larger on disk than the display name alone suggests.

### What was tricky to build

Separate synthetic kernel tests, real checkpoint behavior, zero-temperature agreement and multi-device execution. A passed build or an early return on one GPU cannot establish TP=2 behavior.

### What warrants a second pair of eyes

Verify coverage for each actual cubin table and that the expected-list assertion in kernels_smoke remains active. Inspect the exact allowed data filenames in the downloader.

### What should be done in the future

Finish the single-GPU matrix, compile the desktop modules, and compare the observed behavior of each checkpoint with the stated user-visible interfaces.

### Code review instructions

Check `crates/cuda/tests/{flint_kernels,qsc_parity,tp_comm}.rs` against `04-pre.txt` and `04-post.txt`. The second run filters on embedded symbols only.

### Technical details

Rust development mode used optimization level one and no debug info. Existing CUDA device compiler flags are unchanged. The next checks run with no filter and with the original desktop targets.
