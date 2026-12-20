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

## Step 3: Implement a projected sampling rule and compare against ordinary generation

I tested the archived min-p discrepancy again after routing deterministic FP32 verification through the same draw as ordinary generation. I then implemented the programmable target and qualified the first token, verification rows and ordinary steps on the Spark.

### Prompt Context

**User prompt (verbatim)**

> implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket, wri write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and test DC-007, commit the change and publish a technical report.

**Inferred user intent** — Make live inference programmable with measured, reviewable behavior.

**Commit (code)** — b202fed

### What I did

Added pure edit operations and compile tests. Built the FP32 target API and a dedicated specialization of the existing CUDA sampler. Added stable mapped plan storage, a distinct graph key, and positional seeds. Preserved HTTP parameters until program admission.

### Why

A speculative row has a hypothetical previous token. Reading that token directly from the verification block permits previous-token penalties without advancing any persistent map. One accepted draw determines both equality and the correction.

### What worked

The filter probe reported `excluded=0` for 100,000 draws. Twelve filtered model tests, seven runtime checks, JS tests and the HTTP sample parser test passed. On bling three suites each passed 192 forced cases with 88 partial first rounds. All 24 draft versus ordinary length comparisons matched.

### What didn't work

The initial square fixture produced `67c4221caab43061` at incoming temperature zero and `04efeb01b4118115` at 0.8 despite replacing temperature in both cases. `sample_of` dropped the greedy request seed. Delaying that filter through enqueue restored the second hash in both modes. The updated driver asserts this equality.

### What I learned

A parameter transform can turn a greedy request into a stochastic request. Head selection and seed retention must follow the effective contract. A mask that breaks draft agreement can make speculation slower than plain execution.

### What was tricky to build

The score edit happens before argmax and the square operation follows top-p. Applying an exponent to all logits earlier would change membership. Reused the existing kernel body as a template to keep native callers on their own specialization.

### What warrants a second pair of eyes

Review mapped buffer lifetime between synchronized launches and input validation at the program boundary. `sample_end.sampled` identifies use of the sampling head, including a program that ultimately chooses the argmax.

### What should be done in the future

Longer history needs explicit prefix projection. Qualify FP16 and multiple slots separately. Compare costs with balanced prompt order and fixed GPU contention.

### Code review instructions

Read `program_sample.rs`, `sample.rs`, `prepare_sample_rows`, `launch_sampled_head` and `sample_rows_f32`. Run `cargo test --locked --offline -p model --no-default-features --lib sample` and `scripts/live7.py` with compiled fixtures on a private operator socket. Run DC-001's checker on each `qual7*.log`.

### Technical details

The three-run greedy mask median was 1434.16 ms with drafts and 1051.16 ms plain. The CPU and CUDA candidate limits differ. The Spark comparison always uses the same backend and sampling rule on both sides.
