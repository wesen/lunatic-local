---
Title: Investigation diary
Ticket: GB10-014
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Fix the missing output tensor on dense Qwen checkpoints whose vocabulary projection uses the input table."
LastUpdated: 2026-12-13T22:02:36.625800917-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Reproduce an omitted head and use the original quantized embedding rows

A 4B GGUF immediately failed even though the 27B-oriented CUDA test passed. The CPU implementation and metadata for the real file confirmed tied embeddings. The failing check now covers this valid layout and both CUDA vocabulary partition paths.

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

**Assistant interpretation** — Extend practical coverage beyond the initial model while keeping a repeatable record of loader assumptions.

**Inferred user intent** — Make each discovered problem a regression fixture. Keep the GPU path simple enough for review.

### What I did

- Inspected the same file with the repository's GGUF, sidecar and CPU model APIs.
- Parameterized the existing Qwen TP test and gave the CPU calculation its model-owned tensor name. Ran it before changing production code.
- Selected the source tensor once, then reused the full and sharded QSC upload functions. Retested the pinned GGUF without deleting the sidecar.

### Why

The input embedding lookup uses a BF16 device or host-mapped representation. The output matvec needs packed quantized rows. Sharing the logical matrix still requires the correct representation at each operation.

### What worked

Both toy layouts and the real 4B model passed. The prefix comparison matched all 16 tokens, and the retrieval query returned the exact passphrase.

### What didn't work

Before the fix the tied case failed with `missing .qsc tensor output.weight`. For a valid sidecar this failure cannot be resolved by repeating the build. The separate-head case already passed.

### What I learned

Use the source tensor directory to infer tying. Falling back on a failed cache lookup could conceal a missing entry for a genuine separate head.

### What was tricky to build

The generic CPU Qwen35Config already chooses the output name. The CUDA crate has a separate sharded config and depends on model only for tests. H02 repeats this one tensor-presence decision locally to avoid pulling another full metadata parser into the production CUDA dependency graph. Reassess the boundary for a routed-expert implementation.

### What warrants a second pair of eyes

Review the branch before both upload calls. The simulated two-rank test runs both range calculations but cannot reveal a peer-link problem.

### What should be done in the future

Carry the same model into the release HTTP and throughput matrix. Check that its output projection uses the intended Q6_K path.

### Code review instructions

Read H01 and H02, compare the source digests, then review `Qwen35Weights::load` and `check_qwen35`. Run the test with `LUNATIC_REQUIRE_GPU=1` to avoid silent hardware skips.

### Technical details

The failing and passing tests use the same deterministic toy generator. Only the new layout uses a Q8_0 embedding in place of a separate head. Real dimensions are 2,560 by 248,320 with Q6_K rows.

## Step 2: Publish the tied Qwen projections study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the tied Qwen projections investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I explained source-level tensor selection, the two physical representations and how to reproduce both the real load and reduced test. The release repetition also restored 1,043 of 1,063 tokens with 16/16 follow-up equality.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-014 - Loading Qwen3.5 tied embeddings as a quantized CUDA output projection.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `d52be78e025da0d154fe09d1d9944c63a3cb5758` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

The repeatable part of the investigation includes both the measurement method and the evidence against alternatives.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check that separate weights remain authoritative in both uploads. The split test used one physical device. Sampling after graph replay is a separate test in GB10-019.

### What should be done in the future

Reuse the general source model configuration where it serves both dense and routed Qwen without an extra parser.

### Code review instructions

Start with `analysis/01-loading-tied-and-untied-vocabulary-matrices-on-cuda.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show d52be78e0`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
