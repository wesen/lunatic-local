---
Title: Investigation diary
Ticket: GB10-050
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Keep replayable public history for the Spark work while integrating the changes in upstream main."
LastUpdated: 2026-12-14T15:15:55.561511332-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Preserve the research and code on the fork and identify overlapping changes

I published the implementation and raw ticket history in two forms. I preserved the version on which the existing Spark measurements were obtained before integrating a newer upstream release.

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
>
> fork and push btw, so we don't lose our work
>
> Include the complete ticket history on the public fork too
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address

**Assistant interpretation** — Make the full research recoverable and rebase the implementation, examining the new optimizations and remaining risks.

**Inferred user intent** — Keep an auditable public record and carry the optimization work across upstream releases.

### What I did

I verified the parent and fork, filtered a disposable clone, compared root trees, checked tracked objects and pushed two archived branches. I fetched upstream main and enumerated the intersection of changed paths.

### Why

A review branch needs a narrow diff. The complete record also needs durable public references to historical commits.

### What worked

GitHub confirmed both archive commits via the remote ref protocol. The complete research checkpoint includes all earlier ticket commits. The code archive contains 38 commits.

### What didn't work

Initial archive checks flagged an ordinary Rust function, test binary names and named tests as possible credentials. A narrower provider pattern and synthetic checks resolved these false positives. Neither failed run pushed.

### What I learned

The upstream moved from v0.4.5 through v0.4.7. There are 23 overlapping files including 435 lines changed upstream in qwen4_runner.rs.

### What was tricky to build

Rewriting the only branch would invalidate historical citations. A pre-rebase branch with the actual historical IDs allows source reconstruction.

### What warrants a second pair of eyes

Inspect the new upstream GPU gates, changes to the request handling and arithmetic, then examine each resolved hunk against both bases.

### What should be done in the future

Run the rebase. Verify that the test and measurement inputs still invoke their intended code after integration.

### Code review instructions

Start with scripts/00-overlap.txt. Check the two U01 branch digests, and confirm the code tree object before comparing benchmark numbers.

### Technical details

I used the existing GB10-002 publication scripts in disposable bare clones. A literal comparison of mode, object ID and file name covers every root directory outside ttmp.

## Step 2: Reconcile the two CUDA implementations and publish the result

I replayed 148 commits, verified the entire ticket tree and published the two rebased histories. The useful integration work continued after Git accepted the last conflict. Code that compiled against one set of feature flags failed when the other set was active.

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
>
> fork and push btw, so we don't lose our work
>
> Include the complete ticket history on the public fork too
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address

**Assistant interpretation** — Rebase, preserve both versions, analyze the upstream choices and test what applies on GB10.

**Inferred user intent** — Keep an inspectable public copy and learn from the other CUDA targets without losing the measured behavior.

### What I did

Recorded every conflicting range in `00-conflicts.tsv`, saved the 148 pairs of hashes and checked the before and after trees. Reviewed the new prefill, draft, sampling and stream paths. Fixed the Responses collector, feature-only tests and sampler API in `25b4d54`. Updated the new QSC symbol checks after a native test build failed.

### Why

The new code chooses among GPU types, memory sizes and parallel decompositions. Syntactically independent changes can still refer to removed fields or assume a fixed list of compilations.

### What worked

All 103 enabled host tests passed. The six CUDA programs and the entire native CUDA and serving test set built on the Spark. The archival code ref, archival research ref, new code ref and new research ref all have independent remote verification.

### What didn't work

Two host builds failed on missing fields or Vulkan-only modules. Three upstream CUDA tests still referred to a function whose import disappeared when the target list became dynamic. One invocation built a malformed empty shell guard. U04 records the retry.

### What I learned

Most paths with edits from both sides had no conflict markers. In particular `qsc_parity.rs` and `http.rs` each needed manual work after the rebase. The split projection intended for larger GPUs has an independent row-count rule.

### What was tricky to build

The rank-local head copies selected rows in a CPU loop. Every valid and padded row needs a device-side ID for sampling even on the branch which skipped the original gather kernel.

### What warrants a second pair of eyes

Check rank-local versus global vocabulary sizes, how each path observes stream ordering, and whether the reasoning delimiter can cross event boundaries. The single-device TP test cannot establish physical link bandwidth.

### What should be done in the future

Exercise both binaries on identical requests and inputs. Measure the L2 option on the 24 MiB GPU and classify which of the other conditional changes can actually execute.

### Code review instructions

Compare GB10-050 `scripts/00-impact.tsv` to `00-conflicts.tsv`. Read U03–U05, inspect `25b4d54` and the QSC loops, then repeat the Cargo scripts. Use `00-map.tsv` when looking up older diary SHAs.

### Technical details

Rebase `3b3fc97..b154a01` onto `2f366c8` yielded `9c58a24`. Tree `73fd873beab056accba51ddc8b36fc459472c675` matches. The lease applied solely to `gb10-spark` at `85c2c4e` and moved it to `a23c8ac`.

## Step 3: Test both releases on the Spark and isolate unstable comparisons

I completed the native release and CUDA test runs, then compared all seven short server configurations. The cross-version comparison introduced a second question. Two of the three models with conventional QSC weights failed to reproduce the same greedy completion in repeated fresh processes.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results

**Assistant interpretation** — Measure the impact of the incoming code down to execution paths and preserve enough context to act on a regression.

**Inferred user intent** — Keep valid gains across releases and avoid attributing a change in generated work to faster kernels.

### What I did

I exercised synthetic multi-rank tests on the single GB10, replayed the original short client in both binary orders, forced both prefetch choices, and inspected content as well as speed. I opened GB10-051 for Qwen's marker and GB10-052 for MoE repeatability. I queued a warm-file repeat, prompt-length sweep, API checks and the long JSONL control.

### Why

The upstream changes target several discrete GPU sizes. Compute capability alone cannot predict which of those changes will help a 48-SM unified-memory system.

### What worked

All 137 CUDA-enabled tests passed. The fresh servers produced identical response keys on Qwen4, Qwen3.5 4B and Inkling across the two versions. The full and filtered history publication receipts agree with the intended trees.

### What didn't work

The two speculative effects changed direction on reversal. Flint and Qwen3.6 had inconsistent greedy completions. My first Responses client incorrectly required a nonempty item after one generated token.

### What I learned

A model can consume the budget with control IDs alone. Recording the channel digest and completion count made it possible to detect changed internal reasoning even when visible text was empty.

### What was tricky to build

I kept the historical wrapper and prompt set fixed while rerunning on a new pair of source trees. Concurrent checkpoint transfer and first-touch costs still limit the strength of a throughput comparison.

### What warrants a second pair of eyes

Check the two runs with stable-looking mean speed and unstable content first. Re-run the reducer against the compressed source and review the per-pair rates, including Qwen4's first 121.313 result.

### What should be done in the future

Finish the focused regression studies and rerun with controlled residency before drawing conclusions about the DFlash changes.

### Code review instructions

Start at U06–U08. Check `05-compare.sh`, the GB10-011 client and `05-reduce.py` in order. Compare `05-client-initial.py` and `05-client.py` for the one-token case.

### Technical details

The local host suite used Rust 1.90.0 and the Spark used Cargo 1.100 with CUDA 13.0. Seven modes × four server starts × eleven requests produced 308 records. Each launch contributed nine timed streams of 128 tokens.
