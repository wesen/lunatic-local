---
Title: Diary
Ticket: DC-017
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/inference-programs/examples/resident.rs
      Note: Invocation cost experiment
    - Path: repo://crates/inference-programs/src/catalog.rs
      Note: Catalog and isolation tests
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Verifier and request lifetimes
    - Path: repo://ttmp/2026/12/20/DC-017--resident-programs-and-versioned-inference-modes/various/resident.txt
      Note: Release samples
ExternalSources: []
Summary: Keep verified inference handlers resident and bind immutable mode revisions to private request state.
LastUpdated: 2026-12-20T11:02:39.143998588-05:00
WhatFor: Implementation, training and independent review of DC-017
WhenToUse: Before editing or validating this part of programmable inference
---

## Step 1: Define the implementation boundary and deliver the guide

Keep verified inference handlers resident and bind immutable mode revisions to private request state. I created the ticket, linked its source files, and uploaded its intern guide before implementation.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets, Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each ticket).
>
> Then mplement the tickets, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket is finished,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and measure DC-017, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — Design checkpoint against `d5e4754`

### What I did

Traced request snapshotting and program retirement. Compared a registry per prepared policy to repeated global attach.

### Why

Global statistics combine independent sessions. Fresh frames alone cannot separate their output streams.

### What worked

The local release probe found alternating prepared snapshots below one microsecond in those trials.

### What didn't work

Attaching again incurred verification overhead and still shared a drain across callers.

### What I learned

A versioned collection can pin immutable instructions and allocate private statistics for each call.

### What was tricky to build

Selector ownership must include global hooks present at admission.

### What warrants a second pair of eyes

Check program removal while a mode and a queued call each retain its revision.

### What should be done in the future

Implement the listed tasks, run the acceptance experiments and publish the measured results.

### Code review instructions

Start with `ttmp/2026/12/20/DC-017--resident-programs-and-versioned-inference-modes/design-doc/01-implementation-guide-for-resident-programs-and-versioned-inference-modes.md` and follow the linked files. Compare the guide to baseline `d5e4754`.

### Technical details

Ran `docmgr` against the repository ttmp root. `remarquee upload bundle` confirmed `OK: uploaded` under `/ai/2026/12/20/DC-017`.

## Step 2: Pin programs and separate invocation accounting

I introduced a resident catalog and a timed executable. I checked the new path with existing operator, activation and application tests as well as private concurrent outputs.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Implement and measure DC-017, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — 7a3090f

### What I did

Extracted `Registry::compile` and `Program::compatible`. Shared immutable handler storage via `Arc<[File]>`. Implemented program registration, ordered mode publication, revision lookup, removal and inline binding. Moved the drain to an instance retained by the streaming task.

### Why

A registry snapshot already creates independent frames. Keeping the same stats object across clients would still expose their events to one another.

### What worked

The full offline suite passed 26 tests. Both alternate runs chose width eight exactly 50,000 times. Host binding plus one decision cost 1,308.3 and 1,315.1 ns against 3,789.6 and 3,882.6 ns inline.

### What didn't work

The initial compile caught private visibility across the parent module. The overflow test then compared an f64 event to an integer JSON literal. Narrowed the helper visibility to the parent and corrected the assertion.

### What I learned

A histogram competes with counters for one bucket budget per program. In the pressure case one event was lost and three updates were dropped, independently.

### What was tricky to build

A register can be reused across instructions. Validate the reaching constant for a counter and reject a jump bypassing that initialization, while allowing later reassignment.

### What warrants a second pair of eyes

Review code sharing with `Arc::ptr_eq`, ability to retire programs after a mode is deleted, and the new aggregate projection checks.

### What should be done in the future

Integrate the caller's authorization, permit and lifetime with the generation queue in DC-018.

### Code review instructions

Read `catalog.rs` tests in reverse, then trace `bind`, `Output::drain` and `Output::results`. Compare `examples/resident.rs` with `various/resident.txt`.

### Technical details

Ran `cargo +1.90.0 test --offline --locked -p inference-programs` and `cargo +1.90.0 run --offline --release --locked -p inference-programs --example resident -- 100000`. The experiment omits CUDA, transport and model computation.

### Project report publication

I rendered the report diagram with Mermaid, checked the staged note and pushed only the new report in go-go-parc commit `850b74e`. The remote main branch matched that commit. The report is stored at `Projects/2026/12/20/PROJECT REPORT - DC-017 - Keeping inference programs resident across requests.md`.
