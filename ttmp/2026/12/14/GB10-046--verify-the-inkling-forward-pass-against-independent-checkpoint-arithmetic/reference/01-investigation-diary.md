---
Title: Investigation diary
Ticket: GB10-046
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Use the published checkpoint and explicit numerical operations to evaluate disagreements independently of either fast decoder."
LastUpdated: 2026-12-14T13:39:54.097241478-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Build a calculation independent of both serving engines

A disagreement between two greedy outputs does not identify a more faithful implementation. I set up a third calculation with a declared numerical contract and fixed histories. The calculation keeps the checkpoint’s actual quantized representation.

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

**Assistant interpretation** — Check each runtime against the underlying arithmetic while keeping output quality a separate question.

**Inferred user intent** — Avoid tuning for token agreement with a comparison server by default.

### What I did

I inspected the published checkpoint, probed the installed Transformers implementation, inspected the native loader and both operator implementations and developed a teacher-forced PyTorch calculation. I tested synthetic layers locally before sending it to the Spark.

### Why

The simplest test is an independent Transformers forward. This image does not support the loop checkpoint. The existing Rust reference takes GGUF. I needed to avoid changing the input weights during the comparison.

### What worked

The pinned image parsed all 1,244 tensors. CPU tests covered both expert formats, both tap conventions, normalized mixing and five representative layer and pass combinations. The scheduled Spark job repeats the device probe.

### What didn't work

AutoConfig rejected the loop type. An early synthetic MXFP8 signal rounded to zero because of the test’s out-of-range mantissa. Encoding the intended value through the stored block exponent fixed the fixture.

### What I learned

The serialized weights, optional weight conversions and runtime activation quantization are three distinct sources of error. Comparing all BF16 options in the engine still leaves mixed-precision expert computation.

### What was tricky to build

Every core pass restarts from the prelude, reading its predecessor’s block bank. The KV convolution layout changes at global attention layers. Expert gate and up rows are interleaved. I verified each detail against two implementations.

### What warrants a second pair of eyes

Review the routing weight insertion point before mid-activation quantization, the controller norm and the suffix-independent row index at the first difference. Pay particular attention to the explicitly modeled rounding boundaries.

### What should be done in the future

Reduce all six histories, test the shared-prefix predictions, compare per-position distributions and use a layer trace for large residuals.

### Code review instructions

Read C01–C03. Run `python3 scripts/02-test.py` from this ticket, then inspect `scripts/02-math.py` in the order schedule, mix, layer, experts and evaluate.

### Technical details

The launcher uses the same offline image as the comparison with no serving runtime imports. Decode at most eight experts’ matrices per group to avoid a full 24-layer FP32 allocation.

## Step 2: Score both sets of histories before attributing a precision gap

I ran the four registered profiles over the fixed histories. The aggregate result reversed the impression from the first three disagreements. I preserved the two candidate histories and the full log so that any later changes can be compared at exactly the same input.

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

**Assistant interpretation** — Decide whether either engine is closer to the checkpoint on the same input.

**Inferred user intent** — Separate computational fidelity from a better answer and from maximizing tokens per second.

### What I did

I ran the offline image on the Spark and joined the result to the forced native runs and the vLLM prompt scores. See C04 and C05 for commands, hashes and every counts table.

### Why

The first point of divergence can occur near a tie. All later conditional distributions still matter.

### What worked

No shared prefix changed its leading token or margin when the future suffix differed. The ranking between the two candidates survived all four precision settings.

### What didn't work

The four optional FP8 conversions did not explain the aggregate gap. The first three contested words were unrepresentative.

### What I learned

The FP32 reference preferred the vLLM prompt choice 84 times to 9 at the 102 disagreements. On nine rows it chose a third token.

### What was tricky to build

Deduplication must include the distribution just before the first different token. Removing only the common tokens would leave three duplicated rows.

### What warrants a second pair of eyes

Check the assumption about which BF16 boundaries to round and the candidate log-probability join. The prompt scorer does not follow the same execution path as one-row decode.

### What should be done in the future

Compare direct live scores and replay actual inputs at the first divergent operation in GB10-048.

### Code review instructions

Inspect `scripts/03-reduce.py`, re-run it from the scripts directory and compare all lines with `03-summary.txt`. Confirm C05 distinguishes margins from regret.

### Technical details

**Input** — six histories with 960 positions per mode. **Control** — all 100 duplicates exact in each condition. **Evidence** — `02-all.txt.gz` and `03-summary.txt`.

## Step 3: Publish the independent Inkling checkpoint study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the independent Inkling checkpoint investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I evaluated ordinary vLLM on all 960 forced prefixes and joined the live rows to the four independent references. I verified 100 duplicate histories per setting, included the before and after scores and published the schedule and representation details.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-046 - Evaluating Inkling directly from its quantized checkpoint on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `3be36138de05804d97d226d0e6ddfdf7423da491` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The standard Transformers loader in the pinned image did not implement the fixed loop. The separate eager calculation covers the short-input domain and the original serialized experts.

### What I learned

Quantized checkpoint expansion, choice of rounding policy and choice of conditioning input all matter. Two of the first three local disagreements favored the implementation with the larger total error.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Verify indexing at the first differing decision and whether a candidate ID could be absent from a top-two report. Check that the activation switch leaves weight decoding unchanged.

### What should be done in the future

Use the separate GB10-049 samples to measure full-distribution errors and timing.

### Code review instructions

Start with `analysis/01-tracing-inkling-from-native-checkpoint-values-to-token-probabilities.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 3be36138d`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
