---
Title: Investigation diary
Ticket: GB10-020
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Pin the source of the default greedy response difference measured in GB10-015."
LastUpdated: 2026-12-13T22:38:14.805769647-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Retain the reference arithmetic for multi-token verification

The first native Qwen4 results revealed a difference between ordinary and draft-assisted generation. I changed the verifier after identifying the first unequal projection and preserved the original plain answers as a separate check.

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

**Assistant interpretation** — Require the same target arithmetic in the new model's greedy speculative path.

**Inferred user intent** — Establish trustworthy native serving results before measuring more aggressive optimizations.

### What I did

I extended the existing parity CLI in a temporary tree, built precision and split controls and traced the first embedding through a real attention hyperconnection. I extended the existing two-plane warp kernel over the token dimension and added an exact test of its partials.

### Why

Several global switches yield six internally consistent replies while changing the original target's answers. Retaining original plain IDs detects this.

### What worked

Six prompts matched both controls. Ten CUDA tests passed. The short single-slot HTTP comparison had 11/11 equal responses plus five matching feature requests.

### What didn't work

The two-slot sample changed both outputs. The first long single-slot server under-admitted context. A forced width 32 also changed a later mixed activation, although the suffix builder only reaches 16.

### What I learned

One equal mixed BF16 embedding can coexist with a different FP32 injection at the same layer. Comparing only the final token does not expose that first difference.

### What was tricky to build

Keep the partial layout compatible with the common reducer. The allocation must cover the maximum number of partial rows, including small user-selected prefill chunks.

### What warrants a second pair of eyes

Review `q4_hc_down_m1_fp8` and `launch_hc_mix` together. Check the split stride and the separation between ordinary prefill, verification and concurrent batching.

### What should be done in the future

Test the 8,192-token JSONL workload and execution without graph capture. Track the shared-memory context issue in GB10-023.

### Code review instructions

Replay V01 through V05 using the pinned binary hashes. Check original plain parity separately from within-build parity. Look for the first changing component in `06-anchor.txt`.

### Technical details

The first normalized input matches exactly. Stock M=8 differs from M=1 in 248/260 reconstructed FP32 down outputs and four injection words. The candidate has zero at all reachable verification widths.

## Step 2: Exercise suffix extension and graph-disabled verification

A long repetitive public prompt exposed how much the existing extension helps. A separate guard identified an execution path that performed no verification when graph capture was off.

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

**Assistant interpretation** — Stress the full speculative loop on a public workload and preserve a way to debug it without graph capture.

**Inferred user intent** — Keep high-throughput comparisons auditable and make failed experiments useful to the next investigator.

### What I did

I added a disposable CLI probe and width counter. I compared the 8,192-token output with the plain target twice. I extracted the verification work from the capture wrapper and reused it directly.

### Why

The short three-prompt CLI check cannot establish that repeated suffix matches work over thousands of tokens. Disabling graphs is useful only if it still executes the computation.

### What worked

Both extension settings matched every plain token. After the graph-disabled fix, the 128-token control matched the corresponding plain output.

### What didn't work

The pre-change guard caught an empty launch. Width 32 never ran because the suffix lookup adds only four or eight tokens.

### What I learned

The 16-row case accepted a smaller fraction yet produced more tokens per round. Raw acceptance alone cannot compare different proposal counts.

### What was tricky to build

The verifier and the next draft share mutable mapped memory. The same kernel order is required during graph capture and during direct execution.

### What warrants a second pair of eyes

Inspect `launch_df2_round` and the fallback after `ensure_graph_df2_round`. Check the raw final-block counts before interpreting acceptance.

### What should be done in the future

Evaluate sampled verification in GB10-024. Keep concurrent slots in a separate validation group.

### Code review instructions

Rebuild using V06 and V07. Search the logs for `WIDTHS`, `STATUS` and `Parity summary`. The reducer checks matching input IDs too.

### Technical details

The default used 901 rounds for the long test and the eight-row control used 1,286. The timer starts after the initial proposal and excludes prefill.

## Step 3: Publish the native Qwen4 verification study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the native Qwen4 verification investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I reconstructed the anchor invariant, compared reference-preserving and reference-changing variants, described the per-token split indexing and checked the rate calculation against the full ID traces.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-020 - Preserving the native Qwen4 target during speculative verification on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `a4fbea6a218fb4440fd1a926787050edb11e6081` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

No publication failure occurred. The measurements retain the scope limits described in the report.

### What I learned

Measuring every variant against the untouched plain run rejected four misleading paths to apparent equality.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the 32-row exception and avoid extending the conclusion to concurrent slots.

### What should be done in the future

Test sampled draws on the exact same histories and isolate multi-slot behavior.

### Code review instructions

Start with `analysis/01-finding-and-correcting-divergent-qwen4-verification-on-the-native-fp8-and-nvfp4-path.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show a4fbea6a2`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
