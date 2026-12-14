---
Title: Investigation diary
Ticket: GB10-019
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Trace repeated initial predictions on the CUDA Qwen35 path and report the true number of prefix tokens reused."
LastUpdated: 2026-12-13T22:32:39.556881138-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Reproduce a stale activation row and check sampled output against greedy scores

The minimum signed-off GPU test needed both large-vocabulary screening and a replayed graph. The wrong row affected sampling after a new prompt while the greedy result remained valid.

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

**Assistant interpretation** — Use the real failure to add a regression that future checkpoints select without requiring a 4B download.

**Inferred user intent** — Keep a reusable way to distinguish sampler defects, stale logits and model wording.

### What I did

I traced the screened head from the token sampler to the activation row. I reused the sidecar fixture for a second test. I compiled independent before and after executables, ran the controls, moved row selection outside capture, and passed cache counts through the CUDA chat interface.

### Why

Turning off either optimization changed the behavior. A numerical comparison at the logits boundary is more precise than testing one sentence.

### What worked

The initial graph test failed with winners 14420 and 61. The corrected version and both controls passed. All fourteen Qwen and sidecar tests passed. Both seeded requests returned one short sentence and the remaining 17 digests agreed.

### What didn't work

The dense follow-up still got no hit. The rendered header for a completed assistant turn differs from the previous generation header. A mutable default in the initial service change also produced a compiler warning. I isolated it to the Vulkan branch.

### What I learned

Host-side state computed during CUDA capture is not part of graph replay. A method taking a mutable reference at the request boundary is sufficient to update it.

### What was tricky to build

A 128-row toy output did not exercise screened Q6_K. The new fixture chooses the exact minimum shape accepted by the existing repacker. The binary freezer holds the failed and passing revisions independently.

### What warrants a second pair of eyes

Check the local logit read after graph verification and after a final partial prefill chunk. The service now forwards an actual hit. Test the rendered prompt before assuming an entire turn remains a prefix.

### What should be done in the future

Use the actual release profile for a final replay and investigate saving a pre-existing chunk boundary for completed turns.

### Code review instructions

Review `crates/cuda/src/qwen35.rs` and `tp2_qwen35_parity.rs` next to S01–S05. Run `01-control.sh` for the frozen before and after builds. Compare the two `seed` rows of `03-summary.txt`.

### Technical details

The test generator moved from `qsc_parity.rs` to `tests/common/mod.rs` unchanged apart from imports and visibility. `CudaSpecStats` is shared by GGUF and native paths. Native Inkling needs to supply its internally restored count independently.

## Step 2: Publish the Qwen graph replay study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen graph replay investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I repeated the first HTTP experiment with the repaired CUDA release. Both 15-token samples stopped naturally and all 19 replies matched the development service. I explained how an in-bounds read can use a stale activation row.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-019 - How a CUDA graph replay selected the wrong Qwen logits.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `555cbcb15174dcf8a905bc5bd778043fc61296b0` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The model still wrapped JSON in a fence. One long follow-up had no prefix hit. Neither is counted as a successful feature check here.

### What I learned

Repeated wrong text can be deterministic. A logit identity is a more discriminating regression than the digest of two seeded draws.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Verify that every consumer requiring full logits sets the host row on each invocation, including a graph replay. Check the distinction between prompt length, generated count and row offset.

### What should be done in the future

Exercise further sampling controls under the same history. Use GB10-021 to investigate the remaining zero-token reuse on the document prompt.

### Code review instructions

Start with `analysis/01-verifying-cuda-sampling-positions-and-cache-reuse-at-the-chat-boundary.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 555cbcb15`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
