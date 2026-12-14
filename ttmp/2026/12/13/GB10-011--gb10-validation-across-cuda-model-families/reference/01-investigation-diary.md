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

## Step 2: Retain endpoint timing, input identity and desktop build evidence

The four additional model configurations now have pinned local inputs, and every server can be exercised by the same small client. The first HTTP control already exposed a meaningful follow-up latency difference that the direct throughput figure cannot describe.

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

**Assistant interpretation** — Keep the model-independent checks reusable while testing each CUDA family on real inputs.

**Inferred user intent** — Preserve the evidence needed to distinguish a genuine optimization from a changed workload or a different cache hit.

### What I did

I repeated the CUDA package tests, cross-compiled the two desktop tables and ran the no-device packages locally. I kept the official file manifests and checked the completed downloads. I built a loopback replay client and a separate log reducer using the same requests across engines.

### Why

A model-specific decoder test covers only part of server behavior. Repeatable controls must include arithmetic, stop conditions, multiple turns, real messages and timing at the client.

### What worked

The host test recorded 18 passed and two ignored. The native test suite reported 79 passed. The additional symbol tests reported nine passed. Six first HTTP records were readable and the two responses to each history matched.

### What didn't work

The offline host build did not have cudarc in the local registry. The locked online run succeeded. The native HF directories are incompatible with the GGUF-only memory estimator.

### What I learned

A successful multi-turn response can still recompute a prompt. The cached-token fields require a backend check before using them to explain timing.

### What was tricky to build

The stream may divide tokens into arbitrary numbers of events. I kept the ordered event timestamps and response metadata together and measured complete wall time independently.

### What warrants a second pair of eyes

Review `08-serve.sh` for backend and slot selection. Check the actual model tag in each run. Inspect the raw sampled replies before inferring sampler support.

### What should be done in the future

Repeat native tests with device requirements enabled after the model changes. Report per-family coverage and share the method with new investigations.

### Code review instructions

Start at M03–M05 in the experiment log. Run the reduction on GB10-012 `05-plain.txt` and `05-df2.txt`. Inspect the per-answer first-event and whole-response clocks.

### Technical details

CLI warmups and JSON, seeded sampling and stop probes are excluded from pooled rates. Public input revision pins and SHA-256 values are under `scripts/sources` and `02-fetch.txt`.

## Step 3: Make feature checks sensitive to partial answers

Two new workloads exposed gaps in the existing client. Flint can quote the required digits within a reasoning block and the long public schedule needs different completion caps and timeouts.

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
>
> what's the bench  / specs
>
> compared to OSTA
>
> what about the other models?
>
> why is cuda loader blocked?
>
> so it's actually just supporting qwen35?
>
> how much is ahead of us?
>
> what are current benchmarks against SOTA, and what's ahead of us?

**Assistant interpretation** — Carry benchmark controls across new model families.

**Inferred user intent** — Avoid overstating success when a model quotes a value during reasoning.

### What I did

I changed retrieval scoring and allowed the wrapper to launch a ticket-specific Python client while preserving the server lifecycle.

### Why

The lifecycle already contains model inspection, loopback binding, readiness and child cleanup. I reused it for both the public corpus and a higher-budget Flint test.

### What worked

The shell parser and live GB10-022 smoke test succeeded.

### What didn't work

The earlier substring check admitted a partial response. It remains visible as a historical artifact.

### What I learned

The answer contract includes both the final string and the finish reason.

### What was tricky to build

I kept the request timeout as a transport argument so it never becomes an unsupported model setting.

### What warrants a second pair of eyes

Verify the raw first and second responses when comparing older and current versions.

### What should be done in the future

Consolidate the corrected results into the coverage table after the family studies.

### Code review instructions

Inspect the diff to 530b6ee in 07-stream.py and 08-serve.sh. Read M07 and GB10-022 N02.

### Technical details

Both old and new runs retain exact input and response hashes. The public workload uses its own separate reducer.
