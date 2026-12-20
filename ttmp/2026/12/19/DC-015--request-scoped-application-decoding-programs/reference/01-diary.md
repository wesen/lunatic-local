---
Title: Diary
Ticket: DC-015
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_mtp.cu
      Note: Constrained GPU sampling
    - Path: repo://crates/inference-programs/src/application.rs
      Note: Trial projection and committed cursor
    - Path: repo://crates/serve/src/profiles.rs
      Note: Profile lookup and revision pinning
    - Path: repo://ttmp/2026/12/19/DC-015--request-scoped-application-decoding-programs/scripts/spark.txt
      Note: Paired requests and cancellation
ExternalSources: []
Summary: Implementation and validation history.
LastUpdated: 2026-12-19T22:52:38.846753025-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Define a request-specific target

Bind a grammar and application policy at admission. Derive legal token sets from the committed prefix and qualify partial delivery against the same target.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-015 intern guide and deliver it to reMarkable.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I traced the sampler and tokenizer, derived a finite grammar exercise and specified trial branches, commit order, terminal handling and ordinary/speculative comparison.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

In the worked example five of 18 byte prefixes could complete via tokens. The start required two tokens. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

A valid byte prefix can leave too little budget to complete an object. Checking only parser transitions admits these truncated outputs.

### What I learned

Bind a grammar and application policy at admission. Derive legal token sets from the committed prefix and qualify partial delivery against the same target.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Bind an authorized application policy and its revision at request admission with an explicit target contract

### What warrants a second pair of eyes

Review end-of-sequence admission, byte fragmentation and whether the same target applies to the speculative and ordinary paths.

### What should be done in the future

Bind approved revisions at admission and implement an independent constrained reference on a finite fixture.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-request-scoped-application-decoding-programs.md). Cross-check its worked example against the files in RelatedFiles. Review end-of-sequence admission, byte fragmentation and whether the same target applies to the speculative and ordinary paths.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-015 Request scoped application decoding programs.pdf -> /ai/2026/12/19/DC-015
```

## Step 2: Bind a finite language to the generation session

I traced the request lifetime from admission through the delivery callback. One session owns the program snapshot for the entire request. A trial parser can therefore use the same immutable token transitions for prefill, speculative verification and ordinary decoding. Only a successful send advances the committed cursor. The six-token fixture reproduced the legal sets from the guide. Cancelling the callback left the cursor on its original node.

### Prompt Context

**User prompt (verbatim)**

> ok, impement the remaining tickets, use subagents if appropriate, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Implement DC-015's admission, sampling, verification and delivery contract and collect evidence at meaningful boundaries.

**Inferred user intent** — Let an application select an authorized output language and verified sampling program without changing other requests.

**Commit (code)** — Working tree based on `1a46e33`. The parent agent coordinates the commits because DC-011 and DC-016 also change the runner and runtime.

### What I did

- Read `Request::enter`, `Session::begin`, `generate_pinned`, `prepare_sample_rows` and `drain_generation_queue`. The worker and runner each hold a session clone. The parser cursor belongs to the generation invocation, and the completion signal must cross both clones.
- Added `application.rs` in the inference program crate. `Vocabulary` indexes ordinary nonempty token bytes. `Profile::compile` builds byte paths, attaches legal token edges, then computes the shortest remaining token distance by traversing nodes in reverse allocation order.
- Used a private instance of the existing `Registry` to validate an optional sampling program. Reject arbitrary masking edits because a profile can permit a single continuation. Pin the selected program and grammar in the request snapshot before firing `request_start`.
- Added projection and callback tests. A minimal Rust probe compiled and ran a borrowed-slice lookup in `HashMap` and checked that `33usize.div_ceil(32)` is two.

### Why

Pretokenizing each value once would exclude other legal tokenizations. Looking only at prefix validity would allow a tokenization that cannot finish before the output limit. The shortest-distance check handles both constraints with a single integer comparison on each edge.

### What worked

`cargo test --locked --offline -p inference-programs application:: --lib` passed two tests. With three positions, the projected bitsets were `[1, 42, 4, 0]`. After the opening token with only one position left, the mask was 40, allowing only IDs 3 and 5. Invalid ID 4 could not enter the callback. A failed send did not consume the remaining budget.

### What didn't work

No parser test failed. The first attempt to patch `run_df2_round` used a context line already changed by parallel timing instrumentation. The patch tool reported `Failed to find expected lines`. I reread the updated source and anchored the check after `t.synced()` so the timing work remained intact.

### What I learned

`Session::begin` clones a bound snapshot. Shared immutable grammar nodes eliminate per-row allocations. The worker needs a separate completion signal because its original cursor does not advance inside the cloned session.

### What was tricky to build

The first speculative row receives the last already-delivered token. Feeding that ID into the parser again invalidates correct responses. Projection begins at the committed node and only consumes `previous[1..]`. A trial token can be in the byte tree and still violate the remaining-token budget.

### What warrants a second pair of eyes

Review the transition on failed delivery and the order of `request_start`, binding and completion. Confirm that a concurrent global sampling attachment cannot override the profile's selected revision.

### What should be done in the future

Check the GPU mask implementation and HTTP finalization against the same six-token fixture and the Qwen4 protocol.

### Code review instructions

Read `Profile::compile`, `Profile::queue`, `Cursor::project` and `Session::deliver` in `crates/inference-programs/src/application.rs`. Rerun the focused test command above.

### Technical details

For each token edge `s -> t` with `r` positions remaining, accept the edge precisely when `distance[t] < r`. Terminal distance is zero. Unreachable suffixes have saturated distance. The pointer to the grammar is shared, while the node index and remaining length are request-local.

## Step 3: Enforce authorization, GPU selection and terminal delivery

I connected the queue binding to the actual HTTP and CUDA paths. The client sends a registered name and a bearer credential to the loopback listener. The operator file binds credential digests to permitted names, named outputs, a model identity and optional sampling bytecode. The server compiles that file against its own live tokenizer. The worker owns completion and the HTTP response waits for both grammar acceptance and successful generation.

### Prompt Context

**User prompt** — See Step 2.

**Assistant interpretation** — Enforce the application policy before greedy or stochastic token selection and validate HTTP completion for text and Qwen4 calls.

**Inferred user intent** — Compare the same application constraint with and without an active drafter, including cancellation and reuse.

**Commit (code)** — Pending the shared runner checkpoint.

### What I did

- Added `--decoding-profiles FILE` to the serve CLI and tied support to a loopback listener and the single-slot `Qwen4Hf` CUDA backend. The operator document is bounded by the existing artifact byte limit, an explicit compilation work allowance and a live profile budget.
- Used the workspace's `serde` and `sha2` dependencies. `cargo tree --offline -p serve --depth 1` updated the two direct dependency entries in `Cargo.lock` and confirmed both libraries were already available. The profile credential check uses a SHA-256 digest, independent of request logging headers.
- Reused the Qwen4 tool renderer for both the prompt and registered tuples. Validate the argument types, required fields, enum values, parser round trip and actual tokenizer round trip. Compare the declared tools with the request's exact tool JSON value before preparing its prompt.
- Appended the mask region to the existing mapped sampling buffer. `Ink2VocabRedArgs.part_idxs` carries its address, with a live-row count, a failure word per row and the dense bitsets. A zero live-row count selects the existing unprofiled behavior. Both captured and direct launches retain stable addresses across revisions.
- Applied the final grammar mask after all sparse edits. The CUDA sampler skips excluded values even when the shortlist threshold is negative infinity. Empty support is reported after stream synchronization. The host fixture in `crates/model/src/program_sample.rs` follows the same order.
- Deferred streamed tool-call publication until the worker confirms completion. This prevents an incomplete final control token from exposing a call through the existing end-of-stream parser. Return the selected revision in `x-decoding-profile-revision`.

### Why

The guide proposed an authenticating proxy. The repository has no authenticated proxy boundary in the request path. For this local deployment I used the existing loopback HTTP server with an explicit operator-managed bearer allowlist. The default server accepts no profile until configured. Changing the catalog at the same file path affects subsequent admissions and leaves any pending request's immutable profile intact.

### What worked

- `cargo +1.90.0 test --locked --offline -p serve --test pure profile_` passed two tests. The fixture uses the real Hugging Face tokenizer loader with all byte IDs and Qwen4 control IDs. It exercised revision replacement, split UTF-8, a failed final callback, a forged credential, tool contract mismatch, ambiguous string encoding and a fake textual opening delimiter.
- `cargo +1.90.0 test --locked --offline -p serve --test pure` passed all 30 tests. `cargo +1.90.0 test --locked --offline -p model --lib program_sample::` passed all three. The projected-support test put the forbidden maximum at ID zero and the legal winner in a second bitset word. Both greedy and sampled modes selected ID 32.
- `node tools/decoding-compiler/programs.mjs ttmp/2026/12/19/DC-015*/scripts/probe.ts` compiled handlers for delivery IDs, round completion and request completion. Their respective instruction counts were three, seven and three. A temporary-directory run of `python3 live15.py prepare` generated six synthetic profiles.

### What didn't work

`tmux new-session -d -s dc15-local 'cargo test --locked --offline -p serve --test pure > /tmp/dc15-local.log 2>&1'` initially reported `error connecting to /tmp/tmux-1000/default (Operation not permitted)`. The approved tmux execution reached Cargo. Rust 1.88 then rejected the model crate's `crates/model/src/cohere_asr_gpu.rs:263` with ``error[E0658]: use of unstable library feature `stdarch_x86_avx512` `` and rejected `avx512f` as unstable. `rustup toolchain list` showed an installed Rust 1.90 toolchain, which passed the same tests without source workarounds.

### What I learned

The generic SSE parser can flush a syntactically parseable open tool body after channel closure. Successful typed validation alone does not establish that the closing special token was delivered. The profiled stream therefore holds that one tool delta until the worker reports success.

### What was tricky to build

The GPU argmax helper returns the winning ID only in warp zero. Thread zero publishes its failure flag through shared memory before the entire block branches. Directly checking each thread's local winner would incorrectly reject all other warps. Unreachable trial rows skip plan reads and write a harmless ID. The delivery loop also checks every committed transition before invoking the sink.

### What warrants a second pair of eyes

Check pointer arithmetic in `prepare_sample_rows` and `launch_sampled_head`, especially when a profiled request follows an unprofiled sparse sampler. Check that the ordinary path and initial prefill invoke the same delivery code as DFlash. Confirm that the synthetic bearer shown in the experiment is used only on the isolated test server.

### What should be done in the future

Run the matched Spark control, review response and token identities, and report any differences or blocked measurements explicitly.

### Code review instructions

Review `crates/serve/src/profiles.rs`, `chat_completions`, `enqueue_prepared` and `sse_openai`. Then inspect `sample_rows_f32<true>` in `crates/cuda/cu/inkling2_mtp.cu`, including both full-vocabulary scans. For CPU qualification rerun the three test groups above.

### Technical details

The experiment uses one row per successful send, one row per round and one terminal row. With up to 128 outputs the largest complete capture contains 128 sends, 127 rounds and one end event. This fits the existing 256-event queue. The cancellation experiment detaches the recorder first. Its longer output is used solely to interrupt an active stream.

## Step 4: Compare every two-proposal branch against serial delivery

I enumerated the toy vocabulary's 36 ordered draft pairs at the two relevant budgets. Two positions permit a direct completion and three also permit the split spelling. All 72 projections matched the serial delivery cursor at each reachable position. The projected masks for the remaining positions were zero.

### Prompt Context

**User prompt** — See Step 2.

**Assistant interpretation** — Exercise the same grammar transitions across tentative and committed decoding and document the operator contract.

**Inferred user intent** — Make request-local programs usable and reviewable without introducing a separate policy language.

**Commit (code)** — `6579cd2` — “DC-015 DC-016: pin request profiles and bounded activation programs through serving and CUDA”. The subsequent combined attachment budget check, operator notes and integration driver await the next checkpoint.

### What I did

- Added the branch enumeration and negative registration controls in `crates/inference-programs/src/application.rs`. The controls reject prefix overlap in either input order, zero compilation work, forbidden masks and an already-bound sampler.
- Checked the attachment limit before adding the private sampler to a live request snapshot. This keeps the same per-request instruction budget as the existing registry.
- Documented the HTTP and registration surface, example profile, memory limits, tool tuple validation and host reference arguments in `tools/decoding-compiler/PROGRAMS.md`.

### Why

A single successful path through the grammar leaves both early acceptance and out-of-budget continuations untested. Enumerating the complete small input space costs very little and exercises the cases that determine whether the CUDA kernel may read a plan for a given speculative row.

### What worked

`cargo +1.90.0 test --locked --offline -p inference-programs application:: --lib` passed all four tests after the last admission check. The two server profile tests and three host sampler tests from Step 3 cover independent parts of the integration. `git diff --check` passed for the server and operator documentation.

### What didn't work

The first run warned about `const_item_mutation` on `&mut usize::MAX` in the fixture. A local work counter removed the warning. The next run passed without it.

### What I learned

A profile's private program registry has its own capacity check. The combined request session also needs the global attachment bound when it pins the local sampler. The source catalog and the token-edge work budget constrain separate resources.

### What was tricky to build

The comparison must stop when the proposal reaches a terminal node or is illegal. Using the identity of the last predicted token to infer delivery would count suggestions from an unreachable suffix. The test advances only through successful serial callbacks.

### What warrants a second pair of eyes

The operator file contains credential digests and model-specific policy. Keep its writer trusted. The laboratory credential in `scripts/live15.py` is public and intended solely for isolated tests. Each catalog revision is a server-local identifier, so retain the configuration itself when reproducing a run.

### What should be done in the future

Record the live matched-mode experiment separately. CPU cursor equality cannot establish that an actual graph replay used the intended device mask.

### Code review instructions

Start with `trial_masks_match_serial_delivery_for_every_draft_pair`, then compare `rejects_unsafe_or_ambiguous_registration` with the profile section of `PROGRAMS.md`. For the Spark harness, compile `scripts/probe.ts`, `programs/plain.ts` and `programs/square.ts` with `tools/decoding-compiler/programs.mjs` into `dc-probe15.json`, `dc-plain.json` and `dc-square.json` respectively. In a dedicated server directory run `python3 live15.py prepare`, launch the Qwen4 server on port 18764 with one slot, `--program-socket private/operator15.sock` and `--decoding-profiles private/profiles.json`, then run `python3 -u live15.py run`.

### Technical details

The projected bitset stores ID `i` in word `i / 32` at bit `i % 32`. The CPU fixture and CUDA sampler both use that convention. A profile with no sampler still selects the programmed target head. The request context disables profile sampling as soon as its worker binding is dropped.

## Step 5: Qualify delivery and recover from cancellation on GB10

Validated five matched profile cases and eight denials. Recorded worker cancellation and an immediately successful typed tool response.

### Prompt Context

**User prompt** — See Step 2.

**Assistant interpretation** — Implement and measure DC-015, preserving enough evidence for independent review.

**Inferred user intent** — Complete the remaining program and research work and keep an auditable record of what was qualified.

**Commit (code)** — 5df12ed

### What I did

Loaded the six synthetic profiles with the Spark release on loopback. Compiled `probe.ts`, `plain.ts` and `square.ts`. The driver attached an ordinary proposer for the first arm of each pair and collected delivery IDs, graph work and request outcomes on both. Repeated on the server with activation capabilities installed and no active intervention.

### Why

A successful HTTP status alone cannot establish which tokens reached the worker channel or which rows actually exercised speculation. Closing an SSE stream tests a different boundary from returning false inside a unit-test callback.

### What worked

Every paired ID sequence agreed, including all 25 IDs of the tool call. Its eight graphs computed one extra token beyond the accepted output. The text case reconstructed café — 東京 across partial byte tokens. The worker sent one token before cancellation, then completed 25 on the next tool call. The unprofiled request omitted the revision header.

### What didn't work

The first combined `cargo +1.90.0 test --locked --offline -p inference-programs` observed six request completions in a test expecting two. Its observer used the process-global registry, so concurrent application fixtures generated extra events. The test now binds private snapshots through the same request lifecycle. The initial readiness probe on the second server returned `curl: (7) Failed to connect` while weights were loading. Retried after the model listing succeeded.

### What I learned

The ordinary and speculative paths can terminate at different points in a computed block. The grammar contract applies to the delivered prefix. A completed one-token profile uses no verification block.

### What was tricky to build

The driver uses a subsequent single-slot tool request as a barrier before draining the request-end events. The cancellation outcome is measured by the worker. Client receipt and grammar acceptance are distinct events.

### What warrants a second pair of eyes

Review the loopback allowlist, the generic authorization response and the token budget at admission. Check that success gates complete tool emission. Test fixtures use public credentials and should stay isolated.

### What should be done in the future

General grammar front ends would need their own bounded compilation model. Extend to other backends only with device-specific mask and terminal-row tests.

### Code review instructions

Inspect `scripts/spark.txt` and rerun the commands in the ticket index. Run the registry suite in parallel with its normal harness, plus `cargo +1.90.0 test --locked --offline -p serve --lib --test pure`.

### Technical details

Primary integration `6579cd2`, budget guard and operator documentation `bbbf953`. The final combined run passed 28 serving library tests, 30 pure serving tests, the sampler cases and the registry suites. Compiled masks and checkpoint state remain owned by the serving process.
