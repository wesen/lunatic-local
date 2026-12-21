---
Title: Diary
Ticket: DC-025
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigation and publication history for DC-025."
LastUpdated: 2026-12-20T18:53:57.578414387-05:00
WhatFor: "Trace the evidence and open work behind the guide."
WhenToUse: "Use before running a new performance panel or attributing a throughput change."
---

# Diary

## Step 1. Separate workload effects from an optimization

I followed the fitted width comparison from the DC-011 collector into the archived evaluation, then compared its clock and prompt controls with the newer score-map experiment. The deliverable is an implementation guide and a ticket-local, reproducible experiment. The engineering tasks remain open.

### Prompt Context

**User prompt (verbatim)**

> alright create all 5 tickets and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each)

**Follow-up (verbatim)**

> so what are the "real" benchmarks?

**Assistant interpretation** — Write and deliver the guide for DC-025 as one of five related research tickets.

**Inferred user intent** — Give a new contributor a technically grounded starting point for the next stage of programmable inference.

### What I did

- Created the ticket, guide, tasks and diary under the repository's explicit `ttmp` root. Inspected source revision `5179ac4`.
- Read `ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/paired.py` and `tools/decoding-compiler/capture.py` with the other sources linked in the guide.
- Ran `python3 ttmp/2026/12/20/DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/scripts/01-clock-comparison.py`. The output in `scripts/02-results.txt` was reproduced byte for byte during review.
- Recorded comprehension and technical issues in `various/01-guide-review.txt` before revising the complete draft.

### Why

A difference in timing scope or cache priming can exceed the effect attributed to a compiler. Keep mixed, counting and interactive workloads separate.

### What worked

The same stock runs yield 110.872 pooled HTTP tokens/s and 120.392 when individual rates are averaged. The DC-024 scale panel matched 144 out of 144 draft candidates per arm. The later breakdown gives 168.22 stock and 171.17 fitted for the single coding prompt across both orders. The historical protocol tests passed all five cases. The archived reducer reproduced the 60.62 ordinary and 115.584 fitted pooled rates.

### What didn't work

No execution failures in the final ticket experiment. The paired.py client uses a private program socket. The Relay SDK is a different transport. Record both labels explicitly.

### What I learned

The earlier pilot and the held-out study used different binaries. The same workload also yields different rates when pooling time or averaging request rates.

### What was tricky to build

The 13 first turns were each repeated. They are not 26 unrelated workload samples. I retained paired order and added a separate cold and follow-up coding trial to the design.

### What warrants a second pair of eyes

Check that the proposed revision join does not include build identity as a matched dimension and that divergent completions stay visible.

### What should be done in the future

Freeze model and tokenizer identities, prompt sets, binaries, schedules and cache protocol. The remaining steps are listed in `tasks.md`.

### Code review instructions

Start with the worked example in [the guide](../design-doc/01-measuring-qwen4-throughput-on-comparable-workloads.md). Inspect [the probe](../scripts/01-clock-comparison.py) and compare the saved output. An existing baseline check is `python3 -B ttmp/2026/12/19/DC-011*/scripts/test_paired.py`.

### Technical details

Start here before interpreting any subsequent performance claim. The source references in the design are relative to the repository root. All measurements in this checkpoint are local reductions, simulations or existing host tests. No production binary or service was changed.

## Step 2. Deliver the intern guide

Published the reviewed design as its own PDF. Only the investigation and publication tasks are complete.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Deliver a separate document for each ticket.

**Inferred user intent** — Make the design available for offline reading and annotation.

### Evidence and commits

The DC-025 guide was checked against source revision `5179ac4`. I ran `remarquee upload bundle` on the single guide with a two-level table of contents and non-interactive delivery. The command returned success.

```text
OK: uploaded DC-025 Qwen4 performance baselines.pdf -> /ai/2026/12/20/DC-025
```

### Noteworthy decisions or failures

The upload confirms delivery to the reMarkable cloud. Device synchronization was not checked. The guide contains the references and measured example needed to read it independently of the ticket.

### Remaining requirements and next action

Freeze model and tokenizer identities, prompt sets, binaries, schedules and cache protocol.
