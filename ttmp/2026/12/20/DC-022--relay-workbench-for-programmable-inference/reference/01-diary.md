---
Title: Diary
Ticket: DC-022
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Edit and reload inference modes while running a scoped coding agent on Qwen4."
LastUpdated: 2026-12-20T13:58:31.50925671-05:00
WhatFor: "Design, implementation and verification of the local Relay workbench"
WhenToUse: "When extending the editor, coding tools, engine integration or inspector"
---

## Step 1: Trace the two applications and deliver the guide

I followed Relay's chat reducer and Lunatic's Qwen4 stream to identify what the workbench can reuse. I opened DC-022, wrote the implementation guide and delivered it before starting the feature.

### Prompt Context

**User prompt (verbatim)**

> Ok, use as much of the relay codebase as is relevant.
>
> And yes in a second step we'll add self-editing, but not yet.
>
> Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
> Then implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> Take screenshots as needed for the diary and the ultimate report.
>
> Once done,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-022, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — Design at `64fd0d0`

### What I did

Inspected `apps/relay/js/core.js`, `chat.js`, `views.js`, the native Qwen prompt renderer and the versioned catalog. Wrote five acceptance tasks and related the serving and compiler sources.

### Why

The user wants the same coding environment while keeping policy authorship outside the assistant. The design places two separate directories under different permissions.

### What worked

`node --test apps/relay/test/core.test.js` passed. A direct Node import returned one insertion and one deletion for a single line change. The existing source compiler changed only AdaptiveSpeculation on a threshold edit. Both guide JSON examples parsed.

### What didn't work

`bwrap --unshare-all --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 --dev /dev --proc /proc --clearenv -- /bin/echo probe` first reported `bwrap: loopback: Failed to create NETLINK_ROUTE socket: Operation not permitted`. The same isolated probe with approval outside the workspace sandbox printed `probe`. `pnpm view react version --offline` reported `ENOTCACHED`, so I started a scoped install with pnpm.

### What I learned

An invocation pin lasts for only one upstream call. A workbench has to hold the selection across the entire tool loop, including a human decision.

### What was tricky to build

Slop owns the provider and workspace API in Relay. The reducer has no DOM dependency, making direct reuse possible while moving project operations to the local service.

### What warrants a second pair of eyes

Review the separation of project paths from source files and the terminal state of suspended tool calls.

### What should be done in the future

Extend the native stream and exercise a real tool history before final browser testing.

### Code review instructions

Read the linked design document, especially its worked example of versions nine, thirteen and seventeen. Compare with baseline `64fd0d0`.

### Technical details

`remarquee upload bundle` confirmed `OK: uploaded DC-022 Relay workbench for programmable inference.pdf -> /ai/2026/12/20/DC-022`. The source was reviewed for project location, historical revision semantics and tool message structure.
