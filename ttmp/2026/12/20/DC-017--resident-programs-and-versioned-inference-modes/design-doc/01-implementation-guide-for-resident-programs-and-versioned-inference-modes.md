---
Title: Implementation guide for resident programs and versioned inference modes
Ticket: DC-017
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/inference-programs/src/activation.rs
      Note: Model-specific activation policy
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Verifier and request lifetimes
ExternalSources: []
Summary: Keep verified inference handlers resident and bind immutable mode revisions to private request state.
LastUpdated: 2026-12-20T11:02:27.945756035-05:00
WhatFor: Implementation, training and independent review of DC-017
WhenToUse: Before editing or validating this part of programmable inference
---

# Resident programs and versioned inference modes

## Learning objective and domain

An inference server loads model weights once. During generation it also evaluates small programs at named hooks. A hook is a particular location in the inference algorithm where the engine makes a fixed set of numeric fields available. A program can observe those values or choose one of the actions the engine permits there. A mode is an ordered collection of programs. Its revision determines the exact code used at every one of those locations.

This ticket covers one process, the host virtual machine in `crates/inference-programs`, and a single loaded model. Input consists of the existing verified version 1 handlers or version 2 bundles, optional event and result declarations, and named references. Operators can install programs, publish modes and try inline compositions. Ordinary clients can invoke modes explicitly granted by the operator. DC-018 authenticates the caller before binding a request. DC-019 supplies source syntax. The resident catalog deals only in data.

By the end of this exercise you should be able to explain why two simultaneous calls of the same revision share instructions, yet each returns its own count of generated tokens. You should also be able to predict what happens if the operator publishes a different mode while a request is waiting in the generation queue.

## Inspect the existing implementation

Read these files in order.

- `crates/inference-programs/schema.json` defines the fields available at each hook. Compare `request_start`, `round_end`, `delivery_id` and `request_end`. A round proposes work and can reject tokens. Delivery counts only the tokens the worker sends.
- `crates/inference-programs/src/lib.rs` defines `File`, `Op`, `decode`, `File::verify`, `Program::run`, `Frame` and `Stats`. Check register definitions on every reachable control-flow path. Observe how `Op::Pick` returns an action and `Op::Add` updates statistics.
- In the same file trace `Registry::attach`, `Registry::snapshot`, `Request::bound`, `Request::enter`, `Session::begin` and `Drop for Request`. The binding is thread-local only for the period of active execution. The queue must own the request while it waits.
- `crates/inference-programs/src/control.rs` implements same-owner operator control. Its list and drain operations describe the installed global hooks. `activation.rs` resolves permitted model operations and pins vector data. `application.rs` carries constrained decoding state.
- `crates/serve/src/http.rs` and `crates/serve/src/lib.rs` connect `enqueue_prepared` to `QueuedGenReq` and `drain_generation_queue`. Find the precise point at which ownership moves to the worker.

The simplest experiment is to attach the desired global programs immediately before each request. It already works for isolated runs. A second caller can replace an attachment between the first caller's updates and its snapshot. Even a lock covering that interval would leave the global drain shared between both callers. In a preliminary optimized CPU exercise over 100,000 snapshots, alternating two prepared registries cost roughly 0.55 to 0.95 microseconds per iteration. Reattaching cost roughly 2.19 to 3.66 microseconds. This test exercised host dispatch only. Repeat it against the completed catalog and measure model execution separately in DC-020.

## Two independent lifetimes

```text
owner installs A@1 and B@2
          |
          v
  Fast@3 = [A@1, B@2]        Fast@5 = [A@4, B@2]
          |                              |
     admit request X                admit request Y
          |                              |
    frame X.A + stats X.A          frame Y.A + stats Y.A
    frame X.B + stats X.B          frame Y.B + stats Y.B
          |                              |
  finish and drain X only        finish and drain Y only
```

A revision is an immutable identifier within the server process. A bare name resolves to its latest published revision. A reference such as `Fast@3` selects that exact revision. Use the registry's revision allocator for program identities so an activation change cannot collide with a revision allocated by the operator socket. Publish a mode by resolving all of its references under the same catalog lock. Store the resulting strong references. Resolving names independently on every callback would make a single invocation sensitive to a later deployment.

The simplest permanent storage is a bounded in-memory table. Configure the capacity in the server access policy. Charge retained versions to the table and require explicit removal of unused entries. A mode should keep its dependencies resident. Prevent deleting those dependencies while still published or account for their references explicitly. Existing invocation handles live through removal of a published mode. A process restart requires reinstalling a document. The SDK does that explicitly. A database would require a durable model identity and a migration protocol for the verifier.

### Public operations

The Rust implementation belongs in `crates/inference-programs/src/catalog.rs`. Keep handler evaluation inside `Program::run`. The following calls describe the operations the HTTP layer needs.

| Operation | Input | Output |
|---|---|---|
| Register | name, artifact, optional events and results | exact program reference and revision |
| Publish | name and ordered program references | exact mode with pinned program list |
| List | program or mode table | bounded metadata with revisions |
| Remove | exact reference and table | retire the published entry |
| Bind | mode reference or operator composition plus generation settings | queue-owned Request and a private output handle |
| Drain | output handle | newly available events in program order |
| Summarize | same handle after request end | selected maps, counters, histogram bins and loss information |

Names follow `valid_name`. The character `@` separates the name from a decimal revision. The actual assignments depend on other operations. Clients must use the returned reference, never predict the next number.

## Admission, validation and isolation

```text
register(definition):
    check name, serialized size and output declarations
    handlers = decode(artifact)
    resolve activation against the loaded model and policy
    share immutable handler storage
    publish one new revision

publish(name, references):
    under catalog lock:
        resolve each reference exactly once
        check unique output owners and compatible actions
        publish the resolved vector under a new revision

bind(selection, prompt_length, limit, temperature):
    pin the selection
    session = registry.snapshot()
    for definition in selection:
        check compatibility with session
        instance = fresh statistics + shared handler storage
        append instance with fresh frame to session
        retain the instance for private output
    request = Request.bound(session, prompt_length, limit, temperature)
    return request and private output
```

Perform compatibility checking at publication and again against the live operator snapshot at admission. A collecting observer can coexist with another collecting observer. Two active width selectors would both claim authority over the same decision. Enforce the registry's existing exclusive selector, sampler, route and activation rules in one helper used by both installation paths. The existing attachment maximum applies to the combined session. Multiple handlers belonging to a single bundle share a frame. Independent programs have different frames even if they happen to use the same state key.

Do not hold a catalog lock during generation. A reference-counted slice of verified files is sufficient for immutable instructions. A new mutex-protected statistics object per invocation and program preserves the current interpreter interface. Its producer is the worker. Its consumer can read queued events while generation is running. Move available records out of the mutex before formatting JSON. A second interpreter or a second set of rules for allowed instructions would create two implementations to keep consistent.

### Reading the outputs

Suppose a program observes two resolved rounds with widths four and eight and matched counts three and five. A counter that adds `matched` returns eight. A histogram organized by width records one observation of three under four and one observation of five under eight. If only the second round emits a record, the event count is one. Never compute the final counter by replaying the stream. Emission may be conditional and a finite queue may drop records.

- `Op::Add` has a map name, key register and delta register. A scalar counter uses key zero. A map exposes a numeric-keyed object.
- `Op::Histogram` constructs an internal label including the grouping key. Export separate levels for the group and observed value. Use the declared type to describe an empty result.
- `Op::Emit` carries a vector of register indices. A named channel supplies field names in register order. Verify the arity for every emitting instruction at that hook. Preserve raw numeric records where there is no name declaration.
- Distinguish event loss from exhaustion of the statistics bucket budget and arithmetic saturation. The existing interpreter bounds each event queue and each statistics table at 256 entries. A full queue must leave the worker able to continue.

## Build and prove the contract

Start with a tiny delivery counter and two different width selectors. Use `cargo +1.90.0 test --offline --locked -p inference-programs`. Test inside the crate so the test can also compare the shared instruction addresses. Then exercise the same artifacts through DC-018.

1. Bind X using a bare mode name, publish the changed selector, then bind Y. Execute callbacks in reverse order. Check X, Y and a fresh call explicitly selecting the old reference.
2. Interleave two instances of the same counter with different numbers of deliveries. Drain only one. Check both final values, independent events, and the unchanged operator drain.
3. Attach a conflicting global selector after publishing the mode. Test admission again. Exercise an unknown hook, an invalid action, a malformed named event and a duplicate program name.
4. Fill exactly the existing event capacity, then emit one additional record. Confirm one lost event and an intact aggregate. Finish and drop the request before reading its `request_end` result.
5. Remove a mode during a queued call. Check that the already bound invocation retains its original instructions. Verify the count of published entries after cleanup.

## Later

- Durable catalog recovery requires a versioned checkpoint for permitted model operations.
- Cross-process revision identity requires stable deployment identifiers.
- Concurrent GPU execution needs the separate slot isolation proof described in DC-013.
