---
Title: Investigation diary
Ticket: GB10-048
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigate the 752 of 860 native agreement result in GB10-046 using matching operator inputs and controlled interventions."
LastUpdated: 2026-12-14T14:23:30.875723327-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Localize the first large operator error and correct scale-before-clip semantics

The reference agreement gap was reproducible with every optional FP8 conversion disabled. I temporarily instrumented a disposable tree on the Spark. The 44-row prefill and four forced rows isolated the attention clipping operation. The original CUDA test oracle had repeated the same ordering error. The fixed kernels pass the new device case and the model-level replay.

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
>
> what's ahead of us?
>
> when do you think would you decide to stop?
>
> ok, continue
>
> ok where are we standing right now? bench wise / work wise?
>
> what's the current specs?
>
> give spencs rundown
>
> why do you think ninfer is so much faster?
>
> why does inkling not match? that seems like... maybe a problem (not sure?)
>
> also write a detailed analysis doc as a vault report about the ninfer architecture and how it works and how they are so fast.  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).
>
> which one is better, it's not necessarily vllm, right

**Assistant interpretation** — Find out if disagreement is normal or signals incorrect execution. Test a concrete correction before naming a cause.

**Inferred user intent** — Require independent evidence before declaring either engine a better implementation.

### What I did

**Commit (code)** — `cd83701`. I compared the intermediate tensors over 48 visits, created a two-head regression that failed on the old code and changed the common CUDA helper, standalone kernel, fused preparation and CUDA test oracle. I reran the original histories.

### Why

Our independent scalar model already had a precise calculation. Correcting the kernel while leaving two other implementations with a conflicting order would make future regressions difficult to detect.

### What worked

The isolated test produced −6 before the patch and −3 after. All 45 CUDA cases passed. The full forced-history default improved from 752 to 816 of 860. Mask 0 reached 828 and the comparison prompt scorer reached 827.

### What didn't work

The default still differs from the FP32 candidate on 44 prefixes. Passing easy tasks does not settle the fidelity question.

### What I learned

An internally consistent CUDA test oracle can preserve the same incorrect mathematical assumption as a CUDA kernel. Inputs that cross the threshold distinguish the implementations.

### What was tricky to build

Transient buffers are reused across stages. I collected them before the next launch could overwrite them, then replaced computed outputs with the observed values one boundary at a time. I kept the free pass as a separate measurement.

### What warrants a second pair of eyes

Check the reduction participation in `ink2_clip_head` and distinguish model-level errors from BF16 rounding. In particular only warp zero executes the short relative projection.

### What should be done in the future

Confirm the per-stage reduction after repair, repeat answer tests, rebuild optimized releases and quantify the value and cost of retaining optional FP8 conversions.

### Code review instructions

Read `crates/model/src/inkling.rs::l2_clip` first. Compare `crates/cuda/tests/kernels_smoke.rs` with its prior failing result in `03-red.txt`. Read the kernel diff in `cd83701` and run `03-test.sh` on a disposable GPU tree.

### Technical details

The input, intervention, SHA-256s, job times and counts are in A01–A05. The scripts include every injector, GPU entry point and analysis program. `05-compare.py` accepts the original experiment log as a zero-change control.

## Step 2: Separate the cost of a corrected norm from the cost of changing precision

I built a pair of isolated binaries on the new base. The only change between the two is the handling of Inkling head scales in the three CUDA files. I measured prompt and forced next-token work on exactly the same histories.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results

**Assistant interpretation** — Measure the earlier clip repair on the rebased production precision settings.

**Inferred user intent** — Find out whether better agreement came at the expense of the GB10's decode rate.

### What I did

Restored the old calculation in a disposable copy with a reverse patch, computed source hashes and built both release variants. Reused the GB10-049 clock and held histories fixed in eight processes. Added the operator, answer and timing sections to the report.

### Why

Different generated text changes later expert selections. Using the same saved IDs on both arms fixes that part of the work.

### What worked

6,144 of 6,144 top predictions matched the score capture for their own setting. Mean throughput changed by +0.005969% for one-row decode. All four short prefill pairs improved.

### What didn't work

The first load took 21.45 s and overlapped a separate build on this host. The reason for the longer startup cannot be distinguished from cold file access. The measured window started after both build and load. No difference of a few thousandths of a step per second is resolvable here.

### What I learned

Moving the scale inside the norm has a different cost from disabling the precision conversions. GB10-049 measures the latter directly.

### What was tricky to build

Building both source states in sequence can reuse a stale device module. I hashed the files, required successful restoration and compared the two prediction traces to the separately evaluated winners.

### What warrants a second pair of eyes

Verify that the reverse patch corresponds only to `6771267` device changes, and that step positions and the original forced histories match `05-clock.rs`. Check the one answer regression in A07.

### What should be done in the future

Keep both task-level and per-operator checks when evaluating the remaining 44 differing histories.

### Code review instructions

Read A06–A09, then `07-time.sh` and `07-reduce.py`. Use the complete original inputs in GB10-049 when running the reducer.

### Technical details

Mask 15, one GB10, 32,768-token context, no draft or prefix reuse, three histories per process, 255 prefill tokens and 256 steps per history. The computation excludes startup.

## Step 3: Publish the the repaired Inkling calculation study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the the repaired Inkling calculation investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

Published the equation, the intermediate tensor checks, the independent prediction panel, the changed arithmetic answer and the release control in a single chapter.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-048 - Tracing native Inkling activations to the first numerical divergence.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `86c7344a4f6de9117edfd62d4a6d83e4b8b8c01d` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

One saved arithmetic answer changed from correct to incorrect. Verification covered one Spark and the stated short histories.

### What I learned

A correct operator can reduce the score on a small answer panel. Keep the arithmetic and quality tests distinct.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Compare the common device helper against the scalar computation, then read the reductions for history agreement and throughput separately.

### What should be done in the future

Use the held-out evaluation in GB10-049 and the last-row repetitions in GB10-045 to study remaining differences.

### Code review instructions

Start with `analysis/01-tracing-native-inkling-activations-to-the-first-numerical-divergence.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 86c7344a4`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
