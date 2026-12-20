---
Title: Diary
Ticket: DC-007
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigation and delivery history for the implementation guide."
LastUpdated: 2026-12-19T20:54:45.758853082-05:00
WhatFor: ""
WhenToUse: ""
---

# DC-007 engineering diary

## Step 1: Reproduce a target-law discrepancy before defining the sampler interface

I used the existing helper and the ordinary sampler on identical scores. Their distributions diverged at the relative probability filter. The guide separates the historical CPU discrepancy from proposed CUDA work.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets with docmgr and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
> (for each ticket)

**Assistant interpretation** — Create an intern guide, implementation tasks and a separate reMarkable document for this ticket.

**Inferred user intent** — Enable a new contributor to investigate, implement and test a programmable inference engine from the existing checkout.

### What I did

Read sample.rs, sampling_row, prefill_first, launch_sampled_head, ink2_sample_rows_f32 and q4_df2_accept_advance. Built and ran the ticket's Rust exercise.

### Why

Matching a new sampler against native output would reject intentional changes. The correct baseline for speculation uses the same declared sampling rule.

### What worked

The Rust fixture printed ids=[0] p=[1.0] excluded=26806 in 100,000 draws with seed 42. cargo build --locked -p model --no-default-features completed with warnings.

### What didn't work

`docmgr status --summary-only` initially reported `root=/home/manuel/code/others/llms/pi/mariozechner/pi-agent-core/ttmp`. I supplied this checkout's absolute root for each operation. The first doctor checks reported `Unknown vocabulary value for Topics` with the inherited vocabulary. I used its existing architecture and intern-guide topics without modifying the other repository.

### What I learned

The CPU candidate limit and CUDA selection implementation differ. A shared configuration alone cannot guarantee identical distributions.

### What was tricky to build

Tentative rows use projected history. After the first mismatch, a rejected suffix may not update repetition state or consume future random input.

### What warrants a second pair of eyes

Check the greedy fast path, the first draw, correction at each draft position and the exact branch state of PR 108 before implementing.

### What should be done in the future

Start with [the first implementation task](../tasks.md). No runtime changes were made during this investigation.

### Code review instructions

Review the [guide](../design-doc/01-defining-a-target-distribution-and-sampling-it-consistently.md) against `0a3d1c4`. Run this exercise from the repository root.

```sh
cargo build --locked -p model --no-default-features
lib=$(find target/debug/deps -name 'libhalf-*.rlib' \
      -print -quit)
rustc --edition=2024 --crate-name filter_probe \
  -L dependency=target/debug/deps --extern half="$lib" \
  ttmp/2026/12/19/DC-007*/scripts/01-filter.rs \
  -o /tmp/dc007-filter-probe
/tmp/dc007-filter-probe
```

### Technical details

The exercise uses logits zero and minus one, temperature one, top-k two, top-p one and min-p one half. It imports the actual checkout sampler.

## Step 2: Validate the handoff and publish the guide

The exercise and document checks passed. The cloud accepted a separate PDF with a table of contents for this ticket. Physical device sync was not measured.

### Prompt Context

See Step 1. This checkpoint covers publication of the design and keeps implementation open.

### Evidence and commits

- From the repository root, `docmgr doctor --root ./ttmp --ticket DC-007 --stale-after 30` passed with an explicit local root.
- File references and relative links resolved. Markdown code blocks and task counts passed the ticket audit.
- `OK: uploaded DC-007 Defining a target distribution and sampling it consistently.pdf -> /ai/2026/12/19/DC-007`

### Noteworthy decisions or failures

The sandbox denied the initial Git index write with `index.lock': Read-only file system`. The approved staging command used the same five ticket directories. No runtime code was staged.

### Remaining requirements and next action

Use [the task list](../tasks.md) to start the implementation. Keep these checks separate from future live device qualification.
