---
Title: Implementation guide for programmable orchestration and inference functions
Ticket: DC-021
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http.rs
      Note: Generation protocol
    - Path: repo://tools/decoding-compiler/programs.mjs
      Note: Compiler entry points
ExternalSources: []
Summary: Compile typed inference functions and run sequential, version-pinned requests with conditional mode selection, bounded retries and checked return objects.
LastUpdated: 2026-12-20T11:02:27.967628116-05:00
WhatFor: Implementation, training and independent review of DC-021
WhenToUse: Before editing or validating this part of programmable inference
---

# Writing inference functions that return text, program results and usage

A code generation client asks Qwen4 for a Rust implementation. The caller wants the source text, the number of speculative proposals that matched the target and the output token count. It may need a second request to review the draft. A single response contains several kinds of information, and each comes from a different component of the engine.

DC-021 proposes an *inference function*, a named operation that accepts typed inputs, runs one or more inference requests and returns an object with declared fields. The function runs on the client. Its individual requests select installed inference modes on the server. This division lets a function use the measured behavior of one completed request to choose how the next request runs.

The source baseline is `d5e4754`. The existing hook implementation and the observations in the next section are available at that revision. The language, client and mode interfaces below describe coordinated work in DC-017 through DC-021. The example events and output values are illustrative unless a measurement is explicitly identified.

## Separate three kinds of output

The draft model suggests a continuation, and the target model checks it. A *token* is one vocabulary entry processed by the model. A *text delta* is a piece of decoded text sent to a client. A *verification round* checks several tokens proposed by a draft model against the target model. These are different units. Counting one cannot generally recover the others.

Read the speculative rows in `ttmp/2026/12/19/DC-015--request-scoped-application-decoding-programs/scripts/spark.txt`. The following counts come from the actual returned strings, delivered ID lists and round counters in that file. The character column counts Unicode code points.

| Response | Characters | UTF-8 bytes | Delivered IDs | Verification rounds |
|---|---:|---:|---:|---:|
| `A` | 1 | 1 | 1 | 0 |
| `{"ok":true}` | 11 | 11 | 6 | 4 |
| `café — 東京` | 9 | 16 | 14 | 12 |

The first token can be selected immediately after the model processes the prompt. It needs no verification round. A Unicode character may span multiple tokens. In the tool case in the same log, the verifier reported one more output position than the worker delivered. An application should obtain text from the text stream, accepted proposal counts from the measuring program and usage from the completion record.

The current implementation already exposes the information needed to understand this separation.

- `crates/inference-programs/schema.json` names the fields of `round_end`, including `width`, `matched`, `produced` and `callback_count`. The corresponding producer in `crates/cuda/src/qwen4_runner.rs` reports each completed round.
- `tools/decoding-compiler/programs/acceptance.ts` observes the number of matches and separately counts produced positions that never reached a callback.
- `Request::queued`, `Request::finish` and `Drop for Request` in `crates/inference-programs/src/lib.rs` bind a session to a request and report its outcome. A request can end through cancellation.
- `chat` in `tools/decoding-compiler/capture.py` reads the existing chat stream and checks for final usage. Its separate operator drain assumes exclusive access. A function used by several clients needs results associated with its own request.

## Write the first function

A *program* executes at a named point, or hook, inside one inference request. A *mode* selects a compatible set of programs. Here is the proposed DC-019 declaration for a measurement program and a mode that uses it.

```text
program AcceptanceMetrics {
    counter evaluated
    counter accepted

    on round_end(r) {
        evaluated += r.width
        accepted += r.matched
    }

    on request_end(r) {
        return {evaluated, accepted}
    }
}

mode FastCode {
    use AcceptanceMetrics
    output text stream
    output metrics final
}
```

`evaluated` counts physical verification rows. `accepted` counts matched proposals. A block of width eight supplies seven proposals and one initial context position. With two matches, acceptance among proposals is $2/7$ while dividing by all rows gives $2/8$. A program that needs an acceptance rate should accumulate the actual number of proposals as a separate denominator.

The function belongs in the same source file. Its `model` names the loaded server model. A deployment whose model directory is named `q4` should use `"q4"` in the example or omit the declaration to select the server default.

```text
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

`input` is a required string argument. A quoted prompt value is literal. The bare name `input` supplies the caller's string as the entire user message. The runtime never parses that string as language source. For example, a question containing braces or the text `return` remains part of the message.

`generate` submits one request using the preceding mode and ordered prompt. Its default binding is `generation`. `generation.text` means the concatenation of text deltas for that request. `AcceptanceMetrics.result` means the final object published by that program for the same request. `generation.usage` refers to usage on the terminal completion event. The outer `return` names the fields the application will receive.

For an illustrative one-round reply, a caller could receive the following object.

```json
{
  "text": "fn f() {}",
  "metrics": {"evaluated": 8, "accepted": 2},
  "usage": {
    "prompt_tokens": 24,
    "completion_tokens": 4,
    "total_tokens": 28,
    "cached_tokens": 0
  }
}
```

A first draw followed by two matched proposals and one target correction accounts for four generated IDs. Eight verification rows were evaluated, even though the request used only part of the block. The example illustrates accounting. The token counts are hypothetical.

## Where each part runs

The existing `tools/decoding-compiler/programs.mjs` parses restricted TypeScript and emits checked instructions. The new DC-019 compiler shares the underlying instruction format and supplies a parser for the dedicated language. DC-021 should reuse that parser's token cursor. Handing the source to a JavaScript or Python evaluator would grant the source access to the authoring process and would make the supported execution paths difficult to determine.

```text
Authoring machine
    source declarations
          |
    inference.mjs + functions.mjs
          |
    document {programs, modes, functions}
          |
          +--- programs and modes ---> server registry
          |                                  |
          |                        installed mode revisions
          |                                  |
Client    v                                  v
    Functions(client, document, pins) <------+
          |
    call with named inputs
          |
    Client.infer(mode = exact revision, messages, ...)
          |
Server    v
    POST /v1/infer -> execute one inference
          |
    events for this invocation
          |
Client    v
    complete a generation -> next step or return object
```

DC-017 installs programs and versioned modes. DC-018 provides the Python SDK and the stream from `POST /v1/infer`. DC-019 supplies the compiler entry point. DC-020 owns scheduling and reuse of model state. The function runner makes no assumptions about whether the next request will reuse a previous prompt.

The simplest implementation for one application is a Python call to `Client.infer` followed by a loop collecting fields. A second application would repeat result validation, revision binding and retry decisions. A small declarative function lets the compiler check those references once and lets applications share a single runner. Executing the whole sequence on the server would require new scheduling, authorization and cancellation semantics for groups of requests. Each step here uses the existing request interface.

### Client API

Compile on the trusted authoring host with `node tools/decoding-compiler/inference.mjs code.infer > code.json`. The proposed Python usage assumes `tools/decoding-compiler` is on the import path and the application already has its server address and credential.

```python
import json
from pathlib import Path
from infer import Client
from inference_functions import Functions

document = json.loads(Path("code.json").read_text())
client = Client(base_url, token)
pins = client.install(document)
functions = Functions(client, document, pins)
reply = functions.call("GenerateCode", input="Write a Rust identity function.")
print(reply["text"])
print(reply["metrics"]["accepted"])
```

A *pin* is an exact mode revision returned by installation, for example `{"FastCode": "FastCode@7"}`. Capture a copy of the mapping for the function runner. A bare mode name could change meaning between two requests after an operator update. Every request and every retry in this runner uses the captured pin. If the server can no longer supply that revision, propagate the failure. Installing again is an explicit application action.

Installation handles the server-side declarations. The `functions` entries stay with the client. Credentials belong to `Client`. They are absent from source, compiler output and prompt construction.

## Compile names, types and result paths

The supported source consists of finite, straight-line sequences of `use`, `prompt` and `generate` groups with one final object return. Inputs are named strings. Prompt roles are `system`, `user` and `assistant`. Values are literal strings, input names or earlier generated text. A generation requires a positive integral `max_tokens` and may supply a temperature and a nonnegative integral retry count. A model name is optional. In a group the mode can be fixed or selected by one numeric comparison against a previous result. Each generation binds a fresh name. The single unnamed generation takes the name `generation`.

The proposed parser in `tools/decoding-compiler/functions.mjs` exports two functions.

- `parseFunction(p)` consumes the declaration after the shared parser has consumed `inference`. Use `p.id()`, `p.string()`, `p.number()`, `p.take(token)` and `p.expect(token)`. Parse an identifier path as identifiers separated by dots. Use `p.error(message)` for syntax errors at the current source location.
- `validateFunctions(functions, modes, programs, specializedNames)` runs after the compiler has collected the declarations. Resolve references against the logical mode and program names, then record the program names actually installed in each branch. This order permits a mode declared later in the file.

A *specialization* is a compiled copy of a program with a particular set of mode parameters. Two modes can select different copies while exposing the same logical program name in the source. Use the compiler's mapping `specializedNames[mode][logicalName]` to relate an event's installed name to the logical reference. Inferring the logical name by stripping a suffix could conflate distinct declarations.

At runtime, look up `step.programs[chosenMode]` and read the result for each required installed name. For example, if the mapping contains `{"AcceptanceMetrics": "AcceptanceMetrics__2"}`, then the event naming `AcceptanceMetrics__2` supplies the value stored under `AcceptanceMetrics`. A different generation has its own dictionary.

The compiler should lower the first example to a data record like this one. The result type names describe runtime values. `usage` has the four integer fields shown above. The mode map identifies the program expected on the wire for this step.

```json
{
  "name": "GenerateCode",
  "inputs": {"input": "string"},
  "model": "qwen4",
  "steps": [{
    "name": "generation",
    "mode": "FastCode",
    "programs": {"FastCode": {"AcceptanceMetrics": "AcceptanceMetrics"}},
    "messages": [
      {"role": "system", "literal": "You are a Rust programmer."},
      {"role": "user", "ref": "input"}
    ],
    "parameters": {"max_tokens": 2048, "temperature": 0.6},
    "retry": 0
  }],
  "return": {
    "text": "generation.text",
    "metrics": "generation.AcceptanceMetrics.result",
    "usage": "generation.usage"
  },
  "returns": {
    "text": "string",
    "metrics": {"evaluated": "number", "accepted": "number"},
    "usage": "usage"
  }
}
```

The compiler infers the return type from each selected path. DC-019 supplies `program.results` and `program.resultTypes` for checking declared result names. A scalar counter supports numeric comparisons. A histogram or a keyed collection is an object. A reference to an undeclared result field cannot be typed. Detect that at compilation and identify the missing field. Reject duplicate names and references to future steps before any request is sent.

The runtime validates named arguments against `inputs` and the projected return values against `returns`. Resolve paths through dictionary keys alone. Reading Python object attributes or evaluating an expression from the document would add behavior outside the language. A successful return of zero is different from the absence of a required result. Substituting zero for missing telemetry would change routing decisions.

## Run two requests in sequence

Suppose the service wants to review a draft with a second request. Add a second mode `Review`. For this exercise the second mode counts worker sends so the two modes expose different program results. The example chooses a mode by testing whether any draft proposals matched. This predicate exercises the control path. It makes no claim that speculative acceptance measures code quality.

```text
program Delivered {
    counter sent
    on request_end(r) {
        sent += r.sent
        return {sent}
    }
}

mode Review {
    use Delivered
    output text stream
    output metrics final
}

inference ReviewCode(input: string) {
    use FastCode
    prompt { user input }
    generate draft {
        max_tokens = 64
        retry = 1
    }

    use if draft.AcceptanceMetrics.result.accepted > 0
        then FastCode else Review
    prompt {
        system "Review this Rust draft for correctness."
        user draft.text
    }
    generate final {
        max_tokens = 128
    }

    return {
        draft: draft.text,
        review: final.text,
        accepted: draft.AcceptanceMetrics.result.accepted,
        review_usage: final.usage
    }
}
```

The predicate compares the counter with zero because the question is whether any proposal matched. A value of two selects `FastCode`. A value of zero selects `Review`. The next step receives only its explicit messages. Here the second prompt contains its own instruction and the draft text. The caller's original request remains available through `input` if the author wants to include it.

For this conditional, lower `step.mode` to `{"ref":"draft.AcceptanceMetrics.result.accepted","op":">","value":0,"then":"FastCode","else":"Review"}`. The runtime compares the numeric field with the literal using the named operator. Both branches provide text and usage. A return expression that reads `final.AcceptanceMetrics.result` additionally requires both modes to provide compatible results from that program. Checking just the first mode would defer a predictable failure until a particular input selected the other branch.

```text
input -> FastCode@7 -> completed draft
                            |
                    accepted > 0
                      /       \
                    yes        no
                     |          |
                 FastCode@7  Review@3
                      \        /
                    final.text and final.usage
                            |
                  project the return object
```

The source gives a bound on requested work without examining a prompt. The first request allows 64 output positions and one retry. The second allows 128 positions and no retries. At most three attempts can be submitted, requesting at most $2 \times 64 + 128 = 256$ output positions in aggregate. A retry count is the number of additional attempts, with zero as the default. These limits are illustrative choices for a short draft and a longer review. The bound excludes input processing and speculative rows. A host that needs a lower resource budget can check the sum before invoking the function.

## Turn an event stream into a completed generation

`tools/decoding-compiler/inference_functions.py` should call `Client.infer` in `tools/decoding-compiler/infer.py` once per attempt. The SDK owns HTTP, authorization and Server-Sent Events decoding. It yields dictionaries with `type`, invocation `id` and sequence `seq`. Keep the collection state local to this attempt.

| Event | Function action |
|---|---|
| `inference.start` | Associate the stream with this invocation. |
| `text.delta` | Append the `text` field without adding separators. |
| `program.event` | Treat `channel` and `value` as intermediate observations. |
| `program.result` | Save the final `value` under its program name. |
| `inference.complete` | Take the final `usage` and finish the generation. |
| `inference.error` | Stop the function and report the failed step. |

Receiving the final program value does not establish completion. The transport can still close before usage arrives. Only a completed generation is visible to the next step. The SDK and runner should check the stream once between them, including one invocation identity, ordered events, a terminal completion and the referenced results. A missing terminal record means the partial reply cannot satisfy the function's return type.

```text
bindings = checked named inputs
for step in function.steps:
    mode = evaluate fixed or conditional use against bindings
    messages = materialize literals and references
    pin = installed revision for mode
    for attempt in 0 through step.retry:
        create empty collection for this attempt
        try:
            stream = client.infer(mode=pin, messages=messages,
                                  model=function.model,
                                  parameters=step.parameters)
            for event in stream:
                mark stream started
                collect the event by its type
            require successful completion and referenced results
            bind step.name to the completed generation
            break
        on TransportError:
            if any event arrived or attempts exhausted:
                propagate the failure
        finally:
            close any stream opened by this attempt
return checked projection of function.return from bindings
```

Retry only an SDK `TransportError` before receiving any event, including `inference.start`. A malformed result, HTTP rejection or `inference.error` is a different failure. Retrying a partially received stream could mix two invocations. Always reuse the same messages, parameters and mode pin for an allowed retry. A failure before the first event still leaves uncertainty about work already done on the server. This mechanism cannot establish exactly-once execution.

For example, the SDK may fail to connect on the first attempt for `draft`. The second attempt obtains ID `a` and succeeds. The review uses that completed text. If the first attempt instead yields `inference.start` followed by one text delta and a disconnect, the function stops immediately. It cannot use the fragment as the review prompt.

### Cancellation between operations

Allow the caller to supply `Functions(client, document, pins, cancelled=stop.is_set)` where `stop` is a Python `threading.Event`. A callback on the runner keeps this control separate from the function's named inputs. Check it before each attempt, when processing an event and before returning. If cancellation has been requested, raise `concurrent.futures.CancelledError` and close the iterator. This releases the HTTP response through the SDK's cleanup path and prevents further calls. The callback cannot interrupt an already blocked socket read. The SDK's transport timeout still applies during that interval.

## Implementation and verification

Start with the smallest source example and check the compiler output before adding a server dependency. Then run the client against deterministic event sequences. The final experiment should use the real SDK and an isolated server.

1. Add the two compiler exports and connect them to `tools/decoding-compiler/inference.mjs`. Test the exact `GenerateCode` declaration, a later mode declaration, both branches, unknown names, duplicate bindings, a histogram comparison and a result available on only one branch.
2. In `tools/decoding-compiler/inference_functions.py`, implement the argument check, dictionary path lookup, stream collection, retry loop and return projection. Use a small test client whose `infer` method yields the same event dictionaries as the SDK. Record each submitted request to check the actual pin, model, message order and generation parameters.
3. Split a reply across two text deltas with an intermediate `program.event`. Assert that the text joins without separators and the final metrics come from `program.result`. Exercise zero counters, a missing result, an unexpected invocation change, a missing completion, an explicit error and a transport failure before and after the first event. Cancel between two deltas and verify that the iterator closes and no review is attempted.
4. Run a conditional example twice with counters zero and two. Confirm both branch pins and verify that only completed draft text reaches the second request. Replace the current mode while the runner still holds the first pins. Verify the runner never changes its request to the unpinned name.
5. On the Spark, compile and install the document through `Client.install`. Run a one-step call and a two-step call. In the test harness, capture the IDs on `inference.start` and compare each step with `client.invocation(id)` where available, recording the selected revision, usage and reported program results. Keep synthetic prompts and omit credentials. Record measurements and any unexpected behavior in the ticket diary.

A successful experiment should establish that the caller obtains the intended values for each invocation, that no intermediate event is mistaken for a final result and that the number of calls stays within the source bound. Changing which mode reviews a draft does not demonstrate a quality gain. A quality study needs an independent correctness criterion, such as a fixed set of Rust tasks and their tests.

## Later

- Function calls inside other functions would need a call graph and a combined work bound.
- Parallel steps would need explicit rules for joining results, cancellation and resource allocation.
- Resuming interrupted streams would require server support for identifying and replaying previously delivered events.
- Learned routing policies would need labeled workloads and comparisons against fixed-mode baselines.
