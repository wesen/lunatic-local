---
Title: Investigation diary
Ticket: GB10-038
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Evaluate reuse of identical FP8 rows while preserving the existing warp reduction and split planes bit for bit."
LastUpdated: 2026-12-14T12:16:14.389605246-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Constrain an exact FP8 projection experiment before changing the runner

The repeated verification kernel accounts for 1.25–2.36 ms per dense graph. Each token reads the same weight vectors. The reduction order is part of the behavior, since a previous correction needed it to reproduce the ordinary target. I separated bandwidth, arithmetic reuse and exactness tests.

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

**Assistant interpretation** — Continue both the optimized kernel work and the evidence trail, and keep the public comparison current.

**Inferred user intent** — Recover additional target speed with deployable kernels and explicit correctness checks.

### What I did

Joined the GB10-028 graph records with the original per-kernel interval accounting. Wrote the [projection experiment](../scripts/01-bench.cu), staged the untouched production control and [nine candidate variants](../scripts/01-tile.cuh) in `reuse38`, and queued `gb38-bench` behind the existing sessions.

### Why

At width sixteen the charged down-projection time alone is 5.6643% of the graph. Sharing conversions preserves every FMA and can improve throughput without a different target distribution.

### What worked

The 517 dense graph observations have the same 80 + 1 layer pattern for every width. Simple parser and shell checks passed. The new run has its own source tree.

### What didn't work

Treating each token's logical bytes as separate DRAM traffic overpredicts elapsed time. The scalar baseline already benefits from the memory hierarchy.

### What I learned

The speedup bound from eliminating this work entirely is 1.051–1.060×, even before cache effects and launch overlap are considered.

### What was tricky to build

At 260 rows a two-row warp leaves a partial final block. Each extra warp must leave as a unit before dereferencing either weight or scale. The two time orders keep a possible drift visible.

### What warrants a second pair of eyes

Check that every per-lane scalar FMA uses the original 16-value order, especially across the boundary between the two activation vectors. The output stride for the last tap is 256.

### What should be done in the future

Compare hot and streaming medians, then use the launcher tests, sanitizer and a release run for any improvement retained in the library.

### Code review instructions

Read [W01 and W02](02-experiment-log-and-numerical-results.md) before inspecting `q4_hc_down_m1_fp8`, `launch_hc_mix` and [the candidate](../scripts/01-tile.cuh).

### Technical details

The controls are the 128-thread scalar kernel, 8192 columns, two 4096-column splits and exactly 40 registers per lane in the original graph. The reducer rejects duplicates, omitted widths and inconsistent resource records.

## Step 2: Check the new projection in release inference and isolate the narrower regression

The two verification widths improved on streaming data. Width one unexpectedly slowed down, so I separated the change in compiler unrolling from the change in data reuse.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results

**Assistant interpretation** — Retest the candidate on the rebased source and quantify the impact at both levels.

**Inferred user intent** — Preserve single-token accuracy and speed while improving long speculative responses.

### What I did

Integrated the shared CUDA routine in `0e1fd35`, compiled an independent baseline and tested its partial sums. Captured a fresh ABBA release run with GB10-050's helper. Added a screen of all divisors of the eight input stripes.

### Why

A fixed reduction tree keeps ordinary decode and parallel verification comparable. Reusing a single routine also changes the loop the compiler sees at width one.

### What worked

All 9,769,984 compared partials matched. All 15 Rust tests and the three sanitizer checks passed. Both HTTP pairs improved with the same full response. The release mean rose from 304.798373 to 313.555408 tokens/s.

### What didn't work

The width-one projection slowed from 1007.184 to 1051.296 µs on the streaming case. Separately, I initially pointed the HTTP reducer at the filename of the kernel summary. I moved its output to `03-wave-summary.txt` and regenerated `03-summary.txt` with the original reducer. The latter has an empty Git diff.

### What I learned

At width sixteen the kernel speed ratio was 1.8391, while the whole workload improved 2.873058%. Only part of the graph runs this projection.

### What was tricky to build

Historical `merge50` and `hc38` have distinct trees and the same timer. The repeated-weights result would have selected the wrong tile for width four.

### What warrants a second pair of eyes

Check each FP32 partial, the `m` guard, the compiler register counts and the matching HTTP hashes. The 4×2 implementation assumes even output width.

### What should be done in the future

Use `04-trial.sh` and `04-rank.py` to determine how the one-row loop should be unrolled before another release comparison.

### Code review instructions

Start at `q4_hc_down_rows` and `launch_hc_mix`. Then compare `03-native.py` against the source and the two summaries against the inputs.

### Technical details

Runs W04–W06. A 128-thread block comprises four warps. Each warp computes eight partials in the tiled path. The exact old50 and merge50 comparison for this workload appears in GB10-050 U10.

## Step 3: Retain the verification tile and restore the scalar decode loop

An apparently equivalent template specialization changed the register allocation of the single-token path. I put the original loop back, kept the measured four-token kernel separate and repeated all checks.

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

**Assistant interpretation** — Preserve the existing low-latency path while adopting only specializations justified by the Spark measurements.

**Inferred user intent** — Make a defensible optimization with a specific domain, a measured cost and straightforward review.

### What I did

I rebuilt `hc38b` with the `c5279e1` scalar restoration. I repeated the Rust and Compute Sanitizer checks, ran the exact-partial benchmark in both launch orders, and tested the full HTTP path against `merge50`.

### Why

A verification-specific speedup should not require a slower ordinary token. Sharing a template had already changed the generated scalar code.

### What worked

All 9,769,984 partials agreed, all 15 CUDA tests passed, and all three sanitizer tools reported no findings. The scalar path returned to 40 registers and width-one streaming time matched within 0.3%.

### What didn't work

CPU activity and a slower initial control affected the full-system estimate. The two paired effects differed by nine percentage points. Neither series estimates a fleet-wide gain.

### What I learned

Four-token reuse with two matrix rows balances weight traffic and available warps on the wider cases. M=4 performed worse in the initial changing-weight experiment.

### What was tricky to build

Keeping separate arithmetic loops duplicates the scalar FMA order in exchange for measured preservation of the original 40-register kernel. The shared Rust interface, buffers, scale and reduction remain unchanged.

### What warrants a second pair of eyes

Check the hidden-width guard, partial-plane layout, tail conditions for N=260 and the original source restoration. Confirm the timing estimator includes the first control.

### What should be done in the future

Inspect the contribution of this dispatch in the integrated all-request run. Reconsider width four only with a streaming test that wins in both orders.

### Code review instructions

Read W03 and W05 through W08. Compare `q4_hc_down_4x2_fp8` to `q4_hc_down_m1_fp8` and inspect the select in `launch_hc_mix`. Repeat the analyzer on the retained compressed transcript.

### Technical details

On changing weights the width-eight projection went from 1,513.712 to 1,191.552 µs, width sixteen from 2,383.072 to 1,293.632 µs. Structured pair effects +10.507106% and +1.489194%.

## Step 4: Publish the Qwen4 verification projection study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen4 verification projection investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I connected the measured graph budget to the warp assignment, the scalar regression and both release trials. The report derives the grid and the two-part FP32 layout.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-038 - Reusing FP8 weights across Qwen4 verification rows on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `8ca30114411fa06f8db1a48a8eda918ee391b9b9` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

A repeated-weight result can reverse on a full pass over the model. Restoring a separate scalar implementation recovered its original register allocation.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Inspect the retained scalar symbol, original split reduction order, selection predicate and tail warps on 260-row matrices.

### What should be done in the future

Use the final integrated service run to assess cumulative impact. Keep width four on its original mapping.

### Code review instructions

Start with `analysis/01-preserving-the-qwen4-decode-reduction-while-reusing-fp8-weights.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 8ca301144`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
