---
Title: Investigation diary
Ticket: GB10-047
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compare completed answers on deterministic tasks where correctness is independent of either inference runtime."
LastUpdated: 2026-12-14T13:39:56.820260611-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Freeze the scoring rules and separate generation from assessment

Before another engine comparison I committed to grade the requested output, including its type and completeness. The script computes the answer keys without model calls and compares the visible answer obtained from either engine’s ID stream.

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

**Assistant interpretation** — Use independently checkable tasks to ask whether disagreements imply a worse result.

**Inferred user intent** — Answer the practical quality question without attributing authority to one runtime.

### What I did

I prepared forty prompts, locked their keys and unkeyed inputs separately, wrote strict and secondary scoring rules and verified the common tokenizer. I isolated the native test in a disposable binary and reused the vLLM comparison launcher.

### Why

Scoring first-diverging generated words or matching one engine’s greedy prefix cannot decide which result solves the problem. The evaluation distinguishes these differences from unsuccessful answers.

### What worked

The synthetic decoder and grammar tests passed, including duplicate JSON keys and a missing answer after a thought message. The instrumented CLI built successfully.

### What didn't work

The existing 40-prompt category suite mixes subjective and objective tasks and cannot independently score every response. I retained that suite for performance and introduced a fixed diagnostic set with exact keys.

### What I learned

Using the same decoder allows the raw token sequence to be checked separately from the parser in each server. A chat message can end before the complete model output.

### What was tricky to build

The input suffix and the output channel markers have separate roles. The CLI removes a pre-inserted assistant prefix and stops only at end-of-sampling, then the same extraction function decodes all arms.

### What warrants a second pair of eyes

Review that every recorded prompt token matches and every retrieval example exceeds one window. Check failures for differences between the API and the common decoder.

### What should be done in the future

Evaluate all four logs and report both wins and losses with the actual responses. Avoid inferring a population ranking from a small designed panel.

### Code review instructions

Regenerate the fixtures and run `02-score.py` with no arguments for the self-tests. Inspect the Rust snippet and the two launcher scripts against Q01–Q03.

### Technical details

The Spark GPU runs all four conditions serially. The two unkeyed input clients have no answer key in their inference inputs. Only the offline analysis joins results to the keys.
