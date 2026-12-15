---
Title: Investigation diary
Ticket: GB10-058
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Keep the GB10 Qwen4 batched decode reduction independent of a prefill-only buffer limit."
LastUpdated: 2026-12-14T18:51:06.090792139-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Decouple the HC down reduction from prompt capacity

With an identical third proposal block the native verifier could still disagree across two prompt chunk sizes. I used the default reduction as the reference for the single-device Spark batch and reserved the partial output needed to keep it.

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

**Assistant interpretation** — Repair the new chunk control failure without giving back the memory savings from GB10-043.

**Inferred user intent** — Make chunk tuning independent of the arithmetic of the tested multi-slot batch.

### What I did

I wrote the shape test, captured a failing 32-row example, implemented `8b837d6` and reran the host checks. I then staged two archived builds with the same probes and an inverse patch isolating the change.

### Why

At the default chunk four partial sums fit to 512 rows. An extra buffer capped at 2,048 small rows is much cheaper than reserving the entire output vocabulary for every slot.

### What worked

Both extracted host tests passed after the change. The Spark crate also passed the same two native tests before building the instrumented binaries.

### What didn't work

The previous criterion at 32 rows selected one split for the minimum chunk. A Git patch check from inside a nested directory was insufficient to confirm the path, so the script verifies the complete file digest after applying it at the archive root.

### What I learned

The capacity of a temporary partial product can set its floating-point reduction order even for requests shorter than either chunk.

### What was tricky to build

I retained the separate rowwise path for single-slot verification, the ordinary prompt dispatch and the previous limits on other hardware. Only a non-sharded multi-slot SM121a worker uses the new ceiling for a batch.

### What warrants a second pair of eyes

Check the three calls to `launch_hc_mix` and the partial allocation. A single caller using a different limit would weaken the reasoning about the buffer bound.

### What should be done in the future

Verify every observed step, returned vector and allocation against the reference and check that the old implementation still reproduces its failure.

### Code review instructions

Read H01 and the red and green transcripts. Then compare the inverse patch and the two source object IDs enforced by `01-trial.sh`.

### Technical details

HC uses 260 float values per partial on this model. The ceiling costs at most 2,129,920 bytes of storage, including the part that already existed.

## Step 2: Complete the four combinations of lead-slot and batched arithmetic

The batch-only correction failed on six out of seven active sizes in each protocol. The lead slot still used the chunk-dependent arithmetic during prefill. Changing both stages recovered every tested group.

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

**Assistant interpretation** — Follow the device mismatch into the prompt processing that initializes every duplicate slot.

**Inferred user intent** — Require an exact repeat of returned answers before accepting a resource optimization.

### What I did

I retained both red controls, tested the other two combinations without changing the prompt, then expanded the Rust shape test. I committed the two-phase change as `1336786` and queued direct checks around the new boundaries.

### Why

Arithmetic at the first lead-slot call affects the entire hidden history shared by the group. Equality of candidate tokens at the last call does not repair a different prompt state.

### What worked

All seven active sizes matched with either third-round policy under the joint correction. The extended host tests passed once the largest prompt size entered the capacity calculation.

### What didn't work

With only the initial fix I observed 1/7 matches in each protocol. The first amended unit test showed a one-split versus four-split difference at 65 prompt rows. A reducer initially missed a section closing line and was fixed before interpreting the data.

### What I learned

Two changes that each leave discrepancies can jointly remove them when successive phases share state.

### What was tricky to build

Capacity for the prompt can exceed the verifier limit and the reverse is also possible. The code computes their maximum before bounding the four-way projection.

### What warrants a second pair of eyes

Review the treatment of lengths greater than 512 against the old default and check that larger prompt buffers still cover unsplit rows.

### What should be done in the future

Require all boundary checks on the real model. Keep different prompt partitionings and comparison to single-slot arithmetic outside this conclusion.

### Code review instructions

Run `03-cross.py` on both archives. Inspect the existing `prefill_ragged_slots` and the updated `hc_split_limit` before reviewing the later strict run.

### Technical details

The full Cartesian comparison used 40 launches in H03–H05. The independent final replay adds sixteen treatment cases and three paired lengths.

## Step 3: Verify the combined reduction during both prefill and batched verification

The first treatment changed only the verifier and missed the prompt state that feeds every slot. I reran the comparison using the joint reduction, separating equal-batch reproducibility from equality between different batch sizes.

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

**Assistant interpretation** — Identify where the difference entered and test the exact implementation that will ship.

**Inferred user intent** — Keep the default output for a fixed workload and avoid using more memory than necessary.

### What I did

Built both variants in the isolated reduce58 tree. Checked both final-proposal policies at each available chunk limit and added paired lengths 65, 512 and 513. Saved the raw device log and the reduction in H07.

### Why

The first failing length was 65. The historical four-way operation changes above 512. Each size fits in one call on both sides, which holds the sequence of operations fixed outside the reduction.

### What worked

The original 2,048-row control matched all 8,646 returned IDs in the main replay and all 34 additional IDs at the boundaries. Both native shape tests passed.

### What didn't work

The original small setting differed from its own default in five of six trials. The earlier batch-only intervention did not solve the problem.

### What I learned

Duplicated slots let the harness verify every output while logging one answer per group. Counting copies as independent test prompts would overstate coverage.

### What was tricky to build

The verification row count and the largest prefill size both contribute to storage. The allocation and launch decision must use the same partial limit.

### What warrants a second pair of eyes

Confirm that rowwise FP8 paths and the explicit disable flag still have priority. Inspect the 64-slot upper bound and the conditional four-way rule.

### What should be done in the future

Keep cross-slot comparisons in GB10-031 and GB10-060. Keep this change independent of sampling policy.

### Code review instructions

Read 1336786 after 8b837d6, then inspect scripts/04-check.py with scripts/02-report.py. Replay both compressed files in H07. Check the counterexamples before comparing the positive cases.

### Technical details

Public code c7f0b78. The allocation adds at most 1,064,960 bytes among the measured minimum configurations and no bytes at the old 2,048 default. The GB10 branch requires TP=1 and more than one configured slot.

## Step 4: Publish the Qwen4 batched projection study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen4 batched projection investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I reconstructed the original launch condition, derived the allocation bound, explained the four treatment cells and linked both raw captures to their reducers. I checked that the published runner matches the uninstrumented treatment before adding the tracing code.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-058 - How the Qwen4 prefill chunk changed batched CUDA results on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `ecdc7b0c4453d49174379ab776cb9eb3f6be4181` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The replay controls a fixed prompt at a fixed batch shape. It measures neither multi-user quality nor proxy performance.

### What I learned

The same rule applied to both phases. Passing a launch-shape test alone left the prefilled state uncontrolled.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Review the treatment combinations and distinguish repeated positions from independent inputs. Check that the two 64-slot trials really use a cap of 2,048.

### What should be done in the future

Retain the cross-slot and workload studies separately. Future changes should repeat the minimum and boundary tests when the batch geometry changes.

### Code review instructions

Start with `analysis/01-preserving-the-gb10-batched-hyper-connection-reduction-across-prompt-chunk-limits.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show ecdc7b0c4`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
