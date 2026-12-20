---
Title: Diary
Ticket: DC-021
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://tools/decoding-compiler/functions.mjs
      Note: Inference function parsing and checks
    - Path: repo://tools/decoding-compiler/inference_functions.py
      Note: Invocation orchestration
    - Path: repo://ttmp/2026/12/20/DC-021--programmable-orchestration-and-inference-functions/scripts/live21.py
      Note: Spark route assertions
    - Path: repo://ttmp/2026/12/20/DC-021--programmable-orchestration-and-inference-functions/various/spark.jsonl
      Note: Draft and review summaries
ExternalSources: []
Summary: Run bounded multi-stage inference functions with typed inputs, explicit dependencies and structured results.
LastUpdated: 2026-12-20T11:02:39.200247831-05:00
WhatFor: Implementation, training and independent review of DC-021
WhenToUse: Before editing or validating this part of programmable inference
---

## Step 1: Define the implementation boundary and deliver the guide

Run bounded multi-stage inference functions with typed inputs, explicit dependencies and structured results. I created the ticket, linked its source files, and uploaded its intern guide before implementation.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets, Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each ticket).
>
> Then mplement the tickets, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket is finished,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and measure DC-021, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — Design checkpoint against `d5e4754`

### What I did

Mapped the inference function syntax to a client-side execution plan and audited the Unicode delivery fixture.

### Why

A second generation may depend on a first-stage result that is only defined at completion.

### What worked

The DC-015 example gives an independent check on the difference between bytes and tokens.

### What didn't work

The observed 9 code points, 16 bytes, 14 delivered IDs and 12 rounds cannot serve as interchangeable counters.

### What I learned

Explicitly returning usage and text from the same stage avoids that ambiguity.

### What was tricky to build

A stream interrupted after the start record may already represent observable work.

### What warrants a second pair of eyes

Review the retry boundary and cancellation of a second stage.

### What should be done in the future

Implement the listed tasks, run the acceptance experiments and publish the measured results.

### Code review instructions

Start with `ttmp/2026/12/20/DC-021--programmable-orchestration-and-inference-functions/design-doc/01-implementation-guide-for-programmable-orchestration-and-inference-functions.md` and follow the linked files. Compare the guide to baseline `d5e4754`.

### Technical details

Ran `docmgr` against the repository ttmp root. `remarquee upload bundle` confirmed `OK: uploaded` under `/ai/2026/12/20/DC-021`.

## Step 2: Parse function declarations and check data dependencies

I implemented the inference-function grammar and the static checks that turn a sequence of requests into a typed plan. The same source cursor now handles program, mode and function declarations. The original single-generation example and the extended two-generation example both resolve under the new parser.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Implement the inference-function syntax and validate the dependencies before connecting to a live server.

**Inferred user intent** — Make a generation with instrumentation callable as a typed operation, then reuse a completed generation in a subsequent request.

**Commit (code)** — 2d99512

### What I did

- Read the deployed `round_end` schema and `Request::finish` lifecycle. Recounted the UTF-8 fixture in the DC-015 Spark log. Python 3.11.3 reported nine code points, 16 bytes and 14 delivered IDs across 12 rounds. The function must return the SDK's usage independently of its text.
- Added `tools/decoding-compiler/functions.mjs`. `parseFunction` consumes the tokens after the keyword `inference`. `validateFunctions` takes the logical mode declarations and specialized program names from DC-019, checks all data dependencies and infers the return fields.
- Added `tools/decoding-compiler/functions.test.mjs` using the real DC-019 `Cursor` and explicit mode metadata. I also parsed both function declarations directly from the intern guide with that cursor.

### Why

Static references let a developer identify an invalid program or field before paying for a draft. A second parser would have duplicated the shared scanner's treatment of numeric literals, escaping and operators. Compiling named steps also lets the execution layer select a program by its actual deployed name without trying to infer a specialization from a suffix.

### What worked

On Node v24.18.0, an isolated module probe confirmed that a null-prototype object retains an ordinary `__proto__` key through JSON serialization and that `Number.isSafeInteger` rejects 2048.1. The `node:test` probe exercised `assert.throws`. `node --check tools/decoding-compiler/functions.mjs` passed. `node tools/decoding-compiler/functions.test.mjs` passed three tests, including all six numeric comparisons and the negative declaration cases.

### What didn't work

No parser assertions failed. The full compiler and SDK were still in progress. The direct parser checks use supplied logical declarations and cannot establish server compatibility.

### What I learned

Using a counter in a comparison makes the program name relevant even when the caller omits that counter from the final return object. Resolving a path records the required program on its producing generation.

### What was tricky to build

The plain example refers to `AcceptanceMetrics.result` while the multi-step example refers to `draft.AcceptanceMetrics.result.accepted`. The parser expands the first form against the default `generation` binding. The resolver checks that every mode in a conditional can supply a referenced field. The test maps the same logical program to two different deployed names in the two branches.

### What warrants a second pair of eyes

Check the DC-019 handoff of `resultTypes` and `specializedNames` against the final document. Confirm a result whose name matches a built-in field cannot replace the generated text.

### What should be done in the future

Exercise the plan through the SDK with simulated interruptions, then compare actual retained invocations on the Spark.

### Code review instructions

Start with `group` and `validateFunctions` in `functions.mjs`. Read the two source examples in `functions.test.mjs` and run that file with Node. In the second test, the prompt reads `draft.text`, while the mode choice reads the draft counter.

### Technical details

The generation plan holds a mode name or numeric predicate, a lookup from branch to installed program names, an ordered message list and numeric settings. `retry` is a client-side attempt bound and is excluded from the sampling parameters.

## Step 3: Execute compiled steps through the SDK and preserve request ownership

I added the Python runner, deterministic client tests and a live Spark exercise. The tests now compile the original code-generation function and a second document that uses a scalar counter to choose between two versions of a measuring program. The runner preserves the exact mode revision through retries and closes an interrupted stream before propagating an error.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Execute bounded multi-stage functions with explicit failure and cancellation behavior. Supply a reproducible end-to-end exercise for the server.

**Inferred user intent** — Let an application use named inputs and request-local metrics without managing the event stream manually.

**Commit (code)** — e8f736e

### What I did

- Added `tools/decoding-compiler/inference_functions.py`. `Functions` captures exact references from the installation receipt. `call` checks input names and values, materializes messages, runs each step and projects the selected fields. `_choose` requires a numeric scalar and dispatches one of the six comparison operators.
- Scoped the text fragments and final result dictionary to a single attempt in `_generate`. The SDK checks event identity, sequence and terminal errors. The function runner handles data references and type checks. The only retryable condition is a transport interruption before any event.
- Added `tools/decoding-compiler/test_inference_functions.py`. The suite compiles actual source through Node, executes deterministic streams and exercises the SDK's HTTP response parser with in-memory byte streams.
- Added `scripts/review.inference` and `scripts/live21.py` to this ticket. The test program records worker sends, speculative matches and a specialization tag. The driver checks client-side function results against retained invocation data.

### Why

Reading the operator's global counters would mix requests. An event channel can also contain a partially delivered sequence. Each step instead uses the final program result and terminal usage from its own inference. The SDK already owns HTTP authorization, event framing and ordering, so the runner shares that implementation.

### What worked

- A Python 3.11 probe of `contextlib.closing` and `concurrent.futures.CancelledError` observed the generator's cleanup before the cancellation handler. A positional-only argument probe let a function's named inputs include the word `name`.
- `node tools/decoding-compiler/inference.mjs ttmp/2026/12/20/DC-021*/scripts/review.inference` produced two programs and two modes. The conditional step resolves logical `ReviewStats` to `ReviewStats` in `DraftCode` and `ReviewStats__2` in `ReviewCode`. The deployment names came from the actual compiler.
- The first seven client tests used scripted responses and a temporary, in-memory definition of `TransportError` while the SDK was being written. With `infer.py` available I replaced that probe with the actual import and exercised the SDK's `_events` parser through a patched HTTP connection. A two-record preliminary probe confirmed that consuming a terminal event also closed the response.
- `python3 -B tools/decoding-compiler/test_inference_functions.py -v` passed ten tests with the actual SDK import. The tests cover the original model and nested histogram return, two routing outcomes, invalid inputs and outputs, a changed invocation ID, a sequence gap, explicit server failures, retry exhaustion and cancellation both during a stream and between requests. `node tools/decoding-compiler/functions.test.mjs` passed all three parser tests.
- The local test harness also ran `live21.py` with a scripted client to verify its three-call accounting and specialized result lookup. This was a simulation. Live service evidence belongs to a separate step.

### What didn't work

No functional assertion failed. During development `ls tools/decoding-compiler/{infer*,functions*,source*}` reported `zsh:1: no matches found: tools/decoding-compiler/infer*` while the neighboring SDK module was being written. I checked the directory without that glob and reran the unit suite with the actual SDK when it became available. This was a file-discovery issue.

### What I learned

A successful `program.result` does not finish the response. A disconnect after that event still means that the caller lacks the terminal usage. The tests verify that a transport error after either the start event or the final result propagates immediately.

### What was tricky to build

A program name can coincide with a built-in generation field. The runtime stores program values in a separate dictionary and resolves the checked source path through that dictionary. The generation text remains independent. The compiled step records exactly which deployed names are required for each branch.

The SDK yields an iterator over an open connection. Cancellation between events must close that iterator. The caller can pass `cancelled=stop.is_set` to the runner. Cancellation is cooperative between operations. It cannot interrupt a blocked socket read, which remains governed by the SDK timeout.

### What warrants a second pair of eyes

Check the first observed event boundary in `_generate` and the use of `TransportError` alone. A transport failure before the first event does not imply that the server performed no work. Retrying an operation can use additional capacity even when the client receives only one completed answer.

### What should be done in the future

Run the prepared document on the isolated Spark server, retain the generation counts and verify the three invocation records. The two routing outcomes have deterministic local coverage. A live route depends on the number of proposals actually matched.

### Code review instructions

Compare the source `scripts/review.inference` with the `steps` array printed by the compiler. Follow `Functions.call` into `_generate` and then `infer.Client._stream`. Inspect the test that returns an empty HTTP response followed by two independent streams. It checks that the first attempted request is repeated exactly and the subsequent request contains only the explicit review messages.

### Technical details

Compile `scripts/review.inference` with `node tools/decoding-compiler/inference.mjs FILE`. Save the resulting `review.json` next to the two Python modules and `live21.py`. Use `python3 -B live21.py http://127.0.0.1:PORT SYNTHETIC_TOKEN review.json` on an isolated server. The fixture requests at most 32 output positions per step as a short functional exercise. The single call permits no retries. The two-step example permits one extra attempt on its first request. The complete experiment can submit at most four attempts and request at most 128 output positions. The driver prints invocation IDs, mode revisions, result names, metrics, usage and response digests without credentials or prompts.

## Step 4: Verify a conditional second invocation on the DGX Spark

I compiled the review function, installed both specializations and checked three completed generations against the private retained records.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Implement and measure DC-021, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — e8f736e

### What I did

Ran the standalone Draft function and the two-stage Revise function. Verified the serialized system instruction and user content of the second generation as well as the exact pinned mode.

### Why

The test must distinguish an actual second SDK call from data returned from the first call, and it must prove that the selected branch used the intended specialization.

### What worked

The first and second calls used DraftCode@13, returned 25 tokens and 23 matched positions each, and had identical text fingerprints. The third used ReviewCode@14, returned 32 tokens and 28 matches and reported path 2.

### What didn't work

The short output limit truncates possible continuations. No conclusion about review quality follows from the routing test.

### What I learned

Reusing 46 prompt tokens on the repeated draft did not reuse the previous invocation identity or the counters. The new review had a 61-token prompt and zero cached tokens.

### What was tricky to build

The compiled physical name `ReviewStats__2` must map to the logical name `ReviewStats`. A post-start stream failure must not silently cause another stage attempt.

### What warrants a second pair of eyes

Review cancellation around blocking reads. A timeout bounds a stalled read. The cooperative check alone acts at the next SDK operation.

### What should be done in the future

Measure quality separately before treating a matched count as an effective application routing signal.

### Code review instructions

Inspect `scripts/review.inference`, `scripts/live21.py` and `various/spark.jsonl`. Follow `Functions.call` and `_generate` using the two different mode pins.

### Technical details

Passed three function parser tests, ten Python orchestration tests and the real three-call integration run. The parser was committed alongside its compiler importer at `2d99512`.

### Project report publication

I rendered the report diagram with Mermaid, checked the staged note and pushed only the new report in go-go-parc commit `642cd3c`. The remote main branch matched that commit. The report is stored at `Projects/2026/12/20/PROJECT REPORT - DC-021 - Composing model calls with typed inference functions.md`.
