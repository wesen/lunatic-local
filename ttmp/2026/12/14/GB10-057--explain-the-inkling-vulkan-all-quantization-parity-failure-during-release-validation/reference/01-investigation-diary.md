---
Title: Investigation diary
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
Summary: "Audit Inkling's CPU, sequential, batched and prefill arithmetic after the clean workspace test exposed low cosine agreement."
LastUpdated: 2026-12-14T18:08:41.574877559-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Fix sparse shader IDs in the Vulkan specialization map

The clean host run caught an Inkling correctness failure which initially resembled an accuracy difference between CPU and GPU arithmetic. I reduced it to a missing row on one Q8 projection with two input positions.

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

**Assistant interpretation** — Test whether upstream changes introduced the Inkling discrepancy and verify a fix without weakening any numerical check.

**Inferred user intent** — Produce an integration that preserves other backends and a reusable procedure for the next parity failure.

### What I did

- Reproduced the same token 99 versus 38 failure on both revisions. Compared each of five two-token windows to a common sequential reference.
- Inserted stage boundaries into a private copy of the Vulkan command schedule. Narrowed the first difference to element 1,024 of 2,048 at the gate and tested both dispatch widths.
- Reproduced a missing output on a 17-row matrix, corrected the packed byte offset in `ce1b6c3`, and reran the kernel, model, stage and row comparisons.

### Why

A causal first row is independent of its successor. Checking the same row at every schedule boundary separates the first incorrect value from the many affected later buffers.

### What worked

Before the repair 129 of 140 marked comparisons differed. Taking just the repaired shared pipeline builder into the same tree restored all 140. Ten of ten paired argmax IDs matched after the change. All four mixed-quantization model tests passed.

### What didn't work

Reading back the classifier's two output slots did not explain the discrepancy. Both agreed with what the GPU reported. The coarser stage probe first found a packed attention discrepancy and needed three additional marks to identify the gate.

### What I learned

Specialization IDs belong to shader declarations. Packed values belong to a host byte array. Only the latter determines the byte offsets. This matters for every call that leaves a shader constant at its default.

### What was tricky to build

Old scratch contents made a missing write look like a plausible activation. A NaN initialization with an explicit finite check detects incomplete coverage. Grouped diagnostic submission can affect execution, so the normal suite and a single-file repair were both necessary.

### What warrants a second pair of eyes

Inspect the untouched shader's row formula, the two-ID call and the size of the host array. Confirm that the new test exercises the production grid in both modes.

### What should be done in the future

Preserve sparse IDs and partial workgroups in future tests. A different Vulkan driver is a useful independent check. Report CUDA performance separately.

### Code review instructions

Run `03-both.sh` from the root by its ticket path, then `04-check.py`. Compare K03 with K05. Review `crates/vk/src/pipe.rs` before tracing the Inkling-specific caller.

### Technical details

IDs 0 and 2 map to offsets 0 and 4 bytes. The old second offset was 8 for an eight-byte data array. The regression covers (M,rows) of (2,17), (3,32), (4,32), including both row policies. The original CPU requirement remains cosine greater than 0.985.

## Step 2: Publish the Inkling specialization offset study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Inkling specialization offset investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I explained the causal history control and the first unequal buffer. I derived the workgroup coverage and mapped each shader constant to the actual host byte range.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-057 - Why a Vulkan specialization offset changed the tokens produced by Inkling.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `33c87bb2f300afe545c97f8f86901c3bf8aa8fdd` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

A disagreement starting exactly halfway through an output can indicate which launch shape saw a different specialization.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Compare the 17-row regression launch with the production grid. Distinguish bitwise agreement of 140 marks from cosine printed at finite precision on ten final rows.

### What should be done in the future

Preserve both dispatch modes in the tests. Retain the CPU quality checks unchanged.

### Code review instructions

Start with `analysis/01-why-inkling-evaluation-disagrees-with-sequential-decode-on-the-synthetic-checkpoint.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 33c87bb2f`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
