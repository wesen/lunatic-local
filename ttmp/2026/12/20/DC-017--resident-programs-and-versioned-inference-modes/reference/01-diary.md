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
RelatedFiles: []
ExternalSources: []
Summary: "Keep verified inference handlers resident and bind immutable mode revisions to private request state."
LastUpdated: 2026-12-20T11:02:39.143998588-05:00
WhatFor: "Implementation, training and independent review of DC-017"
WhenToUse: "Before editing or validating this part of programmable inference"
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
