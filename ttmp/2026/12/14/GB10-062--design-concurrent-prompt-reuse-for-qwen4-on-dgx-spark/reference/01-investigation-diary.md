---
Title: Investigation diary
Ticket: GB10-062
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Follow the investigation, proposed policy experiment and reading review."
LastUpdated: 2026-12-14T20:39:48.061162509-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Check the existing state transitions and quantify a missed opportunity

I traced a native Qwen4 request from the HTTP handler through the batch scheduler and into CUDA. A new reader needs to understand three different lengths before reading the code. The common token count, the saved position and the current decode position can all differ. I wrote a small experiment to show why each number matters.

### Prompt Context

**User prompts (verbatim)**

> can we do concurrent prompt reuse? how would that work?

> Ok, create a new docmgr ticket amd Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
> be very detailed, and reread the document using a pi deepseek agent (I think there's a playbook or a skill, maybe in ~/code/wesen/go-go-golems/go-go-parc/Research/playbooks)

> nah it should check the draft ot make sure it's understandable by a new intern new to the project, and that things are properly defined first, in pedagogical order

> ask them to do a full review really, of all the things they would like to know and all that. then after that first draft, allow them repository access and find out where they can look to answer questions

**Assistant interpretation** — Deliver a design guide with a fully independent first reading and a subsequent source-assisted review. Leave implementation and deployment for their own tickets.

**Inferred user intent** — Give a new team member the prerequisites, reasoning, evidence and concrete starting points to build the feature.

### What I did

Created GB10-062, inspected the runner and service at f5cb7a4 and compared a local lookup with access to another slot's saved state. The Python 3.11.3 probe loaded pathlib and found the HTTP source. I read the Pi handbook and the provider instructions under Research/playbooks.

### Why

The last saved chunk may already include private suffix tokens. An earlier checkpoint is useful only when the forward pass still has the right state.

### What worked

The model in scripts/01-checkpoints.py confirmed 40,848 first-wave rows at chunk 4,096 and 34,704 at 2,048 for the proposed policy. All 24 orders agreed on these first-wave totals.

### What didn't work

`pi --no-extensions --list-models deepseek` hit `EROFS: read-only file system, mkdir '/home/manuel/.pi/agent/trust.json.lock'`. Running outside the filesystem sandbox with explicit extension `-e /home/manuel/.pi/agent/npm/node_modules/@lunaroute/pi-extension` registered lunaroute/deepseek-4.1-flash. The basic two-checkpoint scheme also saved zero first-wave rows on this workload.

### What I learned

A cache descriptor is useful only while its referenced rows still belong to the same history. Identity alone cannot prove availability.

### What was tricky to build

Multi-slot generation takes a separate code path. It resets each destination before prompt lookup and the isolated greedy path can reset all draft rings.

### What warrants a second pair of eyes

Review the exact replay hidden row, destination ownership, the incomplete index pool and how the first visible token obtains its usage count.

### What should be done in the future

Use the no-tools first reading to identify reader questions, then allow read-only lookup and reconcile actual code before rendering.

### Code review instructions

Start at enqueue_prepared, drain_generation_queue and Qwen4Cuda::prefill_ragged_slots. Run `python3 scripts/01-checkpoints.py` from the ticket.

### Technical details

Checkpoint selection operates on synthetic byte values representing token IDs. No timing, device buffers, edits to the runtime or production requests are involved.
