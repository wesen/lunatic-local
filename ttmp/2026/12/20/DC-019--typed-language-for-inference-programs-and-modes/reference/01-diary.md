---
Title: Diary
Ticket: DC-019
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://tools/decoding-compiler/inference.mjs
      Note: Program and mode compilation
    - Path: repo://tools/decoding-compiler/source.mjs
      Note: Source scanner
    - Path: repo://ttmp/2026/12/20/DC-019--typed-language-for-inference-programs-and-modes/scripts/live19.py
      Note: Sampled observer control
    - Path: repo://ttmp/2026/12/20/DC-019--typed-language-for-inference-programs-and-modes/scripts/replay.py
      Note: Host agreement and rejection fixture
    - Path: repo://ttmp/2026/12/20/DC-019--typed-language-for-inference-programs-and-modes/various/spark.jsonl
      Note: GPU event and aggregate observations
ExternalSources: []
Summary: Compile typed inference programs and mode declarations to the existing verified handler instruction set.
LastUpdated: 2026-12-20T11:02:38.758217123-05:00
WhatFor: Implementation, training and independent review of DC-019
WhenToUse: Before editing or validating this part of programmable inference
---

## Step 1: Define the implementation boundary and deliver the guide

Compile typed inference programs and mode declarations to the existing verified handler instruction set. I created the ticket, linked its source files, and uploaded its intern guide before implementation.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets, Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each ticket).
>
> Then mplement the tickets, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket is finished,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and measure DC-019, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — Design checkpoint against `d5e4754`

### What I did

Compared the proposed source forms to programs.mjs, CTK and the hook schema.

### Why

Source authors need typed state, channel names and composition.

### What worked

The existing handler builder can represent the core calculations.

### What didn't work

A raw register vector does not identify a named event or distinguish an empty histogram from a scalar.

### What I learned

Output metadata can travel with the artifact and the server can validate it.

### What was tricky to build

Parameter specializations require distinct names within one document.

### What warrants a second pair of eyes

Check type restrictions and source locations on rejection.

### What should be done in the future

Implement the listed tasks, run the acceptance experiments and publish the measured results.

### Code review instructions

Start with `ttmp/2026/12/20/DC-019--typed-language-for-inference-programs-and-modes/design-doc/01-implementation-guide-for-typed-language-for-inference-programs-and-modes.md` and follow the linked files. Compare the guide to baseline `d5e4754`.

### Technical details

Ran `docmgr` against the repository ttmp root. `remarquee upload bundle` confirmed `OK: uploaded` under `/ai/2026/12/20/DC-019`.

## Step 2: Compile declarations and specialize mode members on the authoring host

I implemented the typed document compiler in `tools/decoding-compiler`. The example in the design guide now produces code for three programs, a mode binding and a client-side function plan. A program and a mode may be defined in either order. A handler sees the parameters, state and aggregates declared so far in its own program.

The two source forms use the same Compiler Toolkit operations and the same register allocator. The document compiler keeps the additional names needed for stream events and final results adjacent to the artifact. The existing server admission checks still apply to every artifact.

### Prompt Context

**User prompt (verbatim)** — See Step 1.

**Assistant interpretation** — Implement DC-019 and coordinate the shared parser and result names with DC-021.

**Inferred user intent** — Express request feedback and measurements in a source file and install a mode whose behavior can be inspected before use.

**Commit (code)** — 2d99512

### What I did

- Extracted `compileHandler` and exported the existing hook field table from `programs.mjs`. Both input forms now build one CTK module per handler, call `tk.std.verifySSA` and emit version-1 instructions. A multi-handler program bundles those instructions as version 2.
- Added `Cursor` in `source.mjs` using the installed TypeScript scanner. It retains token locations and reads identifiers, numeric literals, strings and punctuation. It does not load input documents as JavaScript modules.
- Added parsing, type checks, effect checks, mode resolution and specialization to `inference.mjs`. A condition compiles to forward branches and checks for a boolean expression. The compiler reuses branch subexpressions in the toolkit when a short-circuit expression references one arm repeatedly.
- Connected DC-021's `parseFunction` and `validateFunctions` to the same cursor, logical mode names, result types and per-mode deployment names.
- Added `programs/code.inference` and `programs/feedback.inference`. The first is the complete guide example. The second implements the same feedback computation as `feedback.ts` and names its completion event and latency result.
- Documented the host CLI and SDK handoff in `PROGRAMS.md`. Added the compiler suites to the existing package test command.

### Why

The simplest way to add syntax would have been to translate each source into a string of TypeScript. That would require translating diagnostics back through a second source file. Constructing CTK operations directly preserves line numbers and keeps bytecode encoding in one place. The language resolves each parameter set once at installation preparation time. A generation can then invoke the pinned mode without passing the source or the program's numeric parameters through each hook.

### What worked

On Node `v24.18.0`, the command below produced a document with `FastCode` referring to `AdaptiveSpeculation`, `AcceptanceMetrics` and `CodeSampler` in that order.

```sh
node tools/decoding-compiler/inference.mjs tools/decoding-compiler/programs/code.inference
```

The override `threshold = 1.5` appeared in the selector as a constant. `GenerateCode` resolved its logical metrics expression to `generation.AcceptanceMetrics.result`. The sampler emitted a top-k edit followed by a top-p edit.

### What didn't work

The scanner's first read of the greater-than-or-equal operator returned only `>`. This probe in the compiler directory reproduced the split and checked the fix.

```sh
cd tools/decoding-compiler
node --input-type=module -e 'import ts from "typescript"; const s=ts.createScanner(ts.ScriptTarget.Latest,true,ts.LanguageVariant.Standard,">="); s.scan(); console.log(s.getTokenText()); s.reScanGreaterToken(); console.log(s.getTokenText())'
```

The two output lines were `>` and `>=`. The cursor now calls `reScanGreaterToken` when it encounters the initial greater-than token. The parser also has to distinguish ordinary emissions from capture rows. Reading `Resident::compile` and `Output::drain` in `crates/inference-programs/src/catalog.rs` established that only immediate emissions carry named schemas. The source exposes `remember(...)` as a positional capture operation.

### What I learned

The runtime stores constants in single precision and interprets register arithmetic in double precision. The scanner probe `node -p 'Math.fround(1.6)'` returned `1.600000023841858`. Distinct decimal spellings that round to the same f32 can share a specialization. A u32 whose low bits would disappear in one constant needs a different lowering.

### What was tricky to build

A logical name can refer to different installed definitions in two modes. The compiler binds defaults and overrides in declaration order, checks each number in the declared domain and interns the resulting list. It reserves every source program name before generating suffixes. The test case with existing `M__2` yields `M` for equal arguments in modes A and B and `M__3` for mode C. The function's result reference resolves to that same physical name in mode C.

### What warrants a second pair of eyes

Review effects at speculative hooks and the mapping between field types and the schema. Some names denote scores in the width selector but integer measurements in the expert hooks. Review the catalog's independent enforcement of event arity, zero-key counters and action ownership when a caller supplies a hand-written document.

### What should be done in the future

Retain a test for each new hook's permissible state effects and its field domains when extending `schema.json`. Device activation descriptors stay under the existing model-specific operator validation.

### Code review instructions

Start with `programs/code.inference`. Follow `parseProgram`, `parseHandler`, `parseMode`, `bind` and `specialize` in `inference.mjs`, then `compileHandler` in `programs.mjs`. Check how `validateFunctions` receives logical and specialized names in `functions.mjs`.

### Technical details

A large unsigned constant is emitted as `high * 65536 + low` using exactly representable 16-bit halves. Nonzero request-state initializers run before the body of `request_start`. A completion handler containing only a return of aggregates contributes metadata and needs no executable instructions. A completion handler that also updates counters or emits records retains those instructions. Each result includes its declared `counter`, `map` or `histogram` type even when no row satisfies its update condition.

## Step 3: Check emitted instructions against the serving interpreter

I compared the source forms at the operation level and replayed compiled artifacts through the CPU examples in `crates/inference-programs`. The worked example generated one event, counted 12 evaluated rows and two matches and recorded both histogram observations. In the archived feedback run the compiled decision rule matched the host rule on all 303 decisions.

### Prompt Context

**User prompt (verbatim)** — See Step 1.

**Assistant interpretation** — Verify language behavior, rejection checks and replay against existing serving code before drawing conclusions from a live run.

**Inferred user intent** — Establish which results come from actual execution and distinguish the decision rule from limitations of the observation buffers.

**Commit (code)** — 2d99512

### What I did

Ran these commands from the repository root with the existing local dependencies.

```sh
npm --prefix tools/decoding-compiler test
cargo build -q --locked --offline -p inference-programs --example replay --example feedback
python3 ttmp/2026/12/20/DC-019*/scripts/replay.py
```

The driver compiles both fixtures from source on every run. It writes the artifact under a temporary directory, lets the Rust registry admit it, supplies two synthetic resolutions to the observer, then changes the first field read to `missing` to verify independent server rejection. The final check feeds the DC-001 qualification log into the existing Rust feedback example.

### Why

Matching two JSON documents can establish that both source forms generate the same operations. It cannot establish that the interpreter accepts them or that persistent state influences the right decision. The dedicated feedback example computes the host decision separately and checks every selected width. This avoids interpreting confidence values absent from the archived trace.

### What worked

- The package suite passed 19 calculus tests, the generated schedule check over 363 source vectors, the existing TypeScript assertions, nine document compiler tests and three function parser tests.
- The compiler tests compare both the width map and the full three-handler feedback bundle to their TypeScript equivalents. They compare operation objects without requiring identical source line numbers.
- The Rust registry admitted all three artifacts in `code.inference`. Two resolutions at positions 38 and 39 produced the expected aggregate values. The first had width eight, zero matches and 30,000 microseconds. The second had width four, two matches and 24,000 microseconds.
- The observer produced one queued event with no lost or dropped records in that synthetic run. The JavaScript test checks the field loads and emitted register order. The replay example's inspection output reports event counts and does not return the event payload.
- The forged read failed with `round_end has no field missing`. Broken source tests additionally cover numeric domains, duplicate active decisions, tentative state writes, invalid event schemas, undeclared results and attempts to invoke JavaScript.

### What didn't work

The archived replay could not retain all duration measurements in one revision. The command `python3 ttmp/2026/12/20/DC-019*/scripts/replay.py` reported the following lines on the local debug build.

```text
vm=false requests=196 verified=303 four=52 ns_per_pair=1343 dropped=0
vm=true requests=196 verified=303 four=52 ns_per_pair=12570 dropped=52
```

The VM dropped 52 histogram updates. The phase that checks decisions still verified every choice. The numerical equality between the number of drops and the number of four-wide choices is incidental. The replay checks recorded counts plus dropped updates against the number of resolutions. These debug timings measure CPU execution in the example and do not estimate GPU serving throughput.

### What I learned

The observer's scalar counter `evaluated` is key zero with value 12. The two histogram submaps are `latency_by_width[8]` with key 30000 and `latency_by_width[4]` with key 24000, each counted once. Reading the positional instruction stream alongside catalog result types prevents empty maps from being interpreted as scalars.

### What was tricky to build

Short-circuit expressions may have many paths through a small source tree. Reusing CTK nodes limits construction work, while each emitted instruction is still charged to its handler and revision. A nested conjunction of disjunctions exercises rejection once the emitted program reaches the existing limit. The tests also check 32 versus 33 event registers and 256 versus 258 instructions split between two hooks. A mode with 17 members exceeds the runtime's 16-program bound.

### What warrants a second pair of eyes

The archive does not contain confidence features. The adaptive selector in the full example received admission checks here. The feedback selector used the actual archive. Check the full selector, callback payloads, final result isolation and request-specific revision pins on the live server.

### What should be done in the future

Record the separately executed live SDK experiment and its limitations with the service configuration. Keep any claims about observer overhead tied to measured serving conditions.

### Code review instructions

Run the commands above. Inspect `tools/decoding-compiler/inference.test.mjs`, the ticket's `scripts/replay.py` and `crates/inference-programs/examples/feedback.rs`. Check the independent host decision, the reset of previous-match state between requests and the distinction between a missing histogram update and a wrong choice.

### Technical details

The replay corpus is `ttmp/2026/12/19/DC-001--trace-and-qualify-qwen4-decoding-on-dgx-spark/scripts/dc1-qual.log`. The feedback example skips forced decisions and traces with no remaining choices. It takes a fresh snapshot for each of the 196 included requests. The registry's aggregate map remains attached to the revision across those requests, so its bounded histogram can fill even when the per-request feedback state starts at zero.

## Step 4: Install the generated document and verify a paired sampled run

I installed the three-program FastCode mode and a second mode that omits AcceptanceMetrics on the GB10. Both exercised the loaded width selector and actual sampler.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Implement and measure DC-019, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — 2d99512

### What I did

Ran `inference.mjs programs/code.inference` on the authoring host. Added a control mode in `scripts/live19.py`, pinned both via the SDK and ran two prompts under both configurations.

### Why

A host replay checks instruction semantics. The real deployment must also bind named fields, execute hooks on the intended phases and preserve the sampled text when observation is toggled.

### What worked

The two 64-token cases had 108 and 116 evaluated positions, 39 and 36 accepted positions and 7 and 10 typed rejection events respectively. The per-prompt text digests matched the unobserved control. Retained histograms accounted for the exact evaluated widths.

### What didn't work

The earlier long CPU replay exhausted 52 histogram updates. No dropped or lost observations occurred on these shorter live requests.

### What I learned

Counter and histogram projections were independently checkable by multiplying each histogram count by its width. The named events use a separate channel.

### What was tricky to build

The control retains both the selector and sampler. Removing either would change the computation under comparison.

### What warrants a second pair of eyes

Review `r.has` lowering, register reuse around exports and the separation between source-level types and the scalar VM.

### What should be done in the future

Add an explicit aggregate overflow policy for production consumers of long latency histograms.

### Code review instructions

Read the two `various/spark.jsonl` rows. Re-run `scripts/replay.py` for the 303 recorded decisions and `scripts/live19.py` against an isolated server for the authoring-to-GPU check.

### Technical details

The live call used `temperature=0.6`, `seed=17` and the same maximum of 64 tokens on both sides. The evidence establishes rendered output agreement for these two prompts.

### Project report publication

I rendered the report diagram with Mermaid, checked the staged note and pushed only the new report in go-go-parc commit `3c9eb36`. The remote main branch matched that commit. The report is stored at `Projects/2026/12/20/PROJECT REPORT - DC-019 - Compiling a typed language for inference hooks.md`.
