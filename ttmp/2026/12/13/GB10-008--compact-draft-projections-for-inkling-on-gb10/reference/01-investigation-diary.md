---
Title: Investigation diary
Ticket: GB10-008
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Price the proposal head, estimate token retention, validate the compact projection and confirm the complete target verifier."
LastUpdated: 2026-12-13T20:55:15.286422203-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Test a checkpoint-derived vocabulary for draft scoring

Profiling identified the second vocabulary read in each round. That read produces guesses only. I tried to remove rows without affecting the target's scoring, then verified the observable result against plain generation.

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

**Assistant interpretation** — Use the existing CUDA implementation where it fits, measure the whole request and preserve the controls.

**Inferred user intent** — Improve the Spark result without changing the answer or developing a benchmark-specific candidate list.

### What I did

Replayed the full candidate trace in NumPy, screened static rankings and checked what adding past context would recover. I factored the Markov BF16 row norm out of the DSpark shortlist, selected real token IDs, generalized the existing Qwen gather length and used it on GB10 for the Inkling FP8 proposer. I built three cap variants in a disposable tree and ran eight server launches in reverse order.

### Why

GB10-007 priced one draft vocabulary read at about 2.04 ms. Cropping the target could change its greedy maximum. Cropping only guesses gives the verifier the opportunity to correct any loss of draft accuracy.

### What worked

The Markov ranking missed seven of 7,567 selected guesses at 61,440 rows and none of the 3,596 correct prefix positions. The development streaming measurement went from 73.346931 to 77.608937 tokens/s. All 72 response digests agreed with plain.

### What didn't work

The original Qwen scoring rule missed 616 correct positions even with prompt and prior tokens added at its usual static size. Smaller tables reduced coverage and did not clearly improve throughput. I kept the per-run results, including the lower total verification time at 28,672.

### What I learned

Coverage of the selected ID cannot predict the full acceptance distribution. Changing the set of lower-ranked candidates changes the candidate selector's probabilities. The selected width went through nine extra rounds.

### What was tricky to build

The target head contains padding. I used the config's valid ID count before partitioning and verified IDs again before the gather. I had to avoid an empty dynamic ring reaching the cursor update, and preserve Qwen's earlier scoring and ring allocation.

### What warrants a second pair of eyes

Check that the fixed IDs always index the target FP8 head. Check the control paths when the target has no bundled MTP, when full scoring is forced and when loading Qwen4. The selected rows consume extra persistent memory.

### What should be done in the future

Run release HTTP and parity controls, validate continuation after a rejected guess, and use Compute Sanitizer on the gather and draft kernels.

### Code review instructions

Read P01 through P03, then follow `df2_static_ids` in `crates/cuda/src/mtp.rs`, `InklingCuda::open_on_device_with_slots` and `Qwen4DFlash2::load`. Recompute the eight launch results with GB10-004 `21-verify.py`.

### Technical details

Scripts `00-recall.py`, `02-build.sh` and `03-sweep.sh` are in this ticket. The compiled cap is 61,440 on SM 12.1. The existing `INK_FULL_MTP=1` switch keeps the full vocabulary and the target always scores all real tokens.

## Step 2: Check the selected draft table against the complete release

The compact head changed the guesses and preserved the measured greedy output. Independent builds and the change of timer from the harness to the server both reduced the apparent advantage of the development sweep. The measured saving persisted.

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

**Assistant interpretation** — Verify that the optimization survives release and different requests before generalizing it.

**Inferred user intent** — Carry the measurement method to the next family. Record both absolute cost and progress per round.

### What I did

- Rebuilt the CUDA release from the selected source in 08d119c and used the same executables for both settings.
- Ran kernel, model, prefix and sanitizer tests. Repeated direct and short HTTP comparisons in reverse order and replayed all 40 category prompts.
- Linked the exact commands, numerical tables and hashes in P04–P06.

### Why

One changed list can alter a normalized probability even if it retains the top choice. Offline retention measures do not establish end-to-end parity.

### What worked

51 tests, 24 continuation checks, four clean targeted sanitizer invocations and both five-case release suites passed. The short median improved from 72.47 to 74.99 tokens/s, the category mean from 105.54 to 108.60.

### What didn't work

Counting regressed slightly. The smaller projection also did not improve the median time to first content in the short benchmark. Neither warrants a general latency claim.

### What I learned

With 40 requests the compact head incurred 18 extra rounds while saving 3.2281 seconds of total verification time. Both dimensions matter to the decision.

### What was tricky to build

Direct decode, first-to-last stream timing and category medians have different denominators. I used the original clients and explicitly separated their results.

### What warrants a second pair of eyes

Inspect the opt-out and the matching predicate in the loader. Check that the selected table is only used for proposal projection. Review raw counters before pooling.

### What should be done in the future

Test long-context retention separately in GB10-012. If another model supplies a learned transition table, score it alongside a full-head control before choosing a cutoff.

### Code review instructions

Read P04–P06. Compare the two SHA-256 lines in 05-release.txt and 07-confirm.txt. Run the two reducers listed in P06 and check both sets of differing hashes.

### Technical details

GPU tests used one GB10 and TP1. The release had context 32,768, block size eight, one active request at a time and an FP8 proposal. No other architecture was timed.

## Step 3: Publish the compact vocabulary study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the compact vocabulary investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I derived the byte cost of the original and selected tables, distinguished candidate recall from accepted prefixes and compared all three clocks in the final release.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-008 - Reducing the Inkling draft vocabulary on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `13edb06644181c95dafce4275e164800b84c8231` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

The repeatable part of the investigation includes both the measurement method and the evidence against alternatives.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check that the compact projection is confined to proposals and that the article gives the observed first-event regression as well as the throughput gain.

### What should be done in the future

Use GB10-009 to separate template effects from projection cost and GB10-012 to check longer histories.

### Code review instructions

Start with `analysis/01-reducing-draft-vocabulary-work-without-changing-the-target.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 13edb0664`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
