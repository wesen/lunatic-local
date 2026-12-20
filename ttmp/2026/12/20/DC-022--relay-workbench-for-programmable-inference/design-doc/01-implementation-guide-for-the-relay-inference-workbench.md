---
Title: Implementation guide for the Relay inference workbench
Ticket: DC-022
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/inference-programs/src/catalog.rs
      Note: Versioned resident catalog
    - Path: repo://crates/serve/src/http.rs
      Note: Chat decoding and request queue
    - Path: repo://crates/serve/src/http/inference.rs
      Note: Current mode-aware stream and authorization
    - Path: repo://crates/serve/src/qwen4_chat.rs
      Note: Tool history and Qwen4 template
    - Path: repo://tools/decoding-compiler/inference.mjs
      Note: Compile a source document
ExternalSources: []
Summary: Edit and reload inference modes while running a scoped coding agent on Qwen4.
LastUpdated: 2026-12-20T13:58:24.572895396-05:00
WhatFor: Design, implementation and verification of the local Relay workbench
WhenToUse: When extending the editor, coding tools, engine integration or inspector
---

# Building a coding workbench around programmable inference

## Start with a user action

A developer opens `code.inference` and selects `FastCode`. They ask the coding assistant to inspect a project, correct a function and run a test. While the assistant waits for permission to apply the edit, the developer changes the verification policy in a separate editor. The program compiles successfully. Which version should generate the final explanation after the test?

The proposed workbench keeps the entire assistant turn on the version selected at submission. Its next turn picks up the newly published version. This makes the recorded explanation and the measurements of all its tool calls attributable to one selection. The user can regenerate the answer with a different policy and compare the versions.

An **inference program** is a set of handlers for named points in model execution. A **mode** is a named combination of these programs. An **invocation** runs one generation with one selection. A **turn** begins with one user message and may require several invocations. For example, reading a file requires one generation that requests the read and another that interprets the contents. An **agent** is the software that carries out this sequence, including permission checks, tool execution and returning results to the model.

We support a local Linux developer, a trusted directory of first-level `.inference` files, a separate project of ordinary text files and the single-slot Qwen4 CUDA text service from DC-018. A loopback tunnel may connect that service to a workstation. Source files may contain programs, modes and already supported function declarations. Interactive chat selects modes. The separate DC-021 runtime remains the place to call a declared multistage function. The model is fixed by the loaded server. The Chat UI controls tool permissions separately from the inference policy.

Two kinds of code editing must be distinguished from the beginning.

- The human and their external coding session can edit the inference source on disk. The browser editor operates on these same files.
- The assistant inside the workbench can inspect and modify the selected coding project. It cannot write the inference directory, change mode grants or send arbitrary requests to the model server. Self-editing is out of scope.

## Study the existing applications first

### How Relay represents an answer

Read `apps/relay/README.md` in `/home/manuel/code/wesen/slop-computer`. The application under `apps/relay` is the working implementation. Its earlier prototype under the historical ticket is a design reference. Relay keeps a persistent conversation, a set of assistant reply versions and a dock of views for related material. Its mode picker controls whether tools run automatically, require approval or are restricted to reads.

Follow a user submission through the following modules in the Relay repository.

| Source | Responsibility relevant to our work |
|---|---|
| `js/chat.js` | Versioned assistant messages, regeneration and rendering of parts |
| `js/agent.js` | Session identity, active runs, tool execution and cancellation |
| `js/core.js` | Pure reduction of provider events to text, tool cards and usage |
| `js/views.js` | Code and line-difference presentation |
| `js/store.js` | Ordered persistence in a user-specific Slop database |
| `js/ui.js` and `style.css` | Split views, local preferences, common controls and timing labels |

A reducer is a procedure that updates application state using one event. In Relay, `RunReducer` holds an array of **parts**. A part may be a paragraph of Markdown or the representation of a tool call. A tool has one identity from the first proposal until its result. The reducer updates the same part as state advances. A second rendering of an existing request must never execute the operation a second time.

Use the pure parts of Relay directly, including the run reducer and line comparison code. Preserve their source and record where the adapted code came from. In a local probe Relay's `diffCounts("a","b")` returned one insertion and one deletion. The existing Relay core tests also passed under Node. A direct copy of the whole Slop application would require Slop agent sessions, page capabilities, the identity service and the shared database. Those services do not own a local filesystem directory or a Lunatic mode pin. Keep the transcript behavior and visual vocabulary, then supply the local provider, React components and browser persistence needed by this application.

### How a mode reaches the model

Start with `tools/decoding-compiler/programs/code.inference`. Its `AdaptiveSpeculation` handler proposes a verification width, the number of positions the target model checks together. `AcceptanceMetrics` accumulates the number of evaluated positions, matched proposals and a latency histogram. `CodeSampler` changes the sampler configuration. A mode declaration binds these handlers together.

`tools/decoding-compiler/inference.mjs` exports `compile`. It parses the source and produces JSON-compatible definitions. The server checks those definitions independently. In `crates/inference-programs/src/catalog.rs`, `Catalog::register` stores a program, `publish` resolves component references and `bind` allocates separate counters, event queues and state for a request. A returned reference such as `FastCode@9` identifies the exact revision in that server process. A bare `FastCode` may resolve to a different revision later.

The command below lets you study the deployment document without starting a model.

```sh
cd tools/decoding-compiler
node inference.mjs programs/code.inference
```

The authoring machine needs the Node dependencies and the initialized compiler-toolkit submodule. Read `PROGRAMS.md` for setup and `INFERENCE.md` for the JSON policy file and operator credential. Treat credentials as configuration of the local service. They must stay out of browser storage, the editor and command inputs.

### The gap in the stream

Read `crates/serve/src/http/inference.rs`. At the starting revision, `Inference::invoke` accepts ordinary text messages and prepares the prompt without the rich tool schema. `InvocationStream::run` incrementally decodes token bytes. This works for ordinary text. A coding agent also needs a machine-readable call and the ability to send its result back to the model.

The existing chat path in `crates/serve/src/http.rs` already handles those transitions. Follow `prepare_prompt`, `drive_openai_chat_stream_inner` and `OpenAiDelta::ToolCall`. The Qwen4 functions in `crates/serve/src/qwen4_chat.rs` render tool definitions, parse the assistant's markup and reorder results by call identity. Reuse this implementation. A new parser based on searching text for command-shaped strings would also interpret quoted examples as instructions.

## Proposed architecture

```text
 external editor    browser editor      coding chat
       |                   |                |
       v                   v                v
 program files <---- local Node service ----+--> project tools
       |                   |                         |
       v                   |                   separate project
 compiler --> revision table
                    |      |
                    v      v
             authenticated loopback HTTP
                       |
        Qwen4 prompt and generation queue
                       |
       text + calls + events + final counts
                       |
          chat transcript and inspector
```

The project files, browser service and command sandbox run on the workstation. Only inference crosses the tunnel to the Spark. This placement lets the operator inspect every edit locally and keeps the model service independent of checkout paths.

Create the standalone package in `tools/decoding-compiler/workbench`. Node can import the existing compiler in the same process, avoiding a process start on every edit. Use pnpm, TypeScript, React, Redux Toolkit and RTK Query. RTK Query handles the source list and saves. A streamed subscription refreshes the source view after external edits. A streaming request carries ordered chat data. The browser must be able to cancel it.

Serving the built application from the local backend makes the browser and API share one origin. Bind the listener to loopback. Check the expected Host and browser origin and require a same-origin application request for changes. The backend alone knows the upstream credential. The upstream endpoint is selected when starting the service. Never accept a replacement URL, arbitrary path or shell program from a network request.

## Source editing and hot reload

The unit of compilation is a source document. Saving it records the text, even when compilation fails, so the operator can repair a program with either editor. The display must distinguish the last text read from disk from the last version that can serve requests. Keep a digest of the source alongside each editor draft. When saving, compare the digest with the file on disk. A changed file requires a deliberate choice between reloading and saving the local draft.

Use a directory watcher because many editors replace the entire file when saving. An open file descriptor can continue referring to the old file. Re-read the directory on change, include newly added files and forget deleted files as active choices. Serialize publication so a slow upload cannot overwrite a newer successful selection. Compare actual content to ignore duplicate notifications.

```text
on file update:
    read current source and compute its digest
    if identical to the last processed text: return
    compile the document and collect diagnostics
    register changed program definitions
    publish modes using exact program references
    if every required reference is ready:
        expose the full new set to the workbench
        retain the prior working version for rollback
    else:
        expose the diagnostic and keep the working set
    reclaim unused entries created by this workbench
    notify connected editors
```

The engine's install API registers dependencies one at a time. This gives the workbench one place to publish the full selection locally. Other operator clients can observe intermediate catalog entries. Never depend on a global latest name in a running turn. Use full references and keep ownership records for cleanup. Remove modes before their component programs. Only remove entries installed by this workbench. The engine's capacity is finite. Retaining every keystroke permanently would prevent further editing.

A changed program should not cause every observer to be registered again. Compare the verified-format artifact together with its event and result metadata. In an exploratory compile, changing the threshold from 1.5 to 1.25 changed only `AdaptiveSpeculation`. An in-process compilation took about two milliseconds in that single experiment. This observation excludes HTTP and GPU work. The acceptance test should inspect actual returned references.

The browser needs the same editor behavior for human saves and external edits. Syntax highlighting, schema completions, inline error positions, parameter controls and source diffs should all refer to the current draft. Provide the previous good source for recovery. Pin the chosen reference when the user asks to keep a revision. In live mode resolve again only when submitting the next turn.

## A complete coding turn

A new turn takes a local reference to its selected deployment before sending a generation. Keeping that deployment alive is essential. The engine retains one admitted invocation automatically, but cannot predict that the workbench will send another invocation after a tool result.

```text
submit chat history with selected mode and permissions
  |
  +-- pin exact mode for this turn
  |
  +-- request generation <-----------------------+
  |       |                                       |
  |       +-- show text and program observations  |
  |       +-- receive complete tool proposals     |
  |       +-- require successful completion       |
  |                                               |
  +-- no calls --> finish turn and release pin    |
  |                                               |
  +-- validate calls and apply permission rules   |
          |                                       |
          +-- append tool results to history -----+
```

For example, a run can hold `FastCode@9` while the file watcher publishes `FastCode@13` and then `FastCode@17`. The worker may finish the first invocation before either publication. The run still needs version nine for its tool follow-up. An old reference saved in a conversation is historical metadata. If an idle version has been retired, select a current version or republish its source before trying it again.

The assistant may request more than one operation. Record a distinct call identifier and process them in order. An approval belongs to the pending call in a specific run. A decline yields a tool result explaining the decision. Canceling a turn aborts the upstream connection, terminates an active child process or resolves a pending wait, and releases its version. A turn needs a finite generation budget so an assistant cannot request tools forever.

The privileged part of the workbench receives a small fixed set of tool descriptions. Use directory listing, text reads, a precise edit with an expected original passage, file creation and an isolated command runner. The runner operates on a disposable project snapshot. Command output can be returned to the model, but command writes do not change the source project. Persistent changes go through the explicit editing tool so they can be reviewed.

| Permission | Expected behavior |
|---|---|
| Ask | Display the proposed operation and wait for a decision |
| Read-only | Permit reads, refuse changes and commands |
| Auto | Run the supported operations under the same project and process limits |

The permission choice belongs to the user. Model messages must never be interpreted as changes to that choice. Validate paths on the server, reject paths outside the selected root and avoid following links. Keep private configuration, installed dependencies and inference source out of command snapshots. The Linux Bubblewrap probe on this host ran successfully outside the restricted tool sandbox. Use a separate filesystem and network namespace, a clean process environment and resource limits. If the sandbox is unavailable, report that condition to the user. Never silently run the command on the host.

## Interface reference for implementers

### Upstream API

The existing endpoints use a bearer credential. Registration returns a `ref` field. `GET /v1/modes` and `GET /v1/programs` inspect the resident catalog. The workbench publishes with `POST /v1/programs` and `POST /v1/modes` and retires exact references with their corresponding DELETE operations.

The extension to `POST /v1/infer` should accept the same function tool descriptions and tool message history used by Qwen4 chat. Here is an illustrative initial request.

```json
{
  "mode": "FastCode@9",
  "messages": [
    {"role": "user", "content": "Read sum.py."}
  ],
  "tools": [{
    "type": "function",
    "function": {
      "name": "read_file",
      "description": "Read a project text file",
      "parameters": {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"]
      }
    }
  }]
}
```

Add a `tool.call` event with a stable call identifier, name and structured arguments. Append the assistant's call to history, then a `role=tool` message with the same identifier and a textual result. Preserve the existing invocation ID, consecutive transport sequence, final usage, private program results and cancellation behavior. The server proposes calls. The workbench validates and executes them.

For a call identified as `call_7_0`, the next request appends these two messages to the original history. The function arguments in the assistant history use the chat protocol's JSON string representation.

```json
[
  {"role":"assistant","content":"","tool_calls":[
    {"id":"call_7_0","type":"function","function":{
      "name":"read_file",
      "arguments":"{\"path\":\"sum.py\"}"
    }}
  ]},
  {"role":"tool","tool_call_id":"call_7_0",
   "content":"def total(a, b): return a - b"}
]
```

### Local application surface

The proposed local resources have different responsibilities from the authenticated engine resources.

- `GET /api/state` returns the workspace name, source files, compile diagnostics and available mode references.
- `GET /api/changes` notifies clients when a source or deployment changes.
- `PUT /api/source` saves a named document against the expected content digest.
- `POST /api/turn` starts a streaming turn with an exact selection, history and tool permission choice.
- `POST /api/decision` resolves a pending approval. Cancellation closes the turn stream.

Keep tab layout, selected versions and chat history local to the browser. Regeneration creates another version of an answer. Branching continues a selected earlier transcript independently. A comparison should identify both exact mode references and the settings used. Running two different coding agents against a project can change that project between attempts. Use read-only mode for reproducible comparisons.

## Reading the inspector

Counters have units. A verification width describes target rows evaluated in a round. The number matched describes draft proposals accepted at its beginning. Completion usage counts tokens delivered by the worker. These three quantities may differ even in the same generation. At the delivery limit the engine may have evaluated more rows than the caller receives.

For a four-row round with two matches, the program increments `evaluated` by four and `accepted` by two. Display those two quantities with their labels. A histogram organized by width and duration records one sample in the duration bin for width four. If the program emits an event only on zero matches, the example contributes no rejection event. The complete distribution cannot be reconstructed from that event stream alone.

Use `program.event` for live records and `program.result` for final counters and histograms. Preserve unknown channels so new programs remain inspectable. Show lost events, dropped accumulator updates and saturation. Report service time separately from queue delay. If one turn required several generations, make their individual results available. Use the sum of delivered tokens divided by the sum of worker seconds when reporting aggregate worker throughput. Explain the units of the ratio. Human approval time is outside that measurement.

## Implementation sequence and acceptance checks

1. Build the service extension first. Test a complete native call, a subsequent tool-result prompt and ordinary streaming. Keep program output and usage available on the call-producing invocation.
2. Build the publisher against a small fixture service. Edit an observed source through a file replacement. Verify unchanged dependencies, last-good behavior on diagnostics, retirement and a held pin across two publications.
3. Exercise a coding turn with a temporary project. Test explicit approval, decline, read-only refusal, cancellation and a successful command. Check that no project operation can change a watched inference file.
4. Build and exercise the React views. Verify editor reload with and without a dirty draft, a persistent conversation after refresh, regeneration, source rollback, comparison and the live inspector. Capture screenshots of populated views.
5. Run the final client against a dedicated single-slot Spark service. Check that the loaded mode matches the selected revision before and after a real external edit. Record the tool result, resulting project diff, engine measurements and any limitations. Keep the existing production process separate.

## Later

- Inference self-editing requires an independent approval and evaluation policy.
- Multi-user access requires isolation of filesystem ownership, credentials and histories.
- Concurrent GPU execution awaits the separate model-state isolation work described in DC-013.
