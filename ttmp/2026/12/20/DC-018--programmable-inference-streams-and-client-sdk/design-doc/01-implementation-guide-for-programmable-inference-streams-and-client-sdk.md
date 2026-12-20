---
Title: Implementation guide for programmable inference streams and client sdk
Ticket: DC-018
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/main.rs
      Note: Operator configuration
    - Path: repo://crates/serve/src/http.rs
      Note: Admission and streaming
    - Path: repo://crates/serve/src/lib.rs
      Note: Generation queue and finalization
ExternalSources: []
Summary: Serve authorized, multiplexed text and program streams through the generation queue and a Python client.
LastUpdated: 2026-12-20T11:02:27.779137223-05:00
WhatFor: Implementation, training and independent review of DC-018
WhenToUse: Before editing or validating this part of programmable inference
---

# Programmable inference streams and client SDK

## What an invocation owns

An invocation is one submitted generation together with its selected programs and their outputs. A normal text client can consume only the decoded text. A measurement client can instead consume rejection events, latency histograms and the terminal usage record from that same request. The interpreter runs in the server process. Program authoring and orchestration run in client tools. This boundary lets an operator inspect and authorize the exact artifacts the model worker will execute.

The initial execution domain is the single-slot Qwen4 CUDA safetensors runner with text prompts, explicit mode or operator-selected programs, streaming output, and ordinary numeric sampling parameters. Use a local loopback listener and an operator-supplied access file. Existing endpoints retain their current behavior. No inference endpoint evaluates user-provided shell, Python or JavaScript source. Model support must be checked before claiming that a particular hook is active. A hook related to speculative verification only runs when verification actually occurs.

### Read these files first

- `crates/cli/src/main.rs` parses server flags, starts operator control and loads the model. Set up access before model initialization so activation registration sees the same registry.
- `crates/serve/src/http.rs` defines `SrvCtx`, `handle_request`, `prepare_prompt`, `requested_sampling`, `resolve_max_new` and `enqueue_prepared`. Reuse the existing tokenizer, stop IDs, limits and scheduling path.
- `crates/serve/src/lib.rs` defines `QueuedGenReq` and `drain_generation_queue`. The worker serializes access to model state. Look at the token sender and cancellation checks before editing completion behavior.
- `crates/inference-programs/src/lib.rs` owns `Request` and its bound `Session`. The terminal observation occurs on destruction. DC-017 adds the resident catalog, private event drains and typed result projection.
- `crates/inference-programs/schema.json` defines the numeric fields that can be observed at each hook. For example `round_end.matched` and `delivery_id.token_id` measure different stages of the algorithm.
- `tools/decoding-compiler/programs.mjs` emits the existing artifacts. DC-019 will also emit a deployment document with per-hook output labels. The new `tools/decoding-compiler/infer.py` consumes the document.

## Network contract

Enable the service explicitly with `--inference-access FILE`. The file contains an `operators` list of lower-case SHA-256 digests of bearer tokens, a `clients` object keyed by digest with lists of permitted mode names, and a positive `capacity` chosen by the operator. Keep the file private. The SDK transmits a bearer token in the Authorization header. The operator may publish programs and modes and run ad hoc experiments. A client can use only granted names. Bind retained results to caller identity. A mode grant does not imply permission to read another caller's results.

The simplest option is the existing local operator socket. Its administrative drain returns process-wide records and has no per-client stream identity. Extending the HTTP generation path instead permits request admission, client cancellation and output transport to refer to the same invocation. Keep the socket available for global policies and independent observation.

| HTTP resource | Meaning |
|---|---|
| `POST /v1/programs` | Register one definition containing name, artifact and optional output metadata |
| `POST /v1/modes` | Publish a name with an ordered array of registered references |
| `GET /v1/programs`, `GET /v1/modes` | Inspect resident revisions within the caller's permissions |
| `DELETE /v1/programs/{ref}`, `DELETE /v1/modes/{ref}` | Retire an exact revision under operator control |
| `POST /v1/infer` | Bind a generation, enqueue it and return an SSE stream |
| `POST /v1/modes/{name}/warmup` | Run an operator generation through the same path to populate compatible caches |
| `GET /v1/invocations/{id}` | Inspect a retained result under the identity that owned it |

For example, given the returned reference `Acceptance@4`, publish the following object. The numbers in this chapter illustrate one possible installation.

```json
{"name":"FastCode","programs":["Acceptance@4"]}
```

If publication returns `FastCode@5`, submit this request. The same invocation can use `messages` containing text system and user turns in place of `input`. The SDK should support top-level generation options as well as the nested parameter object.

```json
{
  "model": "qwen4",
  "mode": "FastCode@5",
  "input": "Write a Rust function to count set bits.",
  "parameters": {"temperature": 0.6, "max_tokens": 96},
  "stream": true
}
```

The example output limit is a workload choice. Admission must use the actual model context and tokenized prompt length. An operator may replace the mode field with `programs` containing registered references or inline definitions. Inline programs receive the same verification and private accounting as installed programs. Their lifetime is one invocation. An experiment must not publish a new global attachment implicitly.

## Follow one request through the server

```text
HTTP task                    generation worker
---------                    -----------------
authenticate + authorize
prepare prompt
pin mode and outputs
enqueue Request -----------> wait for engine
send inference.start         enter request session
                             prefill + decode
read token IDs <------------ deliver token
drain named events <-------- record into private stats
                             finish and drop Request
read final statistics <----- signal worker completion
store bounded summary
send inference.complete
```

Use the generation queue already shared by chat and responses. A second engine lock acquired in the HTTP handler could block all admission while a long generation is running. Bind before enqueue so a publication during that wait affects only later calls. Keep an output handle in the streaming task. The worker owns the request object until the last lifecycle observation.

```text
handle_infer(body, principal):
    selection = authorize(principal, body)
    prompt, sample, limit = prepare_using_existing_helpers(body)
    request, outputs = bind(selection, prompt, sample, limit)
    job, ids, completion = enqueue(prompt, sample, request)
    send start(id, pinned_revision)
    while a token is available:
        feed token bytes to incremental decoder
        send any complete text
        drain available private event records
    wait for completion after request destruction
    drain remaining events
    project named results and loss counters
    save caller-owned terminal summary
    send results and terminal usage
```

Observe three distinct boundaries. A numeric token can represent part of a UTF-8 code point. Several tokens can form one text delta. A verification round can accept a prefix of a proposal, so its proposed width cannot be used to compute token usage. Finally, closure of a channel indicates producer lifetime, which may precede the destructor of another field in the same queue element. Signal completion explicitly after `request_end` has run. The worker should also report generation failure independently of a normal short answer.

### Events and terminal records

Use one server-sent events connection. Each JSON data record carries a `type`, a string `id` and a monotonically increasing `seq` local to the invocation. A per-program hook sequence can also reveal dropped records. Transport sequence describes delivery order. It does not establish a causal ordering between GPU work and individual text bytes.

- `inference.start` identifies the resolved mode and its installed revisions.
- `text.delta` carries `text`. Concatenate these strings in sequence order.
- `program.event` carries `program`, `channel` and `value`. For a named rejection channel the value can include position, width and elapsed time.
- `program.result` contains one program's final `value` object and separate loss diagnostics. An absent event stream can coexist with a nonzero count.
- `inference.complete` carries `usage` with prompt, completion, total and cached token counts. Keep worker timing and detailed CUDA diagnostics scoped appropriately. DC-020 uses these measurements for the switching study.
- `inference.error` indicates a failed generation. An incomplete stream must not be presented to the caller as a completed inference.

Use a bounded output channel with cancellation observation. A slow reader can stall its own HTTP task. It cannot be allowed to hold the GPU worker inside an HTTP write. The existing token limit bounds token production. The program event buffer has its own finite capacity. Record losses and show them in the final result. In a prior replay a verbose stream lost 47 records across 303 attempts, while selective emission produced 161 records without loss. Recheck the arithmetic against the interpreter's 256-entry bound. This is why an aggregate must be accumulated inside the hook.

## Implement the Python interface

Use the standard HTTP and JSON facilities so the client can also run directly on the Spark. Resolve returned references when installing a mode. Resolving the original names later would permit another installation to change a document's meaning between its requests.

```python
client = Client(base_url, token)
pins = client.install(document)
for event in client.infer(mode=pins["FastCode"],
                          input="Count set bits in Rust",
                          max_tokens=96):
    if event["type"] == "text.delta":
        print(event["text"], end="")
    elif event["type"] == "program.result":
        metrics[event["program"]] = event["value"]
    elif event["type"] == "inference.complete":
        summary = client.invocation(event["id"])
```

Initialize `metrics` as an empty dictionary in a complete example. The SDK should also expose `programs()`, `modes()` and `warmup(...)`. Close the response when its iterator closes. Separate a transport interruption from a server-reported program error. DC-021 uses that distinction before any event has been received.

## Verification procedure

1. Test authentication, mode scoping, inline restrictions and caller-owned summaries with separate synthetic credentials. Confirm an unauthorized attempt cannot trigger compilation or generation.
2. Exercise the SDK against fixture streams including Unicode fragments, malformed or missing terminal records and early iterator close. Check every emitted sequence number.
3. Start an isolated single-slot server on the Spark after model and memory checks. Keep the existing service running. Compare one fixed greedy prompt under an empty mode and a delivery observer. Compare text and count tokens independently.
4. Run an inline observer, a registered revision and a replaced revision. Confirm that `request_end` contributes before the final result. Check retention after the stream closes and capacity eviction with a small test policy.
5. Submit independent callers concurrently. Check separation, cancellation and queue time. Report per-call latency and total work explicitly. Simultaneous submissions do not establish parallel GPU execution.

## Later

- Binary tensor output needs a distinct size and ownership contract.
- A remotely exposed service needs transport protection and deployment authentication.
- Multiple GPU slots require independent proof of recurrent and KV state isolation.
