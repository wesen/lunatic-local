---
Title: Diary
Ticket: DC-004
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
LastUpdated: 2026-12-19T20:52:36.349605176-05:00
WhatFor: ""
WhenToUse: ""
---

# DC-004 engineering diary

## Step 1: Admit a live observer without rebuilding the server

A change of controller raised a more basic question. How should an observer receive an event in production when only the benchmark currently supplies a study? I traced that split and described a request-owned program revision.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets with docmgr and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
> (for each ticket)

**Assistant interpretation** — Create an intern guide, implementation tasks and a separate reMarkable document for this ticket.

**Inferred user intent** — Enable a new contributor to investigate, implement and test a programmable inference engine from the existing checkout.

### What I did

Compared chat_stream_with_prediction and study_rounds at their calls to generate_inner. Used tk.ir and tk.std.verifySSA in the ticket's Node exercise.

### Why

A hard-coded Rust counter would answer a single question. Replacing the question while the model stays loaded needs a runtime-owned attachment.

### What worked

The CTK exercise counted widths 1, 2, 3, 4, 8, 12 and 16 as 10, 10, 42, 20, 93, 46 and 82. A separate Rust socket-pair and Arc ownership probe printed held=1 next=2.

### What didn't work

`docmgr status --summary-only` initially reported `root=/home/manuel/code/others/llms/pi/mariozechner/pi-agent-core/ttmp`. I supplied this checkout's absolute root for each operation. The first doctor checks reported `Unknown vocabulary value for Topics` with the inherited vocabulary. I used its existing architecture and intern-guide topics without modifying the other repository. The local parser probe with `node -e 'console.log(require.resolve("typescript"))'` would require a project dependency. The guarded lookup returned `MODULE_NOT_FOUND`. The guide specifies the new dependency.

### What I learned

A controller's requested widths understate the domain of the actual measurement.

### What was tricky to build

The loader must validate artifact sizes and effects even when the authoring tool has already checked a source file. A request pins a revision so a replacement does not split its counters across generations.

### What warrants a second pair of eyes

Review the field permission table, maximum work per helper and lifetime of old maps.

### What should be done in the future

Start with [the first implementation task](../tasks.md). No runtime changes were made during this investigation.

### Code review instructions

Review the [guide](../design-doc/01-loading-verified-inference-programs-in-a-running-server.md) against `0a3d1c4`. Run this exercise from the repository root.

```sh
node ttmp/2026/12/19/DC-004--inference-program-language-compiler-and-runtime/scripts/01-count-widths.mjs
```

### Technical details

The proposed execution representation is a portable instruction array. Node v24.18.0 imported the existing toolkit. A separate TypeScript 5.9.3 parser recognized a call and arrow function without diagnostics.

## Step 2: Validate the handoff and publish the guide

The exercise and document checks passed. The cloud accepted a separate PDF with a table of contents for this ticket. Physical device sync was not measured.

### Prompt Context

See Step 1. This checkpoint covers publication of the design and keeps implementation open.

### Evidence and commits

- From the repository root, `docmgr doctor --root ./ttmp --ticket DC-004 --stale-after 30` passed with an explicit local root.
- File references and relative links resolved. Markdown code blocks and task counts passed the ticket audit.
- `OK: uploaded DC-004 Loading verified inference programs in a running server.pdf -> /ai/2026/12/19/DC-004`

### Noteworthy decisions or failures

The sandbox denied the initial Git index write with `index.lock': Read-only file system`. The approved staging command used the same five ticket directories. No runtime code was staged.

### Remaining requirements and next action

Use [the task list](../tasks.md) to start the implementation. Keep these checks separate from future live device qualification.

## Step 3: Compile and attach a live counter

The single-slot runner now supplies a scalar view at the same point as the benchmark. I kept authoring in Node and execution in an independently checked Rust crate. Replacing the program on a live Spark server gave a directly observable difference without loading the model again.

### Prompt Context

**User prompt (verbatim)**

> implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket, wri write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and test DC-004, commit the change and publish a technical report.

**Inferred user intent** — Make live inference programmable with measured, reviewable behavior.

**Commit (code)** — 10a7d19

### What I did

Added `programs.mjs`, shared schema, checked instructions, a registry, local socket and CLI. Wired the observer after the callback loop. Added an archived replay binary, loader tests and `scripts/live4.py`.

### Why

Fixed Rust policies required a rebuild. A forward-only interpreter lets the server reject untrusted programs independently of the parser. A registry snapshot distinguishes old from incoming requests.

### What worked

`node tools/decoding-compiler/programs.test.mjs` and three registry tests passed. The example replay saw all 303 events. On bling a 64-token request fired 18 times, five at four and thirteen at eight. Replacing it with the stateful first-round program gave one increment over 18 calls. See `scripts/spark.log`.

### What didn't work

`npm install --offline --ignore-scripts --no-audit --no-fund --save-exact typescript@5.9.3` returned `ENOTCACHED`. Installed 5.9.3 with approved registry access. Bare `cargo --version` over SSH returned `cargo: command not found`. Used /home/manuel/.cargo/bin/cargo. The HF directory still gives `Error: No such device (os error 19)` with info. Checked available memory and used the known working server shape.

### What I learned

The seven executed width buckets contain 62 irregular spans. The two warm observations per condition are useful smoke tests only.

### What was tricky to build

An upload can bypass CTK. The independent verifier merges register definitions at each branch destination. Revision owners survive detach without exposing a mutable registry lock to the execution loop.

### What warrants a second pair of eyes

Inspect the budget and same-owner socket assumptions. Review scope of activation at generation entry.

### What should be done in the future

Add delivery events, event loss and attachable histograms in DC-005.

### Code review instructions

Run `cargo test --locked -p inference-programs` and the replay recipe in `tools/decoding-compiler/PROGRAMS.md`. For live replay, compile widths.ts and first.ts as dc-widths.json and dc-first.json beside the CLI. Use loopback 18764 and private/operator4.sock.

### Technical details

GB10, single slot, FP8 cache, context 4096, chunk 512, Qwen4 with DFlash2. The original inference service was left running. Off and attached medians were 525.565 and 493.645 ms respectively. These runs do not isolate overhead.
