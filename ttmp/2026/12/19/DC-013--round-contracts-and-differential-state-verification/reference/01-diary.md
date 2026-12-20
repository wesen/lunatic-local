---
Title: Diary
Ticket: DC-013
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Experiment design and reproducibility notes."
LastUpdated: 2026-12-19T22:29:07.12203233-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Check two exact couplings and reject an information leak

Specify the output and machine-state contract that qualifies each policy. Reproduce the two-slot discrepancy and identify the first transition where execution differs.

### Prompt Context

**User prompt (verbatim)**

> how does this align with our starting point / zip / md?
>
> can we augment this and validate / reprouce benchmarks / different approaches from the literature / research to validate how well this works? can this be merged into the tickets you showed?

**Assistant interpretation** — Map the December 19 archive to the current system and make the literature comparisons part of the proposed ticket.

**Inferred user intent** — Establish how much of the research claim is testable with this engine.

**Baseline revision** — `4582fd2` on `research/decoding-compiler`. This step defines the study. The open tasks track implementation and validation.

### What I did

Added `scripts/01-coupling.mjs` using the checked-in calculus. Ran it and `node tools/decoding-compiler/calculus/test.ts`.

### Why

A finite law test distinguishes sampler validity from greedy string equality and performance.

### What worked

All 15 existing tests passed. Two different couplings preserved ordinary completion across all 62 entries. Expected output lengths at the root were 15/8 and 41/12.

### What didn't work

A deliberately chosen post-selection rule changed the root probability to 3/4. The flow check rejected it as required. The two-slot discrepancy remains unexplained.

### What I learned

Individual correctness of two kernels does not license a choice after observing a private draw.

### What was tricky to build

The hit flag carries information beyond the transcript. Test both values, including terminal entries.

### What warrants a second pair of eyes

An exact binary law cannot establish CUDA state equivalence or block verification on an arbitrary vocabulary.

### What should be done in the future

Extend the finite test to the block algorithm and run the independent continuation test at each controlled stop.

### Code review instructions

Run `node scripts/01-coupling.mjs` inside this ticket. Review the joint marginal checks, `seal` and the negative control.

### Technical details

The four-token horizon admits three proposals plus a bonus. Both kernels share the same fair draft marginal. The negative control redraws only on a zero draft.

## Step 2: Define finite and physical qualification separately

Qualify finite sampling laws and test continuation state on single and fixed two-slot CUDA runs.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-013 intern guide and deliver it to reMarkable. Implement and verify the ticket in the requested order.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I checked the finite-flow proof and documented the cold-prefill handoff and fixed-membership two-slot tests. The guide gives the anchor convention and independent controls.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

The original 15 calculus tests passed. The independent exact block calculation yielded 167/48 outputs at the root, 1/16 above maximal coupling. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

A prompt checkpoint replay reaches the original prompt, leaving the actual post-commit state untested.

### What I learned

Qualify finite sampling laws and test continuation state on single and fixed two-slot CUDA runs.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Version the reference contract for observers, scheduling actions and semantic edits. Verify visible information, proposal preconditions and continuation ownership.

### What warrants a second pair of eyes

Inspect the denominator of the residual distribution and ensure the last emitted anchor is withheld from cold prefill.

### What should be done in the future

Implement the third law and measure the first logical mismatch at fixed membership on Spark.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-round-contracts-and-differential-state-verification.md). Cross-check its worked example against the files in RelatedFiles. Inspect the denominator of the residual distribution and ensure the last emitted anchor is withheld from cold prefill.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-013 Round contracts and differential state verification.pdf -> /ai/2026/12/19/DC-013
```

## Step 3: Check three proposal laws against ordinary completion

Added exact block verification to the existing finite checker.

### Prompt Context

**User prompt** — See Step 2.

**Assistant interpretation** — Produce the DC-013 intern guide and deliver it to reMarkable. Implement and verify the ticket in the requested order.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — 4c920bc

### What I did

Derived draft conditionals from the mass of each three-token prefix and applied the capped likelihood ratio, correction law and longest successful test in Sun et al. Algorithm 2.

### Why

Candidate IDs give one realization. Block verification needs the conditional probability of alternatives, including correlations between successive drafts.

### What worked

All 19 calculus tests and the Rust matched-seed sample test passed. Both flow and final-law comparisons succeeded for all 62 entries per arm.

### What didn't work

A policy conditioned on the private proposal returned one with probability 3/4 instead of 1/2. A bare vector of draft IDs failed admission.

### What I learned

Block verification gives 167/48 expected outputs at the empty history, a gain of 1/16 over maximal coupling. This statistic excludes execution cost.

### What was tricky to build

Zero residual mass at a prefix with ratio one can be skipped only when a longer test succeeds with certainty. The enumeration weights the latest success before normalizing its correction row.

### What warrants a second pair of eyes

Review the zero-mass case, conditional draft normalization and the last reserved target draw.

### What should be done in the future

Require a trustworthy proposal law before considering block verification for an actual drafter.

### Code review instructions

Inspect tools/decoding-compiler/calculus/model.ts and test.ts, then rerun [the script](../scripts/01-coupling.mjs) from repository root.

### Technical details

Exact rational weights use the existing arithmetic. [Run evidence](../scripts/finite.txt) includes root length distributions, the invalid policy and the sampled Rust control.

## Step 4: Measure physical handoff and isolate the two-slot disagreement

Ran the versioned Spark diagnostics and restricted service batch choices to the native action.

### Prompt Context

**User prompt** — See Step 2.

**Assistant interpretation** — Produce the DC-013 intern guide and deliver it to reMarkable. Implement and verify the ticket in the requested order.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — 0b1478a

### What I did

Added a consuming completion callback with cursor and width checks, contract metadata, a physical handoff exercise and a fixed-membership comparison. Reused the single-row decoder for live and independently reconstructed continuations.

### Why

An output prefix alone cannot establish that the next ordinary draw sees the same state. Replaying a prompt checkpoint also skips the physical handoff.

### What worked

All 182 live eight-token continuations matched ordinary generation. All 618 terminal discard and slot reuse checks passed. All 86 paired cold and restored state probes agreed. All ten retained-key corruptions were detected and restored.

### What didn't work

Both diagnostic commands intentionally exited with status 1. Forty suffixes differed after one fresh prefill and sixty after split prefill, with 72 in their union. Both slot shapes repeated their own outputs, then disagreed with each other at generated indices 7 and 17.

### What I learned

First mismatches in two slots had equal incoming IDs and inverted top-two rankings on reprojection. This localizes the decision. The first underlying numerical change is still unknown.

### What was tricky to build

The new anchor is held out during prefill and consumed once on the next step. A host rendezvous test held back the final writer. The production runner keeps exclusive access through the existing CUDA stream fence.

### What warrants a second pair of eyes

The probe samples the first GDN head of each layer and last retained KV row. The fused greedy head and reprojected logits may differ numerically. Review the remaining scope in the qualification report.

### What should be done in the future

Trace intermediate layer values at the first unequal prefix. Keep cross-prefill and multi-slot equivalence unqualified.

### Code review instructions

Read [the qualification report](../scripts/qualification.md), compare `scripts/results.txt` with `python3 reduce.py` in scripts, and inspect DflashRound::resolve and qualify_handoff.

### Technical details

The local no-default-feature checks passed five CUDA host tests, two perf binary tests and twelve registry tests. The Spark release used GB10, FP8 KV, context 4096 and chunk 512. The original tokenizer filename assumption failed. The actual tiktoken.model and configuration identities are recorded.
