---
Title: Investigation diary
Ticket: GB10-051
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Track Qwen3.6's duplicate answer and closing marker through the model prompt, decoder and HTTP event handling."
LastUpdated: 2026-12-14T16:12:08.340803722-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Match the disabled-thinking suffix to the checkpoint and split generated spans

I investigated the difference between a valid arithmetic value and a valid API response. The original Qwen3.6 response repeated the value around a closing reasoning marker.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results

**Assistant interpretation** — Treat formatting and arithmetic as separate regressions while reevaluating the serving paths.

**Inferred user intent** — Avoid reporting throughput as success when a client cannot parse a short answer.

### What I did

I read both GGUF templates, confirmed special token types, wrote a failing byte-level fixture, fixed the assistant suffix and enabled the existing reasoning state machine for Qwen3.

### Why

An extra closing marker is ambiguous once visible data has streamed to a client. The checkpoint specifies the empty span exactly. Starting with the correct prompt avoids a speculative rollback.

### What worked

The first regression failed at the missing newline. All twenty pure serving tests then passed. The changes reuse the code path already verified on Flint.

### What didn't work

The old client counted generated thoughts as ordinary content on dense requests. The old Qwen3.6 answer was malformed on both sides of the rebase.

### What I learned

These dense and routed templates have different implicit thinking defaults but agree when explicitly disabled.

### What was tricky to build

I retained ordinary literal text and did not change the Qwen4 tool grammar or infer thinking state from a closing marker later in the answer.

### What warrants a second pair of eyes

Confirm that tokenization on the real GGUF matches the intended suffix. The fixture maps newlines one byte at a time while a real BPE can merge them.

### What should be done in the future

Run the matched two-model server checks in C02, including Responses event assembly and a length-limited reasoning span.

### Code review instructions

Review the generation suffix in crates/serve/src/lib.rs, the dialect branch and enqueue_prepared in crates/serve/src/http.rs, then replay the fixture in crates/serve/tests/pure.rs. The Metal change only updates the existing prefix checkpoint comment.

### Technical details

The native candidate is based on `0e1fd35ade61d0446b2851d993cd7cedf1ee51b6`, isolated from the candidate CUDA dependency fix.

## Step 2: Measure prompt semantics and channel routing in four release processes

I verified both APIs with buffered and streamed replies. The arithmetic duplicate went away on the MoE checkpoint. The dense checkpoint still used all 64 low-effort tokens on reasoning. The revised handler put its unfinished text in the expected channel.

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

**Assistant interpretation** — Check whether the original user-visible anomaly predates the rebase and whether the new API inherits it.

**Inferred user intent** — Trust the returned answers and status when reporting speed.

### What I did

I compared merge50 with chat51, using the saved request messages for arithmetic, raw JSON, bounded reasoning and one-token truncation. The reducer checks the wire hashes across builds and compares the two transports separately. Recorded C03 and wrote the chapter.

### Why

Buffered and streamed equality alone is compatible with both responses containing the same stray marker. I added distinct correctness and marker checks.

### What worked

The arithmetic case on Qwen3.6 returned a single 408 in three tokens. Both corrected JSON responses parse to the requested object. All 24 pairs agreed on transport and termination.

### What didn't work

The old control emitted fenced JSON on Qwen3.5. A low-effort dense answer still had no visible text at a cap of 64. It now reports the generated reasoning separately. The experiment did not attempt to force an answer inside a small budget.

### What I learned

The prompt token count did not change after correcting its bytes. A host test of the complete vector detected the defect. A length check would have missed it.

### What was tricky to build

To separate a renderer error from inference instability I disabled programmatic dependent launch in both arms, as in GB10-052. I preserved the two leading newlines in the MoE low-effort answer.

### What warrants a second pair of eyes

Review the exact disabled suffix, the first generated token logic and the Qwen4-only tool IDs. Verify that in-prose control strings remain content.

### What should be done in the future

Include these marker and answer checks in the integrated smoke test. Run the multiround input again because a prompt change can affect prefix reuse.

### Code review instructions

Read `82f1cf0` in the serving crate, then compare `02-summary.txt` with the raw response items. The independent tests on Qwen4 and Flint are in the same Rust target.

### Technical details

21:54:26–21:55:53 UTC, single GB10, temperature zero, one slot, context 8,192. Two families × two binaries × six endpoint cases × two transports = 48 requests.

## Step 3: Publish the Qwen prompt and HTTP channel study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen prompt and HTTP channel investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

Published the checkpoint templates, the parser state transitions, both API requests and the release results. Verified the diagram and evidence links.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-051 - How a Qwen prompt changes the answer and the HTTP reasoning channel.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `451a2507146de79214f7784d301ea7b6d6ed6809` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The dense reasoning request exhausted 64 tokens. The response contains 208 reasoning characters and no completed visible answer.

### What I learned

The prompt length did not detect the newline discrepancy. Compare actual input IDs and output semantics.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the difference between the renderer and the response channel. Control pairs agree on transport even in failing cases.

### What should be done in the future

Preserve these protocol cases on the integrated server and rerun the multiround prefix check.

### Code review instructions

Start with `analysis/01-how-prompt-boundaries-determine-qwen3-reasoning-and-answer-channels.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 451a25071`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
