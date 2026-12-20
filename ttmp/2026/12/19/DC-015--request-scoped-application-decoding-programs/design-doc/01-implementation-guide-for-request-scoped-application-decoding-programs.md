---
Title: Implementation guide for request scoped application decoding programs
Ticket: DC-015
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Projected rows and absolute seeds
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Pure transforms and registry
    - Path: repo://crates/model/src/program_sample.rs
      Note: FP32 reference semantics
    - Path: repo://crates/serve/src/http.rs
      Note: Request admission and sampling controls
ExternalSources: []
Summary: "Bind a grammar and application policy at admission. Derive legal token sets from the committed prefix and qualify partial delivery against the same target."
LastUpdated: 2026-12-19T22:53:28.596781728-05:00
WhatFor: "Bind a grammar and application policy at admission. Derive legal token sets from the committed prefix and qualify partial delivery against the same target."
WhenToUse: "Start here before implementing or reviewing DC-015."
---

# A decoding program for one application request

A client wants the model to return either `{"ok":true}` or `{"ok":false}`. After the model generates `{"ok":tr`, the next token may contain `ue}`. A token containing `ue}x` is invalid even though the value is complete before its last byte. The engine needs to inspect the entire token before assigning it probability. Suppose the tokenizer can also represent `true}` as one token. A correct implementation permits both segmentations when enough output positions remain.

DC-015 proposes a request-local grammar and sampling program. This chapter traces the code at `ccef9d1` and specifies changes to make in a future implementation. The profile field, grammar tables and GPU masks below are proposed interfaces. The numerical example is a separate, reproducible exercise.

## What the application can request

The model emits integer token IDs. Each ordinary ID maps to bytes, and a special ID can open or close a control sequence. The grammar specifies which sequences count as completed application outputs. The parser tracks progress through that grammar.

Start with text-only `POST /v1/chat/completions` on the single-device, single-slot Qwen4 CUDA path. Set `reasoning_effort` to `none` and verify that the prepared prompt has `qwen4_thinking_open = false`. Support streaming and buffered output. In ordinary decoding the target predicts one token at a time. In DFlash-2 verification on Spark the target scores several prefixes of a proposed continuation in one invocation. The operator supplies a finite, prefix-free set of nonempty permitted outputs and optionally a verified `before_sample` program. Prefix-free means that a complete output cannot be the beginning of another output. Consequently the engine can stop as soon as the last required token passes the generation callback.

Support two forms of output in the first release.

- A complete UTF-8 value chosen from the profile's literal byte strings. The example uses two serialized JSON objects. Whitespace is significant.
- One Qwen4 tool call selected from declared functions and finite argument tuples. The profile fixes the tool definitions and the allowed argument types. Match those definitions against the request before rendering the prompt.

Use a registered name such as `"decoding_profile": "ok-json"` in the chat body. The request still supplies its ordinary sampling parameters, seed and generation budget. Profiled requests use the grammar as their sole completion condition. Exclude caller stop strings, external predictions, images and simultaneous independent sampling selectors from this first domain. An arbitrary stop string could truncate a legal token in the middle of a JSON value. A request with no profile keeps the existing behavior.

The target is the existing backend sampler applied to the legal support at each position. This distribution generally differs from the original model conditioned on eventual acceptance. At a prefix where both branches remain possible, that conditional distribution would also depend on the model probabilities of all valid continuations.

## Follow a request before adding code

Read these files in queue order. A sample plan describes changes to one row of model scores. A session contains the programs available to one invocation of the engine.

```text
HTTP body + verified caller
        |
        v
resolve authorized profile and budget
        |
        v
queued Request owns immutable revision
        |
        v
worker enters binding -> Session::begin()
        |
        v
parser state -> row masks -> target sampler
        ^                         |
        |                         v
        +---- successfully sent token
                                  |
                                  v
                         HTTP formatting
```

- `crates/serve/src/http.rs` contains `handle_request`, `chat_completions`, `prepare_prompt` and `enqueue_prepared`. The last function creates a program request and enqueues a `QueuedGenReq`. It presently drops a zero-temperature configuration unless a sampling selector is attached. Retain the seed if the profile's program can change temperature.
- `crates/inference-programs/src/lib.rs` defines `Registry::snapshot`, `Request::queued`, `Request::enter` and `Session::begin`. The worker obtains a clone of the bound session. Keep the immutable profile in that snapshot and create a fresh mutable parser in the generation invocation.
- `crates/serve/src/lib.rs` runs `drain_generation_queue`. On its text path the callback checks for stop IDs and cancellation, sends the token to the channel, then increments `n_gen`. This is the point at which a token has reached the HTTP worker. It does not confirm receipt by the network client.
- `crates/cuda/src/qwen4_runner.rs` calls `generate_pinned` from `generate_inner`. Find the three calls to `prepare_sample_rows`. They prepare the first prediction after prefill, a speculative verification block and an ordinary next-token prediction.

### Authorize and pin the program

The current `REQUEST_AGENT` string identifies a caller for logging. Its value can originate in a request header. It cannot authorize a profile. In `handle_request`, pass verified caller identity into `chat_completions` before the current code reduces the request to a JSON body. The local management socket in `crates/inference-programs/src/control.rs` has a different purpose. Keep management operations inaccessible through the decoding field.

Add a server-owned profile registry and a verified principal at HTTP admission. A minimal deployment uses an authenticating reverse proxy on a private upstream connection with client identity headers stripped and replaced by the proxy. Only the authenticated upstream may reach this listener. Without that deployment, keep profile selection disabled. The server checks a principal-to-profile allowlist and resolves a name to one immutable record. Never accept bytecode, filesystem paths, raw token masks or a caller-selected revision through this field.

The proposed API returns an `Arc`, Rust's atomically reference-counted shared owner. Place the compiled grammar type in the inference program crate so the CUDA runner can read it without depending on the HTTP server. Build it in the server while the tokenizer is available.

```text
resolve(principal, name, model, tokenizer)
    -> Arc<Profile>

Profile
    name, revision, model_id, tokenizer_id
    grammar, optional_program, tool_contract

Request::queued(..., optional_profile)
    -> Request
```

At registration, share the artifact parsing and `File::check` validation used by `Registry::attach`. Instantiate the optional program in the request session only. A temporary global attach followed by detach could affect unrelated requests that enter the queue in between. Reject an active selector conflict during admission with `sampling selector already bound`. Replacing a profile affects later admissions. Existing requests keep their original revision through completion.

Read `tools/decoding-compiler/programs/square.ts` for an example of the optional program.

```ts
on("before_sample", s => {
  s.temperature(0.8)
  s.top_k(16)
  s.square()
})
```

I ran `node tools/decoding-compiler/programs.mjs tools/decoding-compiler/programs/square.ts` and obtained nine instructions including three edits. The temperature and candidate count are the existing fixture's inputs. They illustrate an application that changes how the legal options are sampled. For two surviving options with normalized probabilities 3/4 and 1/4, squaring and renormalizing yields 9/10 and 1/10. This example also explains why `enqueue_prepared` must preserve the seed of an initially greedy request.

Use the existing artifact byte and instruction limits for bytecode. Separately charge profile source bytes, nodes, token edges, compiled storage, compilation work and live pinned revisions against operator-configured budgets. Check products before allocating. Record revision, effective sampling parameters, selected backend, mask bytes and completion counts. Keep prompts, argument values and the generated prefix out of routine metrics.

## Construct the recognizer

A parser state denotes a prefix of a permitted output. Build a tree of byte transitions shared by outputs with a common prefix. An accepting node denotes an entire permitted output. Use the tokenizer from the loaded model. In `crates/tokenizer/src/lib.rs`, inspect `vocab_size`, `token_bytes_slice`, `is_special_id` and `special_id`.

For each node and ordinary vocabulary ID, follow every byte of its nonempty token representation. Retain an edge only if all bytes match. A node may sit inside a multibyte UTF-8 character. Decoding each token as an independent string would replace incomplete bytes and change the language. Keep special IDs separate from ordinary byte transitions. The literal bytes spelling a delimiter cannot substitute for the actual control ID.

For tool calls, use `crates/serve/src/qwen4_chat.rs`. Compile `TOOL_CALL_O` and `TOOL_CALL_C` as exact special-ID edges around a body such as the following.

```text
<function=lookup>
<parameter=urgent>
true
</parameter>
</function>
```

Use the existing rendering rules for whitespace. Pass the complete sequence through `parse_qwen4_generated_ids` and check that `parse_tool_call_markup` produced the declared function and the Boolean argument `urgent = true`. That parser attempts JSON decoding before falling back to a string. A fixture expecting the string `"true"` from the same bare value must fail the registration round trip. Validate each tuple at registration. A list of pretokenized responses would be simpler, but it would suppress alternative segmentations of the same body.

### Make completion possible within the budget

Each edge consumes one token and increases prefix length. Compute `distance[s]`, the minimum number of tokens from state `s` to acceptance, by visiting children before their parents. Assign zero to leaves that accept and infinity to states with no accepting continuation. Let `r` count remaining output positions, including the next one, after applying the backend's context bound. A legal token must leave at least enough positions for its shortest completion.

```text
for s in reverse_prefix_order:
    if accepting(s):
        distance[s] = 0
    else:
        distance[s] = min(1 + distance[t]
                          for each edge s -> t)
        # minimum of the empty set is infinity

allowed(s, r):
    for (id, t) in edges[s]:
        if distance[t] < r:
            set_bit(id)
```

If the start distance exceeds the available budget, report `profile cannot finish within output budget` at admission. A reachable live row has a legal continuation by construction. Compile against the model's stop set, including `eos()` and `extra_stops()`. At admission confirm that no additional prepared stop ID intersects an edge. Completion needs no extra EOS slot. Admission must also ensure the target path has enough context for this budget.

### Reproduce a small experiment

I enumerated the byte prefixes and token edges in Python using the following synthetic vocabulary. These are local IDs for the exercise, unrelated to a particular checkpoint.

```text
0   {"ok":
1   tr
2   ue}
3   false}
4   X
5   true}
```

The two permitted strings produced 18 byte-prefix states including the root. Only five had a token path to a completed output. The root's minimum length was two tokens. The table lists the exact nonzero bit positions found by the recurrence.

| Prefix | One slot left | Two slots left |
| --- | --- | --- |
| Empty | none | 0 |
| `{"ok":` | 3, 5 | 1, 3, 5 |
| `{"ok":tr` | 2 | 2 |

Reproduce the count by collecting all slices `word[:i]` including `i = 0` and `i = len(word)`, sorting by decreasing length and testing membership of `prefix + token` in the distance table. The one-slot experiment eliminates token 1 because it would require another position. A parser that merely checks valid prefixes admits that token and can return a truncated object.

## Apply the constraint before selection

`Session::sample_plan` validates sparse edits and scalar controls. `SamplePlan::pack` serializes them. The existing instruction budget permits at most 256 operations. Expanding a short list of legal tokens to a separate mask instruction for every forbidden vocabulary ID does not fit. Preserve the plan and supply a parallel bitset for each row. For vocabulary size `V` and width `W`, the required bytes are `4 * W * ceil(V / 32)` using 32-bit words. Clear padding bits and reuse bounded storage at stable addresses for captured graphs.

1. Apply the verified program's biases and parameter changes. Exclude profile bytecode that can remove the final legal continuation. For the initial registration rule, disallow the `mask` instruction in the optional program.
2. Exclude illegal IDs before argmax, minimum probability filtering, top-k and top-p. Apply the existing optional weight squaring after candidate selection. Post-selection rejection can eliminate every shortlisted candidate when illegal scores dominate.
3. Check that at least one legal score is finite before indexing the winner. Detect an empty row in the sampler with `empty allowed set`. Never substitute token zero for an empty support.

Extend `crates/model/src/program_sample.rs` functions `distribution` and `draw` for host fixtures. In `crates/cuda/cu/inkling2_mtp.cu`, `q4_program_sample` uses `sample_rows_f32<true>`. Apply the mask to private score storage after sparse edits, synchronize threads and skip excluded IDs in every candidate scan. When the cutoff is negative infinity, a masked score of negative infinity can satisfy a greater-than-or-equal comparison. Carry the bit test into the full-vocabulary rescan as well. Extend `Ink2VocabRedArgs` and its Rust mirror in `crates/cuda/src/params.rs` together. Set the mask address only when the profile is active and invalidate graphs whose captured addresses change. A profile alone must select the programmed head even when no optional program is present.

Host `target_distribution` in `crates/model/src/sample.rs` caps its candidate list at 64. The current CUDA kernel caps its list at 256 and treats temperatures at or below `1e-5` as greedy. These are existing implementation choices. Use a fixture within both candidate limits and away from the temperature boundary when comparing distributions across devices.

## Project a speculative block without committing it

A DFlash-2 block starts with the last emitted token, called its anchor. Row zero predicts what follows the anchor. Row one assumes the first proposal will be accepted. Initialize the parser at the root before prefill. The last prompt ID supplies `previous_id` to the sampling program but contributes no output bytes. Copy the parser state for each trial sequence by copying its node index. Reuse `sample_seed(seed, emitted + j)` for the corresponding output position.

```text
trial = committed
for j in 0 .. width:
    if j >= r:
        fill_unused_rows_from(j)
        break
    if j > 0:
        if block[j] not in masks[j - 1]:
            fill_unused_rows_from(j)
            break
        trial = advance(trial, block[j])
    if accepting(trial):
        fill_unused_rows_from(j)
        break
    masks[j] = allowed(trial, r - j)
    prepare(j, masks[j])

for id in verified_output_in_order:
    next = checked_advance(committed, id)
    if not sink(id):
        break
    committed = next
    if accepting(committed):
        finish_complete()
        break
```

A proposed prefix may be valid byte by byte and still require more positions than remain. Testing the previous row's bit prevents that prefix from creating an empty live row. Use a safe, nonempty dummy row for unused GPU work. The preceding constrained row must reject an illegal proposal. After acceptance or budget exhaustion no suffix is deliverable. Enforce that limit in the delivery loop, including when the verifier reports more physical progress. In the ordinary path run the same commit logic after `prefill_first` and after each `program_token` call.

With anchor 0 and three slots left, try proposals 1 and 4. Row zero allows 1, 3 and 5. If the target selects 1, row one allows only 2. It corrects proposal 4 to 2 and completes the object. If row zero selects 5, the correction completes the object immediately. In neither case does 4 enter committed state. Feeding the anchor again would invalidate both cases.

## Connect completion to the HTTP response

Thread a terminal result from the generation worker to the `Job` consumer alongside the token channel. Channel closure alone cannot distinguish successful acceptance, cancellation and an engine error. Count accepted channel sends separately from `sample_end` observations. In `sse_openai` and the buffered Qwen4 branch of `chat_completions`, use grammar acceptance to distinguish a complete final token at the exact budget from an interrupted prefix.

Keep the existing `Utf8Decoder` and `ChatPhase` for text streaming. A client may see a partial text value before disconnecting. Buffer a tool body until the closing special ID and successful typed validation. Suppress any completed tool-call event on a partial body. Do not execute tools inside the inference server.

## Implementation and qualification sequence

- Implement registry and admission tests first. Queue revision A, replace it with B, then drain the queue. Verify A's original output contract, a new B request and an unprofiled request. Try an unapproved principal and a forged logging header.
- Implement the byte tree and the five-state fixture. Add split UTF-8, an extra byte after a valid value, a fake textual tool delimiter and an output budget exhausted exactly on the closing token.
- Exercise host and device sampling with a forbidden highest score, a single legal candidate, sparse biases and tied legal logits. Compare each backend against its own supported candidate rules. Compare complete token IDs for ordinary and speculative runs with identical seeds on the same backend.
- Extend `crates/cli/src/bin/perf_qwen4_cuda/rounds.rs` near `qualify` with forced proposals, a mismatch at every possible position and callback cancellation after each prefix. Inspect the next request as well as the current one. DC-013's state checks can detect leftover speculative state.
- Compare unprofiled, profile-only and profile-plus-program runs on identical prompts. Report compilation time separately from per-row mask construction, transferred bytes, first-token latency and completed values per second. Record the revision and accepted output count with every timing. The toy counts above establish no hardware performance result.

## Later

- Recursive grammars and arbitrary JSON Schema require parser state beyond a finite prefix tree.
- Additional endpoints and model dialects need their own tool formatting and completion tests.
- Concurrent slots require per-slot parser ownership and independent mask storage.
- Combining arbitrary mutating selectors needs an explicit conflict rule for incompatible legal sets.
