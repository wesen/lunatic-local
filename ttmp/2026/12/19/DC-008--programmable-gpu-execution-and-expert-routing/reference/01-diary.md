---
Title: Diary
Ticket: DC-008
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
LastUpdated: 2026-12-19T20:55:12.95407466-05:00
WhatFor: ""
WhenToUse: ""
---

# DC-008 engineering diary

## Step 1: Validate grouped expert work and identify safe observation sites

I traced both the fused and split routing paths. The distinction matters because a program that changes an expert ID after packing leaves dependent arrays inconsistent.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets with docmgr and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
> (for each ticket)

**Assistant interpretation** — Create an intern guide, implementation tasks and a separate reMarkable document for this ticket.

**Inferred user intent** — Enable a new contributor to investigate, implement and test a programmable inference engine from the existing checkout.

### What I did

Read launch_moe_and_shexp, Ink2MoePrepFusedArgs, ink2_moe_prep_fused and the device event API. Recomputed the historical GB10-028 counters.

### Why

An observer can run after packing. A routing transformation must precede selection and rebuild all dependent representations.

### What worked

The archived data contain 566 blocks. At width 16 the two measures differed in 5,071 of 8,600 layer records, adding 8,838 groups. Widths four and eight had no differences.

### What didn't work

`docmgr status --summary-only` initially reported `root=/home/manuel/code/others/llms/pi/mariozechner/pi-agent-core/ttmp`. I supplied this checkout's absolute root for each operation. The first doctor checks reported `Unknown vocabulary value for Topics` with the inherited vocabulary. I used its existing architecture and intern-guide topics without modifying the other repository.

### What I learned

Group rounding must occur per layer and per block. The estimated group count alone does not establish elapsed time.

### What was tricky to build

A captured graph can outlive the registry attachment. The design retains buffers through the final copy and retires captures before freeing their addresses.

### What warrants a second pair of eyes

Check the single-row descriptor specialization, storage for offsets and descriptors, graph invalidation and prompt state identity.

### What should be done in the future

Start with [the first implementation task](../tasks.md). No runtime changes were made during this investigation.

### Code review instructions

Review the [guide](../design-doc/01-observing-and-changing-expert-routing-on-dgx-spark.md) against `0a3d1c4`. Run this exercise from the repository root.

```sh
python3 ttmp/2026/12/19/DC-008--programmable-gpu-execution-and-expert-routing/scripts/01-route-groups.py
```

### Technical details

The Python probe reads 129 little-endian words per record and checks the recorded group count against the valid IDs for every layer. It reads Git objects at 46f3d82.

## Step 2: Validate the handoff and publish the guide

The exercise and document checks passed. The cloud accepted a separate PDF with a table of contents for this ticket. Physical device sync was not measured.

### Prompt Context

See Step 1. This checkpoint covers publication of the design and keeps implementation open.

### Evidence and commits

- From the repository root, `docmgr doctor --root ./ttmp --ticket DC-008 --stale-after 30` passed with an explicit local root.
- File references and relative links resolved. Markdown code blocks and task counts passed the ticket audit.
- `OK: uploaded DC-008 Observing and changing expert routing on DGX Spark.pdf -> /ai/2026/12/19/DC-008`

### Noteworthy decisions or failures

The sandbox denied the initial Git index write with `index.lock': Read-only file system`. The approved staging command used the same five ticket directories. No runtime code was staged.

### Remaining requirements and next action

Use [the task list](../tasks.md) to start the implementation. Keep these checks separate from future live device qualification.

## Step 3: Observe native expert dispatch and apply a ranking bias on bling

The earlier work predicted grouped expert cost from draft tokens. I added a direct measurement after each Qwen4 target router and a pure program that can adjust its ranking. I tested graph replay and direct launches using two isolated server lifetimes.

### Prompt Context

**User prompt (verbatim)**

> implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket, wri write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and test DC-008, commit the change and publish a technical report.

**Inferred user intent** — Make live inference programmable with measured, reviewable behavior.

**Commit (code)** — 03db0ed

### What I did

- Reused the native bias pointers in the fused and split launch arguments. Added a trusted counting kernel and its matching Rust argument structure.
- Added per-request device totals, a pinned destination, one asynchronous copy followed by a stream wait at completion and bounded publication through the existing event mechanism.
- Added `before_route`, revision-scoped prefix invalidation and recapture on buffer presence changes. Tested revision pinning and invalid expert IDs in Rust.
- Saved graph and direct runs plus a cross-run comparator in `scripts`.

### Why

A post-selection ID rewrite would misalign the selected weights and packed expert inputs. Existing router bias changes ranking before selection while keeping the native weight calculation. A launch-level group count preserves the ceiling operation.

### What worked

The historical exercise recovered 8,838 extra groups on the width-sixteen records. The CUDA release built successfully. Both modes passed 13 scenarios and eight recorded routing samples. Both counted 158,720 assignments and 80,272 groups over the counting panel with zero reported structural errors. A 129-row prompt produced 1,032 assignments. Bias increased layer-zero expert-zero hits from 99 to 129.

### What didn't work

The rate of unfiltered expert records exceeded the event queue. The deliberate flood produced 18,264 records and retained 256. All 18,008 losses were visible. A 32-token prompt completion remained identical after a large ranking change. Another workload changed, so output hashes alone cannot establish whether an intervention took effect.

### What I learned

The single-row M8 path writes descriptors in place of the usual offset array. The structural checks must follow that representation. The bias acts on ranks only. The selected original scores determine the weights.

### What was tricky to build

Separate graph identity from prefix identity. A new nonempty program can write the same device address but still changes hidden state. An observer changes captured commands while preserving model identity. Outside generation the ranking pointer must be inactive.

### What warrants a second pair of eyes

Review `Q4RouteCountArgs`, `q4_route_count`, `bind_routes`, `begin_prompt` and `collect_routes` together. The diagnostic validates ranges, selected IDs and weights, spans and source ownership. It does not independently reconstruct the full permutation or recompute gate scores.

### What should be done in the future

Measure kernel-only cost separately from HTTP time. Longer workloads and continuous consumers will quantify publication cost. Additional device families require independent qualification.

### Code review instructions

Run `python3 scripts/01-route-groups.py` and `python3 scripts/02-compare.py` from the ticket. Use the helpers in `live8.py` on the private control socket with default graph execution and a fresh process launched with `Q4_NO_GRAPH=1`. The script uses only synthetic prompts. Re-run the inference-programs tests and Node suite.

### Technical details

Graph off/count/stream/changed medians were 486.30/489.94/488.54/486.92 ms with graphs enabled (off refers to no observer). Direct medians were 489.51/492.87/492.85/489.38 ms. The normal priority queue hash was `c577cc4f19eb8b95`, the changed hash `3774b8c1642e93dd` and detach restored the normal hash. The pre-existing Qwen4 DFlash2 process remained the only GPU process after shutdown.
