---
Title: Investigation diary
Ticket: GB10-017
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Verify Flint inference on one GB10 and preserve a regression baseline for shared expert kernels."
LastUpdated: 2026-12-13T22:26:04.828931354-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Separate model generation, response parsing and numerical comparisons

The same public Flint checkpoint exercised a very different path from native Qwen4. The existing CUDA loader ran immediately. Two tests that reported success concealed mismatches, so I retained their exact outputs and added a stricter analysis.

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

**Assistant interpretation** — Expand the Spark study to Flint and check whether its routed kernels and API preserve observable behavior.

**Inferred user intent** — Measure a distinct model family and carry forward verification techniques that also help Qwen.

### What I did

I ran direct generation, grouped and stepped checks, a prefix restore and a retrieval. I compared local and llama.cpp service traces and repeated the document tasks with a 1,024-token budget. I retroactively tied the saved UTC timestamps to F01–04 and added a full-output checker and aligned-logit probe.

### Why

Counting the presence of the target digits inside an unfinished response can incorrectly mark retrieval successful. Autoregressive comparisons can also overcount numerical disagreements once an early ID changes.

### What worked

Native generation reached a median 115.926923 tokens/s across nine short streams. Cached and cold direct outputs matched in the prefix test. With sufficient space all three extracted answers matched on both engines.

### What didn't work

The original grouped comparison returned 9/16. Flint included reasoning in the content field. The 32-output document response never closed its reasoning segment.

### What I learned

The role of the tokenizer, stop delimiters and server response channels must be checked independently of the CUDA kernels.

### What was tricky to build

The historical helper echoed a success flag based on an overly broad predicate. I kept it in the trace, then recomputed stricter outcomes by requiring a complete stop and literal text.

### What warrants a second pair of eyes

Review the conditional attention dispatch, the alignment between raw and generated IDs and whether a completed reasoning segment belongs in the visible assistant history.

### What should be done in the future

Compare the forced logits after a common continuation and add a separate ticket for the HTTP reasoning field.

### Code review instructions

Read F01–06, compare `00-baseline.txt` with `04-outcomes.txt` and inspect `perf_flint.rs`, `flint.rs` and `flint_ops.cu`.

### Technical details

The fixed 16-token continuation follows the existing harness. The timed HTTP generation cap is 128. The separate completeness check uses the agent guide's 1,024-token budget.

## Step 2: Compare one conditioning history under different prefill partitions

The free-run 9/16 became a single changed argmax when both paths saw identical inputs. The magnitude of the deviation still warrants investigating how grouped kernels treat activations.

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

**Assistant interpretation** — Establish what a speed result means when a model's prefill and decode disagree.

**Inferred user intent** — Preserve both the parity issue and the work needed to diagnose it independently.

### What I did

Ran the release parity test and a second diagnostic under graph and eager execution. For each generated index I compared all 150,144 logits against single stepping on the same inputs. Added four temporary combinations of existing NVFP4 matrix dispatches.

### Why

The first disagreeing token changes every subsequent input. Continuing freely would obscure the size of the actual numerical difference.

### What worked

Graph and eager decisions agreed, two forms of single-row computation matched every logit, and the original reference was stable on repeat.

### What didn't work

The grouped route still prefers 5552 over 1688 by 11.126 logits at index nine. Changing the final prefill chunk to one did not recover the missing agreement.

### What I learned

The recurrent effect here comes from historical attention inputs. A one-row tail cannot undo changes in keys and values written by the earlier grouped prompt.

### What was tricky to build

Separating an actual change in the prediction from later changes induced by the choice. I fed the stepped history back into every route.

### What warrants a second pair of eyes

Review whether dense or expert multiplication changes the disagreement. One matching winner on a repeated sentence does not establish a general accuracy benefit.

### What should be done in the future

Compare grouped projections independently and report remaining differences even when the chosen tokens match.

### Code review instructions

Read F08–F09, inspect scripts/05-align.rs, compare scripts/06-summary.txt to scripts/08-probe.txt, and check the exact 07-policies.py replacements.

### Technical details

The hardware test covered 35 windowed and 14 global layers with 32 query heads and four KV heads, six selected experts from 256. Alignment used 512 prompt tokens plus 16 scoring positions.

## Step 3: Measure Flint with the dense and expert arithmetic varied independently

The same token changed under all four tested full-prompt dispatches. Switching both families of projections to the integer route added an earlier discrepancy. No tuning switch from this experiment was promoted.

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

**Assistant interpretation** — Check the earlier matrix selection in isolation before assigning the new Flint discrepancy to the upstream rebase.

**Inferred user intent** — Retain evidence for later model bring-up and describe the remaining numerical limits before handoff.

### What I did

Ran the four combinations in [07-policies.sh](../scripts/07-policies.sh) on a disposable tree, checked the original file hashes and reduced the traces with [08-reduce.py](../scripts/08-reduce.py).

### Why

Forced histories make comparisons meaningful after the first changed choice. Free generations indicate the corresponding user-visible divergence.

### What worked

The baseline reproduced the ninth-index disagreement. All four configurations supplied the full matrix including start and end stepped checks.

### What didn't work

No full-prompt run achieved exact equality. The smallest median error, 0.02247666635, coincided with two changed winners and the slowest prompt evaluation.

### What I learned

Routing choices can reorder a few decisive logits even when aggregate similarity is high. This is separate from the intermittent behavior tracked by GB10-052.

### What was tricky to build

The experiment alters the dispatch in temporary copies. It restores both source files on exit. The generated hashes identify each build and the transcript keeps the prompt partition.

### What warrants a second pair of eyes

Verify that the dense override targets only NVFP4 and that the expert override leaves the rest of the test unchanged. The results cover one checkpoint and one question.

### What should be done in the future

Check the upstream matrix choice under the corrected dependent-launch ordering. Compare the output counts and costs before recommending a precision setting.

### Code review instructions

Read [F09 and F10](02-experiment-log-and-numerical-results.md), review [07-policies.py](../scripts/07-policies.py), and then inspect all partitions in [08-summary.txt](../scripts/08-summary.txt).

### Technical details

Input SHA-256 f4a6e31e25ceb96a9b774d3981242e9fc702cb85003290d355cc917e94ed8529. Development profile with opt-level 1. Full prefill 193.78075, 202.57891, 221.23893, 228.18274 ms. Wall window 22:06:09–22:09:22 UTC.
