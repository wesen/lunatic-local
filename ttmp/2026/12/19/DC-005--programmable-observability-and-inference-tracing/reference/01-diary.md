---
Title: Diary
Ticket: DC-005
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
LastUpdated: 2026-12-19T20:53:51.511806832-05:00
WhatFor: ""
WhenToUse: ""
---

# DC-005 engineering diary

## Step 1: Distinguish physical work from delivery

I reconciled two uses of the word delivered in the benchmark. The runner counts calls to the sink, while the policy panel can subtract the terminal stop ID. The proposed measurement schema separates those observations.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets with docmgr and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
> (for each ticket)

**Assistant interpretation** — Create an intern guide, implementation tasks and a separate reMarkable document for this ticket.

**Inferred user intent** — Enable a new contributor to investigate, implement and test a programmable inference engine from the existing checkout.

### What I did

Inspected RoundTrace construction, the panel stop test, prune_gone and drain_generation_queue. Replayed compiled.log with the ticket's Python exercise.

### Why

A single counter would combine target work, application delivery and transport behavior. Maps can preserve exact totals even if the watcher discards events.

### What worked

Of 303 recorded rounds, 161 produced more than the callback received. The sum of differences was 883. Of 192 injected first blocks, 88 had a partial result.

### What didn't work

`docmgr status --summary-only` initially reported `root=/home/manuel/code/others/llms/pi/mariozechner/pi-agent-core/ttmp`. I supplied this checkout's absolute root for each operation. The first doctor checks reported `Unknown vocabulary value for Topics` with the inherited vocabulary. I used its existing architecture and intern-guide topics without modifying the other repository.

### What I learned

A six-callback stop after fifteen produced IDs contributes nine to the difference counter and one to the partial-round count.

### What was tricky to build

The next draft may be computed during the preceding verification launch. The producer and potential consumer need different identifiers. A slow reader must not delay either.

### What warrants a second pair of eyes

Check cancellation ownership and whether device timing fields are actually available without extra synchronization.

### What should be done in the future

Start with [the first implementation task](../tasks.md). No runtime changes were made during this investigation.

### Code review instructions

Review the [guide](../design-doc/01-measuring-inference-with-attachable-probes.md) against `0a3d1c4`. Run this exercise from the repository root.

```sh
python3 ttmp/2026/12/19/DC-005--programmable-observability-and-inference-tracing/scripts/01-audit-rounds.py
```

### Technical details

The exercise reports no token IDs. The measured counts describe the archived qualification set, which deliberately forces early stops.

## Step 2: Validate the handoff and publish the guide

The exercise and document checks passed. The cloud accepted a separate PDF with a table of contents for this ticket. Physical device sync was not measured.

### Prompt Context

See Step 1. This checkpoint covers publication of the design and keeps implementation open.

### Evidence and commits

- From the repository root, `docmgr doctor --root ./ttmp --ticket DC-005 --stale-after 30` passed with an explicit local root.
- File references and relative links resolved. Markdown code blocks and task counts passed the ticket audit.
- `OK: uploaded DC-005 Measuring inference with attachable probes.pdf -> /ai/2026/12/19/DC-005`

### Noteworthy decisions or failures

The sandbox denied the initial Git index write with `index.lock': Read-only file system`. The approved staging command used the same five ticket directories. No runtime code was staged.

### Remaining requirements and next action

Use [the task list](../tasks.md) to start the implementation. Keep these checks separate from future live device qualification.

## Step 3: Trace one request across queue and device boundaries

I pinned the program set at enqueue, added the runner observations and exposed bounded event drains. The archived example and a fresh request now distinguish produced predictions from callbacks.

### Prompt Context

**User prompt (verbatim)**

> implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket, wri write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and test DC-005, commit the change and publish a technical report.

**Inferred user intent** — Make live inference programmable with measured, reviewable behavior.

**Commit (code)** — 0fdda54

### What I did

Extended schema.json, the CTK source compiler and the Rust runtime. Added request ownership in http.rs and serve/src/lib.rs, then prefill, draft, verification and sample events in generate_inner.

### Why

The queue knows successful channel sends. The runner sees callback attempts and physical progress. A bounded per-revision FIFO avoids requiring a watcher for counting.

### What worked

Five Rust tests and the Node checks passed. `cargo check --locked --offline -p serve --no-default-features` passed. Archived acceptance recovered 161 partial events and 883 uncalled IDs. The live script checked request identity at one and 64 tokens.

### What didn't work

Running `node tools/decoding-compiler/programs.mjs tools/decoding-compiler/programs/acceptance.ts` failed with `TkError: verify-ssa: program: 4 problems` because `arg` has a structural meaning in CTK. Renamed the operation eventValue and kept SSA validation.

### What I learned

The short request produced a single prefill sample. The longer one generated 66 output events for 64 sent IDs, plus the unused next draft.

### What was tricky to build

Delivery into the service channel can fail. I moved its count after successful send. The bounded drain hands records to serialization after releasing the lock.

### What warrants a second pair of eyes

Multi-slot and multimodal branches have no single-slot completion record. Expert dispatch requires the DC-008 producer.

### What should be done in the future

Add role-specific action results and retain the distinction between candidate observation and applied decisions.

### Code review instructions

Read scripts/live5.py and spark.log. Compile programs used by the test as dc-NAME.json beside the CLI. Run with private/operator5.sock on the isolated port.

### Technical details

Spark cached 64-token tests in forward then reverse order. Detached 503.12/499.87 ms, width counts 502.95/501.55, emitting 514.10/502.66. The reader drained between requests. The pressure test selected 303, queued 256 and dropped 47.
