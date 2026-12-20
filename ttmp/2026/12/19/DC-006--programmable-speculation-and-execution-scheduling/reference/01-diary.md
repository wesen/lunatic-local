---
Title: Diary
Ticket: DC-006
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
LastUpdated: 2026-12-19T20:54:12.833707895-05:00
WhatFor: ""
WhenToUse: ""
---

# DC-006 engineering diary

## Step 1: Separate selection from execution eligibility

I followed width selection, model-side drafting and batch scheduling through their respective runners. Each site can offer a program only choices it can execute at the current state.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets with docmgr and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
> (for each ticket)

**Assistant interpretation** — Create an intern guide, implementation tasks and a separate reMarkable document for this ticket.

**Inferred user intent** — Enable a new contributor to investigate, implement and test a programmable inference engine from the existing checkout.

### What I did

Checked DflashRound, verify_span, generate_stream_spec, flush_pending_mtp and can_batched_spec. Replayed the recorded availability and moving averages.

### Why

A menu derived from initialized rows lets the policy choose while the engine retains control over attention mode, state transitions and graph bindings.

### What worked

The Python replay matched 111 decisions including 22 clamps. A constant width of eight disagreed on 48 decisions. The harness supplied 192 first blocks independently.

### What didn't work

`docmgr status --summary-only` initially reported `root=/home/manuel/code/others/llms/pi/mariozechner/pi-agent-core/ttmp`. I supplied this checkout's absolute root for each operation. The first doctor checks reported `Unknown vocabulary value for Topics` with the inherited vocabulary. I used its existing architecture and intern-guide topics without modifying the other repository.

### What I learned

The readiness check and the execution-width check answer different questions. Neither guarantees a particular number of committed positions.

### What was tricky to build

A burst can consume storage holding an unfinished MTP update. The guide keeps that dependency in the runner and treats ordinary tails separately from reversible mode changes.

### What warrants a second pair of eyes

Review action validity after slot reuse and verify group policy compatibility across request revisions.

### What should be done in the future

Start with [the first implementation task](../tasks.md). No runtime changes were made during this investigation.

### Code review instructions

Review the [guide](../design-doc/01-choosing-legal-speculative-actions-at-runtime.md) against `0a3d1c4`. Run this exercise from the repository root.

```sh
python3 ttmp/2026/12/19/DC-006--programmable-speculation-and-execution-scheduling/scripts/01-replay-choices.py
```

### Technical details

Single-precision comparisons and the recorded 2048 index boundary reproduce this fixture. General execution uses the loaded configuration.

## Step 2: Validate the handoff and publish the guide

The exercise and document checks passed. The cloud accepted a separate PDF with a table of contents for this ticket. Physical device sync was not measured.

### Prompt Context

See Step 1. This checkpoint covers publication of the design and keeps implementation open.

### Evidence and commits

- From the repository root, `docmgr doctor --root ./ttmp --ticket DC-006 --stale-after 30` passed with an explicit local root.
- File references and relative links resolved. Markdown code blocks and task counts passed the ticket audit.
- `OK: uploaded DC-006 Choosing legal speculative actions at runtime.pdf -> /ai/2026/12/19/DC-006`

### Noteworthy decisions or failures

The sandbox denied the initial Git index write with `index.lock': Read-only file system`. The approved staging command used the same five ticket directories. No runtime code was staged.

### Remaining requirements and next action

Use [the task list](../tasks.md) to start the implementation. Keep these checks separate from future live device qualification.

## Step 3: Apply selectors in the engine and qualify decisions on Spark

I implemented synchronous selectors with a per-request revision and a backend-owned set of legal choices. I tested width, proposal and grouped execution separately. Greedy grouped output changed when forcing the ordinary path. This limits the claims that can be made about scheduling.

### Prompt Context

**User prompt (verbatim)**

> implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket, wri write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and test DC-006, commit the change and publish a technical report.

**Inferred user intent** — Make live inference programmable with measured, reviewable behavior.

**Commit (code)** — 65e7a27

### What I did

- Added `pick`, `native`, `has` and `shadow` to the frontend and action checks, revision uniqueness and decision accounting to the runtime.
- Moved scoring into a reusable method and wired CUDA proposal and width, model-side proposer and compatible multi-slot decisions.
- Added a study loader, fixtures and replay plus the Spark logs in `scripts`.

### Why

Host code knows the initialized rows, slot versions and cache lifetime. Invoking the policy while holding exclusive access removes any asynchronous action lifetime.

### What worked

The Node test and six Rust checks passed. Replayed 111 natural decisions. The loaded CUDA baseline passed the 192 forced cases. DC-002 compared 196 cases and 303 rounds successfully, including 88 partial first rounds. The two-slot policy executed 126 live overrides on the repeated test.

### What didn't work

Local Vulkan check first lacked glslc. A temporary Ubuntu glslc 2023.8 installation ran, then failed to compile `gemv_l4t` because `GL_EXT_integer_dot_product` was unsupported. No physical model-side Burst/MTP run. Two grouped queries produced different hashes under plain steps. See `batch.log`.

### What I learned

The speculative width policy preserved greedy messages on the tested request. That result does not generalize to the group scheduler. Control timing and batch membership also matter.

### What was tricky to build

Keep raw picks distinct from effective widths at a boundary. Compute confidence and routing inputs only if a program reads those fields. A shadow program must leave the native action in force.

### What warrants a second pair of eyes

Review `can_batched_spec`, prefix state, precision and group formation at the first divergent token. Avoid claiming equivalence of batch modes. Model-side flush order needs testing on supporting hardware.

### What should be done in the future

Trace divergence under fixed batch membership. Run Burst/MTP on a compatible Vulkan machine. Expand the single prompt timings before recommending a policy.

### Code review instructions

Run `node tools/decoding-compiler/programs.test.mjs` and `cargo test --locked --offline -p inference-programs`. See `PROGRAMS.md` for replay. Run the DC-001 checker on `qual.log` and compare with `dc1-qual.log` using DC-002. Read the live and batch drivers for the exact prompts.

### Technical details

In three warm 64-token requests native took 505.29 ms median. Confidence, distinct and grouped estimates took 437.25, 436.14 and 439.05 ms with identical width counts to each other. Plain took 1086.25 ms. These are HTTP durations on bling and include server overhead.

## Step 4: Resolve local shader and compiler prerequisites

During final integration I revisited the Vulkan build after the distribution glslc failed. The repository CI configuration already pins a compiler with support for the missing extension. The model build completed with that package and the installed Rust 1.90 toolchain.

### Prompt Context

See Step 3.

**Assistant interpretation** — Implement and test DC-006, commit the change and publish a technical report.

**Inferred user intent** — Make live inference programmable with measured, reviewable behavior.

**Commit (code)** — 65e7a27, rechecked with 03db0ed

### What I did

Checked `.github/workflows/ci.yml`, downloaded its pinned shaderc package, verified SHA-256 and extracted it under `/tmp/dcshaderci`. Probed `glslc --version` and `rustc +1.90.0 --version`. Built the Vulkan model offline.

### Why

The proposal selector in `qwen4_gpu.rs` is enabled by the Vulkan feature. A CUDA build does not compile that module.

### What worked

The CI shader package passed its checksum and compiled the shaders. `cargo +1.90.0 check --locked --offline -p model --features vulkan` finished in 1m22s with warnings.

### What didn't work

Rust 1.88 rejected the existing AVX-512 intrinsics and target feature in `cohere_asr_gpu.rs` after shader compilation. The installed Rust 1.90 toolchain accepted them.

### What I learned

There were two independent toolchain dependencies. Using the project compiler and a newer installed Rust version resolved both.

### What was tricky to build

The distribution shader compiler and the CI binary both identify with similar shaderc version strings. The CI build reports 2025-04-29 dependencies.

### What warrants a second pair of eyes

Build success does not qualify switching between retrieval and pending MTP execution on a physical device.

### What should be done in the future

Run that specific device test when a supported model and hardware are available.

### Code review instructions

Prepend the checksum-verified package's `usr/bin` directory to the command search path and run the model check above. Keep the actual Spark evidence separate.

### Technical details

No global compiler installation or change to the repository toolchain was needed.
