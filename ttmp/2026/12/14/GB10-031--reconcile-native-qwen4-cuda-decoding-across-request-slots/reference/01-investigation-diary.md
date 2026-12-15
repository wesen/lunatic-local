---
Title: Investigation diary
Ticket: GB10-031
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Trace the first differing target state in the native Qwen4 CUDA service and validate concurrent requests."
LastUpdated: 2026-12-14T10:47:18.458140835-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Remove scheduling ambiguity from the slot experiment

I verified that earlier serial and simultaneous requests were byte-identical within each model. I set up a direct worker experiment to remove the timing of concurrent HTTP admissions from the comparison. The native release benchmark has priority on the GPU.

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

**Assistant interpretation** — Determine how far current GB10 correctness extends into multi-request execution and what blocks a reviewable change.

**Inferred user intent** — Keep exact, reproducible correctness evidence for broad model support.

### What I did

I rechecked request hashes and first differing characters. I traced the HTTP admission and native target calls and wrote a Rust probe that uses these worker APIs in a fixed sequence. I queued the experiment in tmux after the long release run.

### Why

HTTP overlap can start batch execution at a different token on every run. A direct call can fix the positions, input order, physical slots, use of prefix cloning and draft policy.

### What worked

The offline reducer reproduced both mismatches for both models. The Rust syntax probe, Python compilation and shell syntax checks passed. The named test session was staged independently of the active release service.

### What didn't work

Earlier trace data contains only text, so it cannot identify the first differing activation or even a precise token position. The release slot path has multiple independent changes in arithmetic.

### What I learned

The first differing output is not evidence of cache contamination on its own. Compare the same logical sequence at different physical slots before attributing the effect.

### What was tricky to build

State storage depends on allocated slots, hyper-connection dispatch depends on active rows, and a speculative call combines both dimensions. Each must be varied separately.

### What warrants a second pair of eyes

Check the empty-graph branch in `step_batched_slots`, the capacity of pooled-key staging, mixture of long and short histories, and whether advancing the seed depends on the physical slot in the HTTP layer.

### What should be done in the future

Run the queued matrix, examine first differing IDs and compare changes one at a time. Resolve any confirmed bug with a targeted regression test.

### Code review instructions

Start with M01 and M02 and inspect `crates/cuda/src/qwen4_runner.rs` and the CUDA scheduler in `crates/serve/src/lib.rs`. The `01-build.sh` transformations are diagnostic only.

### Technical details

Worker ingress uses the same two user messages as GB10-011. The Rust parser accepted the combined 2021 edition client. The capture distinguishes ordinary, forced eager, direct batch and speculative execution.

## Step 2: Restore the forward pass when disabling CUDA graphs

While preparing to distinguish batch geometries, I found that one of the controls did not actually execute the requested forward pass.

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

**Assistant interpretation** — Make the comparison between recorded graphs and ordinary dispatch meaningful before attributing multi-request differences.

**Inferred user intent** — Require the same correctness standard on the diagnostic route as on the optimized route.

### What I did

I traced `step_batched_slots` through `ensure_graph_batch_short`. I moved the existing environment flag test to the point that selects a graph bucket and committed `6e08dfd`. The matching script runs the original worker through greedy and sampled requests.

### Why

Short batches of supported sizes selected an empty graph branch when capture was disabled. The process could return plausible tokens from stale scratch.

### What worked

The local Rust parse and diff checks passed. The existing worker probe can reproduce the affected shape without a second implementation.

### What didn't work

The optional graph guard hid the missing launch. Single-row experiments would not exercise the bucket.

### What I learned

Testing graph capture and testing the presence of a graph object concern separate decisions. The schedule must choose between a real graph and ordinary work.

### What was tricky to build

The live test must hold the row order and sampler constant. Comparing to a different shape would also measure reduction changes.

### What warrants a second pair of eyes

Review every caller of `ensure_graph_batch_short` and the disabled-graph branch on the speculative path. The latter already has an eager fallback.

### What should be done in the future

Read the original matrix first. Confirm all 192 generated IDs on the new paired controls independently from isolated-prompt parity.

### Code review instructions

Inspect `git show 6e08dfd`, `02-graph.sh` and `02-graph.py`.

### Technical details

The new probe shares the isolated `slots37` tree with the seed study. It runs before the HTTP overlay. Only the diagnostic server build logs admissions.

## Step 3: Measure the separate effects of recurrent precision and row arithmetic

The direct worker matrix distinguishes a reproducible change in arithmetic from a permutation bug. None of the repeated or permuted fixed-shape inputs diverged in this experiment.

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

**Assistant interpretation** — Check that broad service support on the Spark includes multiple slots and useful invariants.

**Inferred user intent** — Find correctness issues before treating any concurrency speed as a publishable comparison.

### What I did

I ran four temporary builds, checked the complete acquisition order and reduced 174 output rows across ten sections using scripts/03-reduce.py.

### Why

The same prompt may have arrived alone or in a pair. A different graph shape, state representation or precision threshold can change numerics before any cross-slot overwrite occurs.

### What worked

The combined intervention changes exact primary matches from 8/30 to 28/30, and sampled matches from 6/14 to 14/14. All 17 permutations and 20 clone groups agreed internally.

### What didn't work

The duplicate speculative code pair still diverged after 56 tokens. The mixed comparison had no long standalone FP32 control. Eager execution in the old binary failed after the first token.

### What I learned

Matching just the HC reduction left 0/10 equal to the single-slot reference. Matching recurrent precision alone gave 4/10. Both sources of numerical variation matter.

### What was tricky to build

The first long prompt in the input map came from a two-slot native decode. Do not interpret the local 64-token mixed cases as exact serial equivalence.

### What warrants a second pair of eyes

Verify that the second experiment checks the 16-row arithmetic boundary as well as storing 30 MiB more per slot. Recheck the mixed case with corrected indexer storage.

### What should be done in the future

Measure a limited single-Spark path preserving ordinary small batches and controlling the extension shape. Keep the explicit BF16 control and the measured cost of larger batches.

### Code review instructions

Inspect M05 in the experiment log, then compare the CASE and PERMUTE entries of scripts/03-summary.txt. Scripts/01-build.sh records both interventions.

### Technical details

Raw trace SHA-256 begins 1ceb1206. All rates use committed decode intervals after prefill. The 520.26 intervals/s eight-slot diagnostic uses short repeated prompts.

## Step 4: Measure the cost of extending rowwise verification to larger batches

The first change that improved two-slot output agreement left open a natural question about wider verification. I compared two execution width policies on the same model and checked exact matches and throughput together.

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

**Assistant interpretation** — Determine whether a narrow change can eliminate the discrepancy without replacing the fast path for everyone.

**Inferred user intent** — Keep service throughput and document where the evidence supports exact parity.

### What I did

I ran `04-width.sh` in the pinned checkout, checked `04-summary.txt` against the retained compressed token arrays and added a fresh two-arm procedure for the integrated release.

### Why

A difference from ordinary decoding and an interference effect from a neighboring row can both change the observed output. Permutations and duplicate rows help distinguish them.

### What worked

All 18 permutation checks and 32 duplicate sets agreed. The wider precision change restored two additional matches in each of the twin and sweep groups.

### What didn't work

Neither variant restored the short code prompt paired with the 2,049-token context. The wide version dropped the single eight-slot speculative sample from 539.3354 to 201.2639 intervals/s.

### What I learned

The decision must include cost on the original workload. An arithmetic substitution that keeps the same model weights can affect the full decode path substantially.

### What was tricky to build

Token arrays from the shorter run cannot be used as references for longer runs. The original reducer loads the appropriate native control before each measurement.

### What warrants a second pair of eyes

Inspect the first different IDs at 31 and 56. Verify the lengths and row permutations in `00-probe.rs` and the scope of the scratch change in `01-build.sh`.

### What should be done in the future

Use `05-paired.sh` to compare the integrated default and combined policy and isolate the width, MoE and graph decisions.

### Code review instructions

Run both archival reductions as in M08. The new `--paired` branch must leave both originals unchanged.

### Technical details

Timing excludes prefill and counts only intervals after each first generated ID. The 64-row policy is an experiment and stays outside the runtime.

## Step 5: Follow the v0.4.8 CLI worker selection in the batch probe

The integration introduced another device configuration in the benchmark. The private verifier experiment failed to compile against the new command-line type. I preserved the failed build before updating its injection point.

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

**Assistant interpretation** — Rerun the isolated batch controls against the new CLI and runner definitions.

**Inferred user intent** — Attribute any batch differences to a measured execution change.

### What I did

I compared the compiler diagnostics to `Runner::open` and moved selection of the direct TP1 worker into the temporary probe. The same script serves the GB10-058 probe against the new code.

### Why

Both experiments access worker internals and allocate only one real device. Dispatching through a different runner would invalidate the historical comparison.

### What worked

The GB10-058 control and treatment both built, and the crate ran both sizing tests on the device host. The earlier script is unchanged for the older commit.

### What didn't work

The initial batch probe failed with 20 errors because it treated the new outer enum as the former worker.

### What I learned

An upstream API change can invalidate evidence collection while leaving the normal build intact.

### What was tricky to build

The source replacement occurs inside the parity branch and must leave all other benchmark behavior intact. The selector asserts a unique insertion point.

### What warrants a second pair of eyes

Check that no test using the TP2 launcher relies on the private selector.

### What should be done in the future

Complete the paired matrix including the graph, width and MoE controls. Keep any policy contingent on the ordinary reference and service rate.

### Code review instructions

Inspect `05-failure.txt`, `05-tp1.py` and the unmodified v0.4.8 `perf_qwen4_cuda.rs` in that order.

### Technical details

The failing tree is `f208b4c7c213278c2b93d44ab7a14eed83ced3b0`. The Rust pattern opens only `Runner::Tp1`. No production symbol or compatibility layer was added.

## Step 6: Measure all two-slot controls against a single frozen answer per input

On the first integrated worker, turning off the width-16 extension in the precision experiment made all 28 non-reference primary rows agree. The same experiment with the extension allowed left two duplicate rows at a different greedy choice.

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

**Assistant interpretation** — Rerun the controls after integrating the new benchmark API and check any change to the arithmetic results.

**Inferred user intent** — Evaluate which multi-slot changes merit investment before selecting a production policy.

### What I did

I reduced all eleven completed sections, then independently fixed the first ordinary reference for each complete prompt, mode and length. I counted control rows separately from comparisons and checked all duplicates and permutations.

### Why

The earlier totals included two trivial reference rows per section. Counting those as successes obscured the severity of the primary mismatch.

### What worked

The narrow two-slot treatment matched all 22 non-drafted and all six drafted comparisons for the primary pair. The repeated references, 35 duplicate groups and 25 permutations were consistent.

### What didn't work

The wider sweep still disagreed in ten of 21 drafted rows, and broader arithmetic in M09 had already been expensive. Eight-slot service rates moved in different directions between ordinary and speculative work.

### What I learned

Deterministic ordering within one physical shape and equality to single-slot arithmetic are distinct properties. These two prompts give little information about transfer to new tasks.

### What was tricky to build

Several controls use the same text at different generation lengths and a long prefix. Matching by name alone would merge these references.

### What warrants a second pair of eyes

Review `05-review.py` and ensure every compared row is tied to the ordinary run with the same actual input. Reading the old total alone makes base primary look like two passes.

### What should be done in the future

GB10-060 will trial the two-slot proposal on independent fixtures and preserve the negative result if parity fails. Wider precision policies stay out of production.

### Code review instructions

Open M12 for the two denominator conventions and read `05-summary.txt` for actual IDs and per-case timings. Review `6e08dfd` independently.

### Technical details

Raw archive SHA-256 begins `72aaf28b`. The pair's drafted service rose from 102.1556 to 146.4189 intervals/s for different answers. This is not a matched-work acceleration.
