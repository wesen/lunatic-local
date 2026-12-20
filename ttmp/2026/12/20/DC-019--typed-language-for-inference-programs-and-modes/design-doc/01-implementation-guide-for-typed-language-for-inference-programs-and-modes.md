---
Title: Implementation guide for typed language for inference programs and modes
Ticket: DC-019
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/inference-programs/schema.json
      Note: Hook schema
    - Path: repo://tools/decoding-compiler/programs.mjs
      Note: Existing handler compiler
ExternalSources: []
Summary: Compile typed inference programs, measurements and mode bindings into checked handler artifacts and a deployment document.
LastUpdated: 2026-12-20T11:02:27.744717744-05:00
WhatFor: Teach a contributor how to connect source declarations, typed fields, specialized handlers and per-request results.
WhenToUse: Read before implementing the authoring compiler and its DC-017, DC-018 and DC-021 integration.
---

# Writing a typed inference program and composing a mode

A developer wants to serve code completions under an adaptive verification policy, count the work done by the model and receive an event whenever all draft proposals fail. The policy needs the previous round's match count. The event needs several fields from the current round. The final answer needs aggregates over the whole request. These values become available at different times. This guide shows how to express those dependencies in a source file and compile them into instructions the inference engine already understands.

The starting checkout is `d5e4754`. The restricted TypeScript compiler, Rust interpreter, operator interface and CUDA observation points described below exist at that revision. The `inference` source language, document compiler and integration with DC-017, DC-018 and DC-021 describe the work to implement.

## 1. Follow one request through the system

A **program** contains declarations and handlers. Each handler runs at a named point in inference called a **hook**. A **mode** selects the programs that should run together. An **inference function** describes a higher-level operation that constructs a prompt, invokes a mode and returns selected results. The language compiler runs on the authoring host. The client installs its JSON output. The server validates the supplied definitions, resolves a mode at admission and invokes the selected handlers as the request progresses.

```text
source document                    authoring host
       |
lexical scanner -> parser -> typed declarations
       |                           |
       +-- mode bindings ----------+
                    |
             specialize programs
                    |
        Compiler Toolkit operations
                    |
          JSON deployment document
                    |
              client.install
                    |
          Rust admission checks            server
                    |
          request pinned to a mode
                    |
   +----------------+------------------+
   |                |                  |
select width     observe round       close request
   |                |                  |
schedule         named event         final metrics
```

A single-slot Qwen4 DFlash2 request supplies the running example. The target has already emitted an anchor token. A width-eight verification consumes that anchor and seven proposed successors. Each agreeing proposal permits another target row to contribute to the selected prefix. The first disagreement supplies a replacement token. If all seven agree, the final prediction supplies a bonus token.

The selector runs before target verification. It can read how many rows are ready, the current proposal confidence when requested, and the match count saved at the preceding resolution. It cannot read the current target's eventual match count. The `round_end` handler runs after resolution and the callback loop. That is where the new match count becomes valid for the next decision. This ordering is the basis for the language's state-access checks.

### Supported domain

The compiler accepts documents containing named programs, modes and inference functions. Program parameters and numeric state use `u32` and `f32` declarations. Programs operate on scalar fields listed in `crates/inference-programs/schema.json` and use the existing bounded selection, observation and transform operations. The examples target one sequential request history per mode invocation. The host owns eligibility, shape selection, device memory and state publication. DC-020 addresses execution scheduling across requests.

The first implementation supports numeric records with named fields, counters, indexed counters and histograms, and final results selected from those aggregates. The currently proposed deployment format associates one event schema with each emitting hook of a program. Several branches can emit that same schema. Distinct payload layouts on one hook would need a discriminant in the emitted record. Keep those cases for a later wire-format change.

Inference functions use the prompt, generation and return syntax defined by DC-021. Their inputs can include strings. Strings in prompts and channel names are distinct from numeric registers in inference handlers. User-supplied JavaScript, module imports, dynamic property access, loops and calls to arbitrary host functions are outside this grammar.

## 2. Read a complete document

The following document includes the selector, an observation program and a sampling transform. The widths and thresholds demonstrate program behavior. They are tunable parameters of the example, with no claim of optimality.

```text
program AdaptiveSpeculation {
  param threshold: f32 = 1.6
  state last_matches: u32 = 0
  state rounds: u32 = 0

  on select_verify_width(r) {
    if r.has(16) { return pick(16) }
    if rounds > 0 && last_matches == 0 {
      return pick(4)
    }
    if r.confidence < threshold { return pick(4) }
    return native
  }

  on round_end(r) {
    last_matches = r.matched
    rounds += 1
  }
}

program AcceptanceMetrics {
  counter evaluated
  counter accepted
  histogram latency_by_width(width: u32)

  on round_end(r) {
    evaluated += r.width
    accepted += r.matched
    latency_by_width[r.width].observe(r.elapsed_us)
    if r.matched == 0 {
      emit rejection {
        position: r.position,
        width: r.width,
        elapsed: r.elapsed_us
      }
    }
  }

  on request_end(r) {
    return {evaluated, accepted, latency_by_width}
  }
}

program CodeSampler {
  on before_sample(s) {
    s.top_k(16)
    s.top_p(0.95)
  }
}

mode FastCode {
  use AdaptiveSpeculation(threshold = 1.5)
  use AcceptanceMetrics
  use CodeSampler
  output text stream
  output rejection stream
  output metrics final
}

inference GenerateCode(input: string) {
  model "qwen4"
  use FastCode
  prompt {
    system "You are a Rust programmer."
    user input
  }
  generate {
    max_tokens = 2048
    temperature = 0.6
  }
  return {
    text: generation.text,
    metrics: AcceptanceMetrics.result,
    usage: generation.usage
  }
}
```

The three programs have different effects. `AdaptiveSpeculation` proposes a schedule. `AcceptanceMetrics` observes resolution and accumulates counts. `CodeSampler` changes the distribution from which the target draws. To test output preservation when scheduling changes, keep the sampler fixed on both sides of the comparison. A changed sampling transform defines a different reference distribution.

The source separates deployment-time parameters from generation-time settings. `threshold = 1.5` specializes the program when the compiler resolves `FastCode`. The generation's `temperature = 0.6` is a request parameter. It travels through the inference-function plan to the serving API. Changing a decoding temperature should not require recompiling a verification rule.

### Derive one event and one result by hand

Consider two illustrative rounds. In the first decision there are eight ready rows, the confidence score is 1.8 and the native choice is eight. Both state locations start at zero. The first state-dependent condition fails because no round has finished. Confidence exceeds the bound 1.5, so the program delegates to native.

Suppose the target matches no candidates at position 38. It advances by one and produces one token. The observation handler adds eight to `evaluated` and zero to `accepted`. With a measured duration of 30,000 microseconds the histogram receives one observation at width eight and duration 30,000. The emitted payload has values `[38, 8, 30000]` in that order.

```text
                 first resolution     second resolution
position                38                    39
width                    8                     4
matched                  0                     2
elapsed_us           30000                 24000
saved rounds             1                     2
saved last_matches       0                     2
evaluated total          8                    12
accepted total           0                     2
```

At position 39, assume eight rows are ready again. The program requests four because `rounds > 0` and the last match count was zero. Two matches at width four produce three predictions. The second observation does not emit a rejection. The final histogram has one entry at each of the two width and duration pairs. The accumulated value `accepted = 2` counts matches. It excludes the two correction or bonus predictions. Calling this a four-token acceptance count would conflate work and output.

## 3. Reuse the compiler and runtime

Start in `tools/decoding-compiler/programs.mjs`. Its exported `compile(source, name)` parses restricted TypeScript, checks a handler's field names and constructs a Compiler Toolkit intermediate representation. An intermediate representation, or IR, records operations and dependencies before they are encoded for execution. The existing builder creates operations for field reads, constants, binary expressions, state loads and stores, branches, actions and records. `tk.std.verifySSA` checks the resulting references before the emitter assigns registers and patches jump destinations.

The simplest authoring option would retain the TypeScript examples and ask users to assemble mode and result metadata by hand. Every event would then depend on a second manually maintained list of field names. A change in the source could silently change the meaning of a positional payload. The dedicated syntax makes the emitted expressions and their labels part of one declaration.

Use a shared handler builder in `programs.mjs`. Extract the existing module creation, verification and emission into a helper such as `compileHandler(hook, shadow, build)`. The existing TypeScript visitor and the new document parser should both call that helper. Keep one implementation of the bytecode emitter. Generating JavaScript text and evaluating it would add a path to host execution that the current parser deliberately avoids.

### The first two implementation probes

At the starting revision I exercised `typescript` 5.9.3 already installed under `tools/decoding-compiler`. `ts.createScanner` returned the individual tokens of a program declaration, including source offsets. A direct scan split `>=` into `>` and `=`. Calling `reScanGreaterToken()` on a greater-than token produced the intended `>=` token. The same probe recognized `&&` and `!=`. Use the scanner rather than a character splitter that would mishandle comments, strings and multi-character operators.

I also compiled an equivalent TypeScript handler with the current `compile` API. The emitted sequence for `evaluated += r.width` was as follows.

```text
const      register 0, value 0
field      register 1, name "width"
add        map "evaluated", key register 0,
           increment register 1
```

The histogram update read width and elapsed time before emitting `histogram` with those two registers. The conditional rejection read position, width and duration and emitted registers zero through two. This verifies the existing numeric operations. The new work is to preserve source types, names and mode references through that same lowering.

## 4. Implement parsing, checking and specialization

Use `tools/decoding-compiler/inference.mjs` as the proposed module and command-line entry point. Read the file as data. Keep source positions on declarations and statements through checking so an error names the offending input line. A parser consumes the source according to a grammar. A separate resolution pass connects names after declarations are known. This permits a mode to refer to a program declared later in the file.

```text
document    := (program | mode | inference)*
program     := "program" name "{" member* "}"
member      := parameter | state | aggregate | handler
handler     := "on" hook "(" binding ")" block
block       := "{" statement* "}"
statement   := assignment | observation | conditional
             | action | event | transform | result
mode        := "mode" name "{" (use | output)* "}"
use         := "use" name [ "(" bindings ")" ]
output      := "output" name ("stream" | "final")
```

A recursive expression parser should bind multiplication more tightly than addition and subtraction. Comparisons yield a condition. Conjunction and disjunction combine conditions. Parentheses change grouping. A numeric value used as an implicit condition should produce a source diagnostic. Lower a conjunction into conditional branches so the right operand is evaluated only when the left operand succeeds. The interpreter already represents `jump_false` and forward `jump` instructions.

### Establish the symbol tables

A program symbol table records parameters, request state and aggregate names. A hook adds its event binding to that scope. Resolve a member such as `r.matched` against the selected hook's schema. `round_end` provides that field while `select_verify_width` does not. A typo such as `r.match` should fail at its source location with a message such as `round_end has no field match`.

Use the existing language concepts wherever they coincide with the declared operations.

| Source form | Existing operation or contract |
| --- | --- |
| `param threshold: f32 = 1.6` | Bind a numeric constant for one specialization. |
| `state rounds: u32 = 0` | Load and store the named scalar in the request frame. |
| `counter evaluated` | Use the scalar counter's zero key. |
| `map widths(width: u32)` | Index counter increments by a numeric key. |
| `latency_by_width[k].observe(v)` | Record a keyed histogram sample. |
| `r.has(16)` | Test readiness in a verification-width selector. |
| `return pick(4)` | Propose a legal action literal to the engine. |
| `return native` | Delegate the decision. |
| `emit rejection { ... }` | Emit positional scalar values plus a checked channel description. |
| `return {evaluated, accepted}` | Declare the request aggregates to expose at completion. |

An unsigned parameter must be an integer in the 32-bit unsigned range. A floating parameter must round to a finite single-precision value. The runtime loads constants as `f32` and interprets scalars as `f64`. The distinction is observable. The scanner probe's `Math.fround(1.6)` returned `1.600000023841858`. A large unsigned constant can lose low bits if it is first rounded to `f32`. Emit an exact sum of its high 16 bits multiplied by 65,536 and its low 16 bits when one constant cannot represent the value. Both halves and the power of two are exactly representable in the existing constant format.

Request state already defaults to zero. Put nonzero initializers in a `request_start` handler ahead of user statements so that a new snapshot receives each initializer once. Check assignments against their declared types. Counters accept unsigned integer increments. The runtime's aggregate maps independently enforce nonnegative, exactly representable integer keys and increments and expose saturation and dropped updates. The source types do not change the underlying numeric interpreter into a wrapping integer machine.

### Check effects and finite budgets

The Rust rules in `crates/inference-programs/src/lib.rs` remain authoritative. Mirror them at the source location where practical.

- A bundle may publish shared scalar state at `request_start` and `round_end`. The width selector and completion handler can read it. A tentative verification observation cannot write into the next width decision.
- `before_sample` and `before_route` use the existing pure transform operations. Their tentative execution must not modify counters, emit public records or change shared state. The sampler example uses the current top-k and nucleus transforms.
- Reject duplicate handlers for one hook and conflicting active decision owners within a mode. Shadow decisions remain observations. Check action names against the hook-specific menu. The engine still decides whether a requested shape is available at this position.
- Enforce the current 32-register limit, the aggregate limit of 256 instructions and the 65,536-byte serialized artifact limit. A mode must fit the engine's attachment budget. These values follow the existing interpreter limits in `crates/inference-programs/src/lib.rs`.

A named return of aggregates is metadata. A handler containing only that declaration need not generate an empty instruction stream. An ordinary final handler can still emit scalar observations before the return. Preserve the source names in the result metadata. The runtime identifies histogram submaps as `latency_by_width[8]`, with observed durations as keys. A final result selecting `latency_by_width` must include its width-indexed submaps.

### Bind a program more than once

Resolve each `use` against the parameter declarations. Apply defaults, check the supplied types and form a canonical key from the program identity and the ordered bound values. Repeated uses with equal values can share one compiled definition. Another mode that requests `threshold = 1.9` needs distinct constants. Give that specialization its own collision-free deployment name and keep a mapping from the logical name in each mode to the actual deployed name.

```text
for mode in declarations
    for use in mode
        values = check_and_bind(defaults, use.arguments)
        key = (program, values in declaration order)
        if key has no artifact
            compile handlers using these constants
            assign a unique deployment name
        record the deployment name for this mode
    check action ownership and declared outputs
resolve function references using the mode bindings
```

Specializing on the authoring host avoids adding parameter lookups to every hot-path invocation. A runtime parameter store would help workloads that change thresholds on every request. Here the mode fixes the parameter set and the engine can reuse the resulting immutable instructions.

## 5. Define the boundary with the client and server

The document contains three arrays. Each program carries its verified-format artifact, event schemas and requested result names. Each mode lists actual program names. Each function carries the plan defined in DC-021. The following fragment shows the metadata associated with the example's observation program. The actual document also carries the compiler-generated `artifact` object.

```json
{
  "name": "AcceptanceMetrics",
  "events": {
    "round_end": {
      "channel": "rejection",
      "fields": ["position", "width", "elapsed"]
    }
  },
  "results": ["evaluated", "accepted", "latency_by_width"],
  "result_types": {
    "evaluated": "counter",
    "accepted": "counter",
    "latency_by_width": "histogram"
  }
}
```

The optional `result_types` object records whether each exported aggregate is a `counter`, `map` or `histogram`. Emit it even for a program whose measurement condition may be false on all rounds. The type allows the server to represent an empty result correctly before a single update has been observed. The loader checks the declaration against the instructions.

The field order is the order used by `emit`. For a given hook, verify that every branch emits the same ordered names and compatible numeric fields. The runtime receives numeric payloads and ordered field names. Source-level types guide compilation. A client can reconstruct a dictionary by pairing the payload with those names. Check the arity before pairing so a malformed event cannot silently lose a value.

In the current document contract, `output` declarations assert that a channel is available from the mode. Text is supplied by generation, the rejection stream by the observation program, and final metrics by named results. The compiler checks these declarations and emits the resolved program list. An output declaration does not grant server-side permissions. The example requires an operator-authorized mode that permits both the selector and the sampling transform.

DC-017 owns resident definitions and mode admission. DC-018 owns request-specific event delivery and final aggregate representation. These must isolate concurrent requests even when several use one resident program. The historical operator counters in `Registry::inspect` accumulate across a revision. Taking their difference around a concurrent call would include other requests' updates. DC-019 therefore declares what to return and leaves request accounting to the serving layer.

DC-021 supplies `parseFunction(cursor)` and `validateFunctions` in `tools/decoding-compiler/functions.mjs`. Invoke the parser after consuming `inference`. The shared cursor exposes the current token and line, conditional and required token consumption, identifiers, strings, numbers and source errors. Give the function validator the logical modes, result types and per-mode specialization map. A reference such as `AcceptanceMetrics.result` must resolve to the installed definition in the selected mode. Keep the ordinary handler interpreter independent of prompt construction and generation orchestration.

## 6. Verify each boundary

From the repository root, establish the starting behavior with the existing tests. Install the parser dependencies as described in `tools/decoding-compiler/PROGRAMS.md` and initialize `tools/compiler-toolkit` first.

```sh
node tools/decoding-compiler/programs.test.mjs
cargo test --locked --offline -p inference-programs
```

Add the document example and compiler tests alongside the existing tools. Use the proposed authoring interface to produce a document for installation.

```sh
node tools/decoding-compiler/inference.test.mjs
node tools/decoding-compiler/inference.mjs \
  tools/decoding-compiler/programs/code.inference \
  > /tmp/code.json
```

The client loads that JSON document with `Client.install(document)`. On the authorized test service, use `Client.infer` with the selected mode, chat messages and generation settings. Keep the test's operator credentials and private prompt data out of the deployment artifact and recorded evidence.

1. Compare an existing TypeScript counter with the equivalent declaration using the dedicated syntax. Check compiled operations, then execute the emitted artifact with the existing Rust interpreter. The two-round example gives an independent expected count and event order.
2. Compile two modes with the same parameters and a third with a different threshold. Check the number of distinct artifacts, the selected constants and every function result reference. Confirm a fresh request starts with zero history.
3. Test invalid source inputs. Include an unknown field, a fractional unsigned parameter, two active width selectors, a malformed result reference, and a tentative state write. Attempt a JavaScript call and require a parser diagnostic. Input text must never execute.
4. Exercise register exhaustion, the combined instruction ceiling and a malformed JSON artifact sent directly to the Rust loader. Server-side validation must remain effective even when the authoring compiler is bypassed.
5. Run the same greedy prompt with and without the observer, keeping the sampler and selector fixed. Compare delivered IDs, widths, event values and final aggregates. Confirm concurrent clients cannot see another request's counts. Record timings separately from the semantic checks.

## Later

- Multiple unrelated named records on one hook need a channel discriminator in the event format.
- Runtime mutation of program parameters needs a request-scoped parameter representation and admission rules for each value.
- Device activation descriptors remain under the existing operator-controlled model policy. A public source form would need equivalent authorization and model binding.
- General-purpose executable extensions would require a different isolation and resource contract. The finite handler language already expresses the scheduled decisions and measurements in this example.
