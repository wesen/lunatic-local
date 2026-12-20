---
Title: Implementation guide for gpu execution reuse and concurrent mode scheduling
Ticket: DC-020
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Qwen4 execution and graph capture
    - Path: repo://crates/serve/src/lib.rs
      Note: Worker and queue
ExternalSources: []
Summary: Retain compatible Qwen4 CUDA graphs, isolate prompt checkpoints and measure concurrent mode requests on one Spark execution slot.
LastUpdated: 2026-12-20T11:02:27.801603436-05:00
WhatFor: Implement graph reuse and evaluate its effect with correctly attributed queue, execution, memory and prefix measurements.
WhenToUse: Read before changing CUDA capture keys, mode scheduling, warmup or the DC-020 benchmark.
---

# Reusing CUDA graphs across Qwen4 inference modes

Two clients ask the same Qwen4 server to complete the same prompt. The first selects a mode that verifies four input rows at a time. The second selects a mode that uses the same verification rule and also counts how often each expert runs. The first client sends the request again. What work can the server reuse?

Both clients use the same loaded weights. Counting experts leaves the model's prompt state unchanged, so the second request can reuse a saved computation of the prompt. Its GPU operations include an extra counting kernel, so it needs a different recorded sequence of operations. The third request can use the original sequence again if the runner has kept it.

DC-020 proposes retaining the two sequences and testing the result under concurrent HTTP traffic. This guide uses checkout `d5e4754` for the current CUDA implementation. The named program registry, streaming API and client are the interfaces being developed in DC-017 and DC-018. The cache changes, telemetry and tests below describe the proposed implementation.

## From a mode name to one request

A **program** is a validated set of handlers that run at selected points in inference. A **mode** names a particular combination of program revisions. A revision identifies immutable program contents. Pinning the mode means retaining those revisions for a request even if another client replaces the public name while the request waits. The same program revision can participate in several modes.

After processing a prompt, the target model predicts the first output token. A smaller draft model called DFlash2 proposes further tokens. The target then evaluates several inputs together. Each input produces one row of scores over possible next tokens. The number of rows evaluated together is the verification width.

Use the existing programs in `tools/decoding-compiler/programs` to define the example. `four.ts` asks for four verification rows. `expert-count.ts` adds the recorded expert assignments to counters. The model's router selects eight of the available feed-forward networks, called experts, for each row. Counting those selections adds device work but leaves the choices unchanged.

With the DC-017 and DC-018 endpoints, an operator first posts each compiled artifact to `POST /v1/programs` as a JSON object with `name` and `artifact` fields. The artifact contains the instruction representation that the server verifies. For example, I compiled `four.ts` with the command at the end of this guide. Its complete registration body would be

```json
{
  "name": "four",
  "artifact": {
    "version": 1, "hook": "select_verify_width", "shadow": false,
    "code": [{"line": 1, "op": {"pick": "4"}}]
  }
}
```

After registering both programs, the operator posts these two bodies separately to `POST /v1/modes`.

```json
{"name":"A","programs":["four"]}
```

```json
{"name":"B","programs":["four","expert-count"]}
```

An authorized caller can then submit the following body to `POST /v1/infer`. In a repeatable experiment use the revision-qualified name returned by installation in place of the unqualified `A`.

```json
{
  "mode": "A",
  "messages": [
    {"role":"user","content":"Write a Python priority queue with tests."}
  ],
  "max_tokens": 32,
  "temperature": 0
}
```

The output budget here is an example. A useful test prompt must generate enough text to exercise verification after the first token. The client reads the sequence of server-sent events through `inference.complete`. The first text fragment can arrive while the GPU still owns the request.

### Supported execution path

Use a Qwen4 Hugging Face checkpoint on one CUDA device, with one sequence slot and the loaded DFlash2 draft model for the verification experiments. A slot holds one active sequence's attention memory, recurrent state, token history and position. The experiment covers the existing greedy single-token path and single-slot verification with the available greedy, sampled and programmed output kernels. The routing probes require top-eight routing and the limits enforced by `bind_routes`. Activation operations require a matching loaded target and the existing operator policy for edits.

The controlled performance runs use greedy sampling, a fixed token budget, short text prompts and an otherwise idle test server. The experiment measures overlapping client requests with serial GPU execution. It does not qualify multi-slot decoding, tensor parallel execution or other backends. In DC-013, two concurrent slots with fixed prompts and order first disagreed between ordinary and speculative execution at output indices 7 and 17. See `ttmp/2026/12/19/DC-013--round-contracts-and-differential-state-verification/scripts/qualification.md`. Grouping requests by mode would still leave that numerical question unresolved.

## Keep admission separate from execution

The queue is first in, first out (FIFO). A successful enqueue determines the order. Network arrival and completion times can differ from that order because clients run on independent connections. Assign a sequence number while committing the job to the queue and carry it to the terminal event.

```text
HTTP admission           FIFO queue        GPU worker
accept and pin A             [A]            idle
                             []             start A
accept and pin B             [B]            run A
                             [B]            finish A, read counters
send complete A              []             start B
accept and pin A again       [A]            run B
                             [A]            finish B, read counters
send complete B              []             start A again
                             []             finish A, read counters
send complete A              []             idle
```

Here the HTTP side admits requests while the worker runs. The worker owns the only execution slot. No handler can change its program binding or reset its summary buffers while another request is still executing. At service time enter the pinned `inference_programs::Request` on that worker thread. `Request::enter` installs the session in thread-local storage. The resulting guard must cover the synchronous call that reaches `Session::begin` inside `generate_inner`. Entering the guard on an unrelated async task would leave the runner free to observe the current global attachment set.

The service already has a queue and cancellation checks in `crates/serve/src/lib.rs`. Reuse the existing worker path for named requests. A second scheduler would have to coordinate access to the same slot and preserve order between two queues. Check for a closed client before starting a queued job. On disconnect during execution use the existing callback stop, finish outstanding work, then retire the request before the next job can use the slot. A client that stops accepting tokens has supplied no evidence that the CUDA stream is idle. Keep the queue bounded and apply the admission and operator permissions defined by the serving layer.

Warmup uses `POST /v1/modes/<name>/warmup` with the same generation parameters. It joins the same queue, binds the same revision and executes a real request. An operator reads the terminal event to learn what actually ran. Compiling the program alone would exercise neither the prompt nor the decode kernels. Warming a short prompt at width four leaves a long-context width-eight graph untested.

## What the current runner retains

**Prefill** processes the prompt and computes the state used to choose the first generated token. `chat_stream_with_prediction` enables prefix reuse on this runner. `generate_stream` disables that reuse, so a benchmark built on the latter call cannot answer the prompt caching question. `begin_prompt` restores a matching saved checkpoint or resets the slot. `prefill_first` processes any remaining prompt tokens and runs the output calculation for the request.

The most recent generated token becomes the next model input. During speculative verification the target evaluates that input and several candidate tokens together. A width-four launch includes the first input and three candidates. The target can reject a candidate before the end of the launch. The number of evaluated rows is therefore a separate measurement from the number of outputs.

A **CUDA graph** records a sequence of GPU operations, their dependencies and kernel arguments. The runner instantiates an executable graph and uploads it. Subsequent launches can use the same executable with new input values at stable memory addresses. A pointer passed to a kernel during capture remains the captured address. A host scalar copied into a launch argument also retains its captured value.

Open `crates/cuda/src/qwen4_runner.rs` at the following functions.

| Existing function | Responsibility |
| --- | --- |
| `generate_inner` | Binds routing and activation handlers around `generate_pinned`. |
| `ensure_graph_m1` | Captures the greedy one-row decode graph separately for short and long context. |
| `run_df2_round` | Captures verification for widths 4, 8, 12 and 16. Other widths take the direct path. |
| `launch_df2_round` | Runs the draft, target and output kernels whose arguments determine graph compatibility. |
| `bind_routes` | Uploads changed bias values, clears counters and selects which routing buffers participate. |
| `begin_prompt` | Checks routing and intervention revisions before consulting the prompt cache. |

At this checkout `bind_routes` drops both one-row executables and clears the verification map when the routing flags change. `bind_activations` in `crates/cuda/src/qwen4_runner/activation.rs` does the same when its revision changes. These operations protect against stale launches. For the sequence A, B, A they also force the original four-row executable to be captured twice.

## Decide which graphs are compatible

The runner already owns fixed model weights, a CUDA context and stream, slot memory and scratch allocations. Keep all retained executables within that runner. Distinguish two levels of selection.

1. The request selects an **execution configuration** describing the routing and activation work embedded in the forward pass.
2. Each launch selects a **variant** within the configuration. A greedy one-row launch needs a context flag. A verification launch needs the existing tuple of actual width, context flag, output kernel and proposal-score buffer presence.

The actual width matters because the attention indexer can shorten a request near a context boundary. The output kernel is `VerifyHead::Greedy`, `Sample` or `Program`. The last variant reads a program's sampling plan at a stable address. The proposal-score pointer is either null or a runner-owned buffer. Its presence changes the captured arguments even if the program ultimately selects the same width.

```text
one loaded runner
    |
    +-- selected configuration
    |       +-- greedy one-row short or long
    |       +-- verification map
    |               (width, short, head, scores)
    |
    +-- previous configuration with its own variants
    |
    +-- shared stable device buffers and model weights
    +-- one prompt cache with separate validity checks
```

A configuration needs all three routing flags. A ranking bias changes a null pointer into a pointer to the uploaded table. Dispatch counts insert a reduction. Per-launch labels also supply a footprint pointer to that reduction. Checking only whether a program observes the router misses the difference between totals and per-launch records.

For activation work, record the layer and the operation, including the site or selected head or expert and the bit representation of any steering scale. `activation_site` copies the scale by value and can select a different pointer offset for a different attention head. Keep the selected steering vector identity in the descriptor and upload the current values into the runner-owned allocation before launch. The target is fixed and `bind_activations` already verifies that the plan belongs to it. Two handlers that request the same read-only probe can share the GPU computation while consuming the resulting summaries independently.

Using the mode name as a key would merge two incompatible revisions of the same name and separate two equivalent aliases. Keying every graph by the entire mode revision prevents stale reuse but duplicates executables when only a host-side observer changes. Deriving the key from the captured work allows the existing handler dispatch, counters and request state to remain private to the session.

## Bound the number of retained executables

Keep the most recently used configuration and one previous configuration. Two entries are the smallest cache that can retain both sides of the A, B, A example. The current behavior is equivalent to retaining only the selected configuration. Keeping one entry per installed mode would tie GPU resources to the number of names an operator has created. The two-entry design deliberately favors repeated alternation over large scans. It imposes no two-mode limit on the registry.

Each entry has at most two greedy executables and $4 \times 2 \times 3 \times 2 = 48$ verification variants from the existing launch menu. The resulting upper bound is 100 retained single-slot graph executables. Capture them on demand. This count bounds the number of objects. Their memory cost depends on the recorded work and requires measurement. The bound excludes the unrelated graphs used by multi-slot methods.

The proposed cache stores the existing graph handles together and moves their ownership when the selected configuration changes. Keep the selection logic in a small module beside the runner. Exercise it with stand-in values in CPU tests so the state transitions can be checked without allocating CUDA memory.

```text
prepare a request with its pinned session
    finish outstanding use of shared storage
    bind the current route table, counters and activation plan
    derive key from those two resolved bindings
    if selected.key differs from key
        if previous.key equals key
            exchange selected and previous
        otherwise
            release previous if present
            previous = selected
            selected = empty entry for key

launch a verification round
    derive variant from actual launch parameters
    if direct execution is required
        run the existing direct launch
    otherwise
        if variant is absent
            capture, instantiate, upload and synchronize
            publish the executable only after success
        launch selected[variant]
```

Select once after both bindings have succeeded. A transition that changes routing and activation simultaneously must never create an intermediate entry combining the new routing mode with the old activation. Keep the existing preparation of sample rows, proposal-score buffers, activation vectors and route bias outside capture. Zero only the current request's summaries before computation and collect them after the last writer finishes.

`crates/cuda/src/runtime.rs` owns the lifetime of `GraphExec`. Its destructor releases the CUDA executable. Check that the preceding request has completed before replacing handles or writing to storage earlier launches might read. Use the existing stream completion points on normal generation and drain outstanding work on early exits. If preparing the activation plan fails after the route binding, clear the request's active flags before returning. A later request selects its configuration after binding its own session. If a captured allocation ever needs replacement, invalidate every entry referencing it before freeing it. No standby graph owns an independent copy of the prompt or of the routing and activation buffers.

### A control that cannot show a benefit

I replayed the order of the 64 `ACTIVATION_RUN` records in the DC-016 archive through a simple least-recently-used model. I represented both the disabled and restored arms as the same configuration and used each remaining arm as its own configuration. A first visit to a configuration absent from the retained set counts as a miss.

| Configurations retained | Modeled configuration misses |
| ---: | ---: |
| 1 | 15 |
| 2 | 15 |
| 3 | 15 |
| 7 | 7 |

The archive is `ttmp/2026/12/19/DC-016--gpu-activation-probes-and-model-interventions/scripts/graph.txt`. This calculation examines the order of the generation arms only. It ignores the separate scoring calls and the launch variants inside each arm. It predicts neither measured captures nor latency. The order visits several other configurations before returning to an earlier one. A useful benchmark needs a separate alternation test as well as a test that exceeds the bound.

## Keep prompt validity independent of graph compatibility

Prompt checkpoints contain numerical results. The routing bias can change the experts that produced a result while the pointer to the bias table stays the same. A different bias program can therefore share the previous executable but must invalidate its prompt state. Even a zero bias is treated conservatively as a distinct routing revision.

Preserve the tests in `begin_prompt` for the active `before_route` revision and `Hooks::edit_revision`. Moving from an edit back to no edit is a change too. A read-only activation probe yields no edit revision. Program replacements must receive unique revisions from the same registry. The checked identity should cover the plan and its approved vector contents. A later edit under the same public name must never inherit the previous revision's checkpoint.

After these checks, `PromptCacheKeys::lookup` in `crates/cuda/src/host.rs` checks scoring and draft participation. It can restore either the exact prompt end or a saved boundary that matches the start of the new prompt. A change from DFlash2 to ordinary decoding can invalidate this state even with the same prompt and routing. A probe attached to a full prompt hit sees only work executed after restoration. It cannot count a prefill that never ran.

Consider the following proposed test. Both route programs C and D select a bias table with the same layout but have distinct revisions. The run starts with a fresh process. All modes use the same short prompt, draft participation, verification width and output kernel. In this example each request reaches one graph variant, possibly launching it several times.

| Job | Extra forward work | Expected graph action | Expected prompt reuse |
| --- | --- | --- | --- |
| A | None | Capture A | Miss |
| B | Count dispatches | Capture B | Full hit |
| A | None | Select retained A | Full hit |
| C | Upload bias C | Evict B, capture biased variant | Miss |
| D | Upload bias D | Reuse biased variant | Miss |
| D | Same bias D | Reuse biased variant | Full hit |
| B | Count dispatches | Evict A, capture B again | Miss |

The final B both changes the routing revision to absent and returns to an evicted configuration. The third job needs neither a new executable nor new prefill. The fifth needs a new prefill even though the graph can be reused. These cases distinguish the two mechanisms without requiring a visible change in generated text.

## Measure execution at the point where the worker owns it

Add a serializable `ModeStats` and the method `Qwen4Cuda::mode_stats(&self) -> Result<ModeStats>` to the Hugging Face runner. In the service this runner is `CudaGraph::Qwen4Hf`. The similarly named `CudaEngine::Qwen4Tp1` wraps the separate GGUF implementation. Keep the measurement on the runner that actually launched the work.

The operator's `inference.complete` event should carry `sequence`, `mode_revision`, `queue_us`, `run_us`, token usage and an `execution` snapshot taken on the worker before another job can start. Use cumulative counters for configuration changes, evictions, successful captures, replays and direct launches. Count a replay only when the executable existed before this launch. Record resident configuration and executable counts as current values. Record the restored token count for the current request, never as a counter delta.

An initial capture followed by its first launch counts as one capture. A later launch of the same variant counts as a replay. A direct launch neither creates nor reuses an executable. Count only the eligible decode and verification launches so that prompt kernels do not inflate this denominator. Use controlled repeated variants to identify recaptures after eviction. A capture at a newly observed width is a first capture for that variant. Avoid an unbounded history of discarded executable keys in the runner.

`Context::mem_info` reports free and total device bytes. Record both, along with the executable counts. On the integrated GB10, the comments on `memory_for_slots` explain that reported free memory can change with host file cache activity. A difference in free memory between two requests is an observation of the whole device. It does not give the exact allocation size of a CUDA graph.

## Build the HTTP experiment

Use the DC-018 Python client in `tools/decoding-compiler/infer.py` to install the programs, create the modes and read the streaming responses. Keep the experiment driver in this ticket's `scripts` directory. Use operator access on an isolated server for warmup and detailed telemetry. Read credentials from the private operator fixture and exclude them, request headers and authorization files from saved records.

A compact first panel uses the two sample programs above, a host-only observer, the zero-bias control from `programs/zero.ts` and a read-only activation probe. The private operator example in the DC-016 ticket's `scripts/02-operator-example.py` shows the validated activation descriptor. Use the canonical path of the actual loaded model. An experiment that uses an intervention must also pass the existing operator checks. Graph reuse never authorizes an edit.

```text
install immutable revisions and retain the qualified names
run a real warmup for A and for B
record the baseline execution snapshot
for each panel in forward and reverse order
    launch the specified clients against the same server
    record submission, first text and terminal time for each
    keep the complete event, mode revision and output digest
    order the jobs by server admission sequence
    verify attribution and take consecutive counter differences
    report time and progress within each cache condition
```

Start simultaneous clients with a common barrier. Wait for all terminal responses before starting another panel. Compare a fixed mode, a serial alternating pair, concurrent requests for the same mode and concurrent requests for different modes. Use both A and B as the fixed control so that the cost of counting experts can be distinguished from the cost of switching. For a pair of overlapping clients record the observed execution order. Launch order in Python does not determine admission order in the server.

Separate the tests by the work they exercise.

- Run the A, B, A sequence from a fresh server to distinguish first capture from later use. Repeat it after warmup, then introduce a third configuration and revisit an evicted one.
- Run the same short prompt repeatedly to exercise full hits. For cold controls use distinct short prompts with no reusable checkpoint and check the reported cached lengths. Compare identical prompt sets across policies.
- Change only the host observer to exercise compatible modes. Change the measured layer or site to exercise different activation graphs. Repeat an earlier probe after the change and check which handler received the summary.
- Change the routing revision with the same bias layout. Verify a prompt miss and compare the resulting text and route observations with a run that selected that revision directly.
- Exercise ordinary greedy decoding as well as verification. Compare the captured run with `Q4_NO_GRAPH` enabled on a separate matched server invocation. Keep model files, quantization, context, device and sampling parameters fixed.

Keep one JSON line per request with its panel, input identity, qualified name, sequence, observed revision, timings, usage, execution counters, finish reason and digest of the concatenated text. Check counters against the admission order before subtracting them. An intervening unmeasured request can contaminate a delta. A missing terminal event, mixed revisions or unexpected output must remain visible in the report. A text digest establishes equality of rendered content. Exact token equality requires token IDs from the runner or a dedicated observation program.

Use the service's `queue_us` for admission-to-execution delay and `run_us` for time spent executing the job. Measure time to the first nonempty text and time to the terminal event at the client with a monotonic clock. Report the panel's sum of completed tokens divided by elapsed time from its earliest submission to its last completion. Adding the two concurrent client durations would count their overlap twice. Preserve the individual measurements for small panels. This design establishes whether captures recur and whether queueing is visible. It needs repeated matched samples before any conclusion about general throughput.

## Implementation and review sequence

1. Trace the two capture sites and `generate_inner`. Test the configuration transition function with A, B, A, C, D, D, B and independent variant lookups. Verify that the selected and retained entries never exceed the stated bound.
2. Move graph selection out of the two binding functions. Verify changes in each routing flag, probe site, layer, edit, head, score pointer and context. Exercise failure during binding and a callback stop. Check that the subsequent request sees its own buffers and prompt identity.
3. Connect the operator snapshot to the FIFO worker and test pinning by changing an installed mode while a job waits. Check the old revision on the queued job and the new one on a later submission. Confirm that an unprivileged response omits the execution snapshot.
4. Run the controlled and concurrent panels on Spark. Archive the build revision, device and server configuration, raw events with secrets removed, reduction commands and results under this ticket. Recheck the historical activation and routing controls for output and summary parity.

For an immediate source-level starting point, run the following commands in the repository root. They show the existing capture and checkpoint decisions and compile the width program to standard output.

```sh
rg -n 'bind_routes|bind_activations|begin_prompt|ensure_graph_m1|run_df2_round' \
  crates/cuda/src/qwen4_runner.rs crates/cuda/src/qwen4_runner/activation.rs
node tools/decoding-compiler/programs.mjs tools/decoding-compiler/programs/four.ts
```

## Later

- A larger or byte-budgeted cache needs measurements of the active configuration set and device headroom under real traffic.
- Multi-slot mode scheduling needs a resolution of the cross-shape disagreements in DC-013.
- Sharing checkpoints across several edited model states requires separate ownership of the relevant attention and recurrent state.
- Tensor parallel execution requires coordinated graph and buffer lifetimes on every participating device.
