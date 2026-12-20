---
Title: Implementation guide for stateful programs across inference hooks
Ticket: DC-009
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Selection and resolved history boundaries
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Program state, registry and request snapshots
    - Path: repo://tools/decoding-compiler/programs.mjs
      Note: Frontend and source-level capabilities
    - Path: repo://ttmp/2026/12/19/DC-013--round-contracts-and-differential-state-verification/scripts/01-coupling.mjs
      Note: Negative control for hidden outcomes
ExternalSources: []
Summary: Build a verified bundle in which a completed DFlash round updates the next width decision, with one state lifetime per request.
LastUpdated: 2026-12-19T22:52:27.102361008-05:00
WhatFor: "Let a resolved round inform the next legal action without sharing state between requests."
WhenToUse: "Start here before implementing or reviewing DC-009."
---

# DC-009 / Sharing state across inference hooks

A useful feedback controller can answer a specific question before launching the next verification block. Did the last block accept enough draft tokens to justify verifying as many again? A controller needs the result of an earlier action. An operator also wants to know how much time each choice consumed. This chapter develops one program containing both a decision function and a measurement function. By the end you should be able to follow a state update from a CUDA result through the next policy call and explain why a replacement cannot change an in-flight request.

The starting revision is `ccef9d1`. The joint program and its admission rules below describe the change to implement. The existing hooks, sampler and queue supply its inputs. Work in the single-slot text generation path of the Qwen4 CUDA server. Assume a fixed model and one sequential generation worker for each request. Other requests can be admitted concurrently. Multi-slot scheduling has a different ownership problem because one choice represents several requests.

## Read one round before writing the program

The target model chooses a token. The engine delivers that token and holds it as an anchor. The next verification call consumes the anchor together with candidate tokens from the draft model. A width of eight represents one anchor and seven candidate inputs. Each target row predicts one successor. As long as the predicted successor agrees with the next candidate, verification may continue. A disagreement supplies the replacement token. If all candidates agree, the last row supplies a bonus.

Consider a width-eight block that matches two candidates and disagrees on the third. The engine produces three outputs. The device consumes the anchor and two agreeing candidates. The replacement is the next anchor. This gives three quantities that a program must keep distinct.

- `matched` counts agreeing candidates. It is two here.
- `produced` counts predictions retained by the device. It is three.
- `callback_count` counts attempts to deliver outputs to the sink. An early stop may reduce this number to one. It says nothing about which bytes arrived at the client.

Read `Qwen4Cuda::generate_pinned` in `crates/cuda/src/qwen4_runner.rs`. Search for `run_df2_round`, the following stream synchronization and `programs.observe("round_end"`. The engine knows the actual width only after it applies the context and readiness guards. It knows the delivery count only after the callback loop.

```text
request A       choose width     run target    resolve
                   |                 |            |
state A        read old value        |         publish
                   |                 |            |
next round      read new value <------------------+
request B       starts with a separate empty state
```

The arrow on the last line of execution matters. A value observed during verification may describe a rejected suffix. An update from that suffix must never influence the sampler through the shared record. The separate DC-013 exercise demonstrates how choosing a verifier after observing a private draw can change an output probability.

## Where state lives

Start at `enqueue_prepared` in `crates/serve/src/http.rs`. It creates an `inference_programs::Request` and captures a registry snapshot. The serving worker enters the request binding before calling the CUDA backend. `Session::begin` uses the thread-local binding when one exists. The same model runner can also be called from a command-line study without the HTTP wrapper.

At the starting revision a registry entry holds one checked file and counters. One session stores a frame per attachment. A frame is a collection of mutable values used while interpreting a handler. The worker and the runner receive cloned sessions. Copying a frame is sufficient for a handler whose lifetime stays within one runner call. Copying it cannot carry the last update back to the completion callback on the request object.

```text
registry name "feedback"       immutable revision R
                                   /          \
queued request A           snapshot R       snapshot R
                                |               |
                       shared frame A     shared frame B
                           /      \           request B
                   worker A      runner A

replace("feedback", R, new) -> revision S
subsequent request C       -> snapshot S, frame C
```

Keep immutable instructions and revision-level statistics on the attachment. Allocate the mutable shared frame at snapshot creation. Cloning the session must retain the frame for that one request. Taking another snapshot must allocate a different frame even when the revision is identical. A global variable keyed by the short program name would permit a subsequent request to inherit the previous user's history. A separate map keyed by request ID would also require explicit reclamation on every cancellation. The existing request lifetime supplies that reclamation.

## The proposed authoring surface

An input file has declarations followed by handlers. The compiler parses a restricted TypeScript syntax tree. It never executes the source as JavaScript. A declaration such as `state("last")` names a request scalar initially equal to zero. Counters and histograms outlive a request and belong to one revision. The following sketch records observed time and asks for a narrower verification after a round with no match.

```ts
const seen = state("seen")
const last = state("last")
const latency = histogramMap("latency", "width")

on("round_end", r => {
  last = r.matched
  seen = 1
  latency[r.width].observe(r.elapsed_us)
})

on("select_verify_width", r => {
  if (seen == 0) return r.native()
  if (last == 0) return r.pick(4)
  return r.native()
})
```

The first choice uses the native governor. A first round with zero matches sets `seen` and distinguishes a measured zero from a missing observation. Four is the narrowest regular width in the current selector menu. The rule tests the mechanics of feedback. Its effect on throughput remains an experimental question. The histogram uses exact integer microseconds. Review the dropped counter once its distinct keys consume the existing bucket budget. An exact histogram over an unbounded run will eventually lose detail.

The declaration and assignment syntax is interpreted by `tools/decoding-compiler/programs.mjs`. In ordinary TypeScript a constant binding cannot be reassigned. Here the compiler recognizes an assignment to a declared state location and emits a store operation. Use the provided compiler, never a JavaScript runtime, for these files.

## Verification and execution

The frontend uses Compiler Toolkit operations for loads, stores, conditionals, counters and action literals. Extend its statement partition so a set of handlers can share declarations. Compile each handler with a fresh register allocator and the field schema for its hook. Keep a single handler a valid standalone artifact. The multiple-handler form needs an envelope containing the complete set. The socket already accepts JSON, so it can install the whole set with one expected-revision check.

At the Rust boundary use the following algorithm. The artifact is an untrusted data structure even when a trusted operator compiled it. Verifying only the TypeScript source leaves a path through a hand-written JSON file.

```text
check byte and aggregate instruction budgets
for each handler
    check field names, register types and forward jumps
    reject a duplicate hook
    check which hooks can read and write shared values
lock registry for publication
check expected revision and active selector conflicts
publish the entire revision
```

For the feedback program the writer is `round_end`. The selector can read its scalars. A request-start initializer and a completion reader may be supported within the same lifecycle. Keep tentative transforms pure and prevent private verification or draft handlers from publishing through a shared store. Observational handlers may count events without feeding an active selector. Store numeric values only, retain the existing finite instruction budget across the whole bundle and reject conflicting active action owners. A single registry publication prevents a transient mixture of old and new handlers. The interpreter should not hold a registry lock while executing a request.

The following APIs identify the boundaries to review.

- `Registry::attach`, `snapshot` and `detach` in `crates/inference-programs/src/lib.rs` own publication, lifetime and replacement.
- `Session::observe`, `select`, `reads` and `selector_revision` must look up the matching handler, including handlers inside a bundle. A feature such as confidence has a device cost even if the selector later chooses native.
- `Request::enter`, `finish` and `Drop` delimit active processing and completion. Dropping a queued request before execution must leave another frame untouched.
- `crates/inference-programs/src/control.rs` implements the local socket. Inspect the revision and read counters with `programs --socket PATH inspect feedback`. A replacement can make old statistics inaccessible through the live name even though older requests still have their pinned code.
- `crates/inference-programs/schema.json` defines the available fields. The runner alone constructs a legal menu and resolves the requested action.

## Implementation exercise and review

Begin with `node tools/decoding-compiler/programs.test.mjs` and `cargo test --locked --offline -p inference-programs` at repository root. The parser requires the local TypeScript dependency and initialized compiler-toolkit submodule described in `tools/decoding-compiler/PROGRAMS.md`.

1. Compile the example. Check that the two code arrays have independent register definitions. Change the writer to a private verification handler and check that Rust rejects the resulting state flow. Repeat the test using JSON directly.
2. Create requests A and B from one revision. Resolve a zero-match round on A. The next decision on A should request four, while B should still ask for native. Clone A through the binding and check the completion view. Replace the revision and verify that A still reads the old state.
3. Replay archived DC-001 resolutions through the new handlers and a direct host rule. The host rule is the simplest way to run this one policy. Matching choices tests expressibility, and measured time per call estimates the cost of keeping the policy replaceable.
4. On the Spark compare detached, attached and shadow runs with identical cache conditions. Include a cancelled request and then reuse its slot. Record output identity, revision, decisions and measured time. A different width changes future drafts, so replay timing cannot substitute for a live throughput trial.

**Later** — A controller that learns across unrelated requests needs explicit consistency, resource accounting and visibility rules across users. The request-local controller is sufficient for learning from earlier rounds of one generation.
