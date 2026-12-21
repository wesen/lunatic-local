# Loading inference programs

Install the parser with `npm ci --ignore-scripts` in this directory and initialize
the compiler-toolkit submodule. From the repository root compile the example
on the authoring machine. The server needs only the resulting JSON.

```sh
node tools/decoding-compiler/programs.mjs tools/decoding-compiler/programs/widths.ts > widths.json
cargo run --locked -p inference-programs --example replay -- widths.json < ttmp/2026/12/19/DC-002*/scripts/compiled.log
```

Build the CUDA CLI as in README.md. Create a fresh, private directory with
`mkdir -m 700 private`. Start the single-slot Qwen4 CUDA server with
`--program-socket private/control.sock` in addition to its normal model and
draft arguments. No listener runs by default. The socket grants control to
local processes with access to that directory. Use a new socket name if a
previous process was terminated by a signal.

```sh
lunatic-local programs --socket private/control.sock attach widths.json
lunatic-local programs --socket private/control.sock list
lunatic-local programs --socket private/control.sock inspect widths
lunatic-local programs --socket private/control.sock replace widths tools/decoding-compiler/programs/first.ts
lunatic-local programs --socket private/control.sock detach widths
```

Run the TypeScript form only from a trusted checkout. The input is parsed,
never imported. The compiler accepts on() and shadow() handlers, named counters, a
counterMap indexed by an event expression, and state("name") cells starting
at zero per request. State assignment uses the DSL's const binding as a cell.
Operators are +, -, *, ordered comparisons, ==, != and if/else. Numbers in
the artifact are rounded to f32. Scalar evaluation uses f64. Map keys and
increments must be nonnegative safe integers. Inspect dropped and saturated
before interpreting totals. Replacement starts new maps at the next request.

The loader caps a revision at 64 KiB, 256 forward-only instructions, 32
registers and 256 occupied counter keys. At most 16 live programs bound a
single event to 4096 instructions, 1 MiB of serialized input and 4096 live
counter keys plus the cost of revisions pinned by active requests. The
register array takes 256 bytes. These are conservative deployment budgets,
not latency guarantees. The admission tests cover rejected jumps, undefined
registers, field access, stale versions and full maps.

## Typed programs and modes

Use `inference.mjs` to compile a deployment document containing several
programs, named modes and optional client-side inference functions. Run
the compiler on the authoring machine with the dependencies above.

```sh
node tools/decoding-compiler/inference.mjs tools/decoding-compiler/programs/code.inference > code.json
node tools/decoding-compiler/inference.test.mjs
```

In `programs/code.inference`, the `FastCode` mode binds a width selector,
a metrics observer and a sampling transform. The selector reads one
request's previous match count. The observer exports a `rejection` stream
and returns counters and a histogram by verification width. The sampler
changes the target distribution. Use `programs/feedback.inference` to
study a request-scoped width decision without changing the sampler.

With an authorized `infer.Client` instance, load the JSON once and use the
returned revision for each invocation. The client runs the function plan
and sends the selected mode to the server.

```python
import json
from inference_functions import Functions

with open("code.json") as source:
    document = json.load(source)
pins = client.install(document)
result = Functions(client, document, pins).call(
    "GenerateCode", input="Write a Rust function to sum a slice of i32."
)
print(result["text"], result["metrics"])
```

Declare numeric parameters and state before the handlers that use them.
The compiler checks `u32` and `f32` literals at specialization time. Equal
bindings share a definition. Different bindings receive distinct names.
State defaults to zero and nonzero initializers run at `request_start`.
Only that hook and `round_end` may write shared state. Scalar arithmetic
uses the interpreter's existing f64 registers. Inspect dropped aggregate
updates and saturation alongside counter and histogram values.

The available fields for each hook are in `crates/inference-programs/schema.json`.
An `emit` statement gives its channel and ordered field names. Every emit
on that program and hook must use the same schema. Round history uses
positional `remember(...)` and `trigger("reason")` calls. A final
`return {name, ...}` in `request_end` selects declared counters, maps or
histograms updated by the program. Mode `output` declarations check that
the named outputs exist. The server independently verifies the emitted
artifacts and enforces admission policy.

## Request history

Declare maps once above the handlers. The compiler emits one version-1
handler or a version-2 object with a handlers array. The instruction budget
applies across all handlers. A hook occurs once within a revision. One active
selector or transform owns each action across revisions. The registry validates
and replaces the whole object atomically.

In a bundle, request_start and round_end can load and store numeric cells.
select_verify_width and request_end can read them. All other hooks have no
access to these cells. Pure transforms also cannot emit events or update maps.
A selector sees only previous resolutions. A failed delivery can end the request
before all produced tokens were sent. Shared cells follow the admission binding
through completion and are released with the last clone. Counters, histograms
and the event queue belong to the revision. Each event identifies its hook.

Compile programs/feedback.ts and pass the JSON path to
`cargo run --release -p inference-programs --example feedback -- PATH`
with the DC-001 dc1-qual.log on stdin. The example checks each decision
against a Rust controller and reconciles exact latency bins including drops.
The replay follows recorded resolutions even if its answer differs from the
original governor. Live behavior requires a fresh server request.

## Live observations

See schema.json in crates/inference-programs for hook field names. The
single-slot text queue pins the program set at enqueue. Each observer has
a private state frame. request_end reports sent IDs accepted by the service
channel, not bytes received by a remote client. Outcomes 0, 1, 2 and 3
denote no recorded single-slot completion (including pre-execution drop),
completed, cancelled and failed. round_end.callback_count includes attempted
callbacks. sample_end includes produced outputs beyond a terminal limit.
draft_end includes the final prepared proposal.

Use `programs --socket PATH watch NAME` for a continuous reader or
`programs --socket PATH drain NAME` for one page. A reader consumes events.
Each carries a request ID, sequence within the revision and values in emit
argument order. Sequence gaps and lost indicate queue pressure. The queue
holds 256 events of at most 32 values per revision. Counters continue to
update even when events are dropped. Histogram maps use exact integer bins.
The acceptance, stream, prefill, latency, draft, requests, verify and samples
examples compile with the same command as widths. Expert records require
the DC-008 device producer.

## Changing execution

Attach native, confidence, distinct, groups, plain or batch the same way.
Use shadow("select_verify_width", ...) to record a proposal while retaining
the native choice. Inspect counters read native/proposed/applied, in that
order. A pick outside the current menu resolves to native. The engine still
clamps spans to context and available rows. An active selector is unique per
hook. The operator list and inspection responses include a versioned contract
with the role and visible field reads per handler. An observer reports facts,
a scheduling handler proposes a menu entry, and a semantic edit changes
the target and needs a matching ordinary reference.

Batch proposals require compatible revisions. Both DC-013 fixed-membership
greedy runs changed token rankings on both slots. The service therefore
offers the native action alone at select_batch, counting a different pick as
ineligible. Use perf_qwen4_cuda --diagnose-batch with two slots for the
controlled comparison. No measured result qualifies cross-shape equivalence.

Compile native.ts to native.json and run

    cargo run --locked -p inference-programs --example replay -- native.json < ttmp/2026/12/19/DC-002*/scripts/compiled.log

On a CUDA build, perf_qwen4_cuda --program native.json --qualify-rounds
also needs the normal model and draft arguments. Use the DC-001 and DC-002
checkers against its output. The burst fixture targets the model-side
proposer, independently of the CUDA path.

## Reading complete target rows on single-slot Qwen4 CUDA

The typed `on logits` handler observes the finite FP32 scores projected by the
Qwen4 HF target before any `transform_logit`, sparse edit or grammar mask. It
requires one CUDA device, one slot, and a head that materializes each row of
at least two scores. Use positive temperature for the standalone examples in
[rows.inference](programs/rows.inference). Greedy generation requires a
programmed head, as in [margins.inference](programs/margins.inference).

```text
program Scaled {
  param factor: f32 = 0.5
  device counter rows
  on logits(r) {
    let pair = top2(r.values * factor)
    rows += 1
    observe margin(pair)
  }
}
```

`r.values` accepts the scalar map operations on each score, including
multiplication by a finite factor of magnitude at most one and a finite,
ordered clamp. Only the reduction sees the mapped values. `top2` selects
distinct token IDs, breaking ties by smaller ID. `margin` subtracts the
second score from the first after conversion to binary64. `observe` writes
a private per-row summary. Only the evaluated row count is exported here.

To retain distributions and selected events, see
[Target score margins](INFERENCE.md#target-score-margins). A mode may own
one row observer. Its count includes verification rows that never become
delivered tokens. `execution.row_probe` reports the pinned revision, cache
reuse, module preparation, graph preparation, completed head and row counts,
and final counter readback time. Graph preparation covers the whole launch
sequence. The runner clears the counters between requests, including when
the graph is reused.

## Sampling on single-slot Qwen4 CUDA

For a dense device transform, see [Compiling a logit transform to CUDA](INFERENCE.md#compiling-a-logit-transform-to-cuda).
The typed `transform_logit` handler runs on projected scores before these sparse edits.

By default, the before_sample program runs on the host for each prospective target
row, including position zero after prefill. It reads index, previous_id
(the last prompt token at index zero), temperature, top_k, top_p and min_p.
A transform must be pure. The engine applies mask(id) and bias(id, delta)
in order before ranking. A mask removes the ID. temperature(x), top_k(k),
top_p(p), min_p(p) update that row. square() squares retained probability
weights after filtering. The draw uses the request seed and logical output
position. Inspect calls counts tentative rows too. See mask.ts, sampler.ts
and square.ts. These programs change the target distribution.

Supply valid vocabulary IDs, finite adjustments, nonnegative temperature,
integer top-k and probability controls between zero and one. Retain at
least one eligible ID. The CUDA head keeps its native shortlist limit of
256 and greedy cutoff. The host FP32 API uses its existing limit of 64.
Use Session::sample_plan and model::program_sample::{distribution,draw}
to exercise the host path. The two backends have separate random streams.
Multi-slot, TP2, FP16 and multimodal requests are outside this contract.

### Opting into a compiled sampler

Put `s.fuse()` first in the handler to compile a single sampler with NVRTC.
Compare the two modes with the same input, seed, output limit and cache state.

```text
program Scale { on transform_logit(x) { return x.value * 0.5 } }
program Filter { on before_sample(s) { s.min_p(0.1) s.top_k(20) } }
program Fused { on before_sample(s) { s.fuse() s.min_p(0.1) s.top_k(20) } }
mode Staged { use Scale use Filter }
mode Combined { use Scale use Fused }
```

For a straight-line handler with no field reads, the worker evaluates the
program once per binding and embeds the specified controls and ordered edits.
Unspecified controls still come from the request. Branches and field reads
retain the checked per-row host plan. Both forms fuse any dense map into the
sampling block. Inspect `execution.sample_policy` for the compilation and
load times, reuse flag, projection count and evaluated rows. A projected row
can be discarded by verification.

In an authorized application profile, a sampler with `s.fuse()` also moves
mask construction to CUDA. The host still determines the live prefix and
advances the cursor after a successful delivery. Mode selection alone
cannot grant profile access. The opt-in can cost more than staged execution,
particularly when the standalone dense map has more parallel work available.

## Request-scoped application profiles

For a single-slot, single-device Qwen4 HF CUDA server, add
`--host 127.0.0.1 --decoding-profiles private/profiles.json`. The operator
owns this file. The feature is off by default. Keep bearer credentials private
and use the lowercase SHA-256 hex digest of each credential as the key in
`access`. Replace the placeholder and use the loaded model directory name.

```json
{
  "model": "q4",
  "max_work": 80,
  "max_pinned_profiles": 2,
  "access": {"<credential digest>": ["answer"]},
  "profiles": {"answer": {"outputs": ["true", "false"]}}
}
```

Send `Authorization: Bearer <credential>` and include
`"decoding_profile": "answer"` and `"reasoning_effort": "none"` in a
text-only `POST /v1/chat/completions` request. Omit stop strings and
predictions. The response header `x-decoding-profile-revision` identifies
the pinned catalog generation within this server. Replace the file atomically.
The next admission reloads it. Previously queued jobs retain their own revision.
Unprofiled calls continue to use the server defaults.

- Supply nonempty prefix-free UTF-8 strings in `outputs`. Every whole token
  must allow completion within the remaining generation and context budget.
  The last required token ends generation immediately. A stream can expose a
  prefix before cancellation. Only a successful finish establishes completion.
- Alternatively, supply the exact request `tools` array and finite `calls`
  such as `[{"name":"lookup","arguments":{"urgent":true}}]`. Each tuple
  represents one permitted call. Registration checks declared arguments,
  top-level types, required keys, enums and a Qwen4 tokenizer/parser round trip.
  This is a finite tuple allowlist with no general JSON Schema evaluation.
  The server emits a complete tool delta only after the closing control ID
  and successful generation.
- An optional `sampler` holds one compiled `before_sample` JSON program.
  Omit `mask` operations and detach any other active sampling selector.
  The grammar applies after bias edits and before ranking. For a host fixture
  pass `Some(words)` as the mask to `distribution` or `draw`, one bit per ID
  in increasing order in 32-bit words, or `None` for no grammar.
- The file shares the 64 KiB artifact cap. Compilation charges `max_work`
  one unit per substring byte examined and per matching token ID. With one
  token per distinct byte string, the example needs at most 30 units for
  `true` and 50 for `false`. Allow more for duplicate vocabulary entries.
  Size `max_pinned_profiles` for the old and new catalogs plus any older
  queued revisions. Two profiles cover one replacement of this example.

See `ttmp/2026/12/19/DC-015*/scripts/live15.py` for a synthetic loopback
exercise with ordinary decoding, DFlash-2, streaming, tools and cancellation.

## Measuring and changing expert selection

Use single-slot Qwen4 CUDA with eight routed experts per row. Compile
expert-count.ts for request totals, experts.ts for the first layer, and
expert-flood.ts to test loss accounting. The engine launches one trusted
CUDA block after each fused or split router. It copies a bounded table to
pinned storage once at request completion, waits for that stream and
dispatches expert_dispatch for every nonempty layer and expert pair.

- hits counts row assignments, including tentative rows and uncached prompt
  work. groups adds ceil(hits in this launch / 8) per launch. It estimates
  packed work even on implementations with a different tile shape.
- rows and split_rows are layer totals repeated on each record. Do not sum
  these fields across experts. revision identifies the active router, or
  zero when the model uses its unmodified router.
- errors is a layer bit mask. Bits 0 through 7 indicate invalid IDs,
  repeated choices, invalid weights, packed single-row descriptor mismatch,
  normalization error, bad offset span, inconsistent source mapping, and
  total assignment mismatch. The probe never changes a selected ID.

The before_route transform accepts layer and experts. Its `bias(id,delta)`
adds a finite ranking adjustment. The optional `rank_scale(id,gain)`
accepts a gain from zero through one. For each expert, gains multiply
and biases sum in source order within each group. Both Qwen4 softmax paths
evaluate `gain * original_score + bias` with separate FP32 rounding at
multiplication and addition. Weights use the original scores of the
selected entries. The program runs once per layer when the revision changes.
zero.ts tests a zero adjustment. router.ts strongly favors expert zero in
layer zero and can change completions. The runner invalidates prompt state
on a change of routing revision, including detach. A change in buffer
presence evicts captured single-slot graphs. Observers keep the same model
identity. See DC-008 scripts/live8.py for both modes. Start a second server
with Q4_NO_GRAPH=1 for the direct comparison, after stopping the first.

## Conditional round history

Attach diagnostics.ts to count rows, rejected rows, attempted callbacks,
missing callbacks, control time and elapsed time. It publishes a history
when a DFlash resolution invariant fails. The final field is the last failed
check number in source order. A partial callback can be valid. Attach
delivery.ts to capture that case independently.

Only round_end admits remember(values...) and trigger("reason"). Each
may appear at most once in the code of that handler. Recording retains
the latest 32 observations per bound request in insertion order. Trigger
moves all currently retained rows into the revision event queue. Rows
carry capture.id, reason, zero-based index and length. A full page uses
at most 8 KiB of scalar payload. A full revision queue can drop a suffix.
Inspect recorded, overwritten, captures, generated and lost. Generated
includes ordinary emissions. Overwritten counts evictions before a trigger.
A request that finishes without triggering releases the remaining history.

## Collect and compare single-request traces

Use the repository root as the working directory. The supported live input is
one plain text, non-reasoning, greedy Qwen4 CUDA chat at a time on an exclusive
loopback server with DFlash2, one slot, a private operator socket, and the
observatory.ts program. Reserve the trace name and use a new output file.
The collector is the only reader of that revision's destructive queue.
Choose a workload ID in the manifest. The body is used only for the request.
Do not put private input text into the manifest.

```sh
tool=tools/decoding-compiler
ctl=(./lunatic-local programs --socket private/operator.sock)
"${ctl[@]}" attach trace "$tool/programs/observatory.ts"
python3 -B "$tool/capture.py" --socket private/operator.sock \
  --manifest manifest.json --body request.json --port 18764 --live native.jsonl
"${ctl[@]}" detach trace
python3 -B "$tool/observatory.py" timeline native.jsonl
```

For a minimal manifest supply `{"workload":"case1","policy":"native","model":"q4","draft":"DFlash2"}`.
Add device, precision, seed, cache preparation, build and checkpoint identities
for experiments. `request.json` is a chat completions body. The collector
sets streaming and usage reporting. Prime the same request **before**
attaching the trace for a warm comparison. For another policy attach
`feedback.ts` or `four.ts` separately, repeat with the same workload ID and
appropriate policy name and use a new destination. The collector uses the
existing programs CLI for list, inspect and drain. It records versioned
metadata, ordered pages and final cumulative counters. It stores digests,
timings and usage. It does not save chat text.

```sh
python3 -B "$tool/observatory.py" compare native.jsonl feedback.jsonl
python3 -B "$tool/observatory.py" panel ttmp/2026/12/19/DC-011*/scripts/paired.jsonl
```

`width_decision` includes the active selector's proposal. Zero denotes
delegation. The revision is zero when no active selector owns the hook.
Shadow suggestions remain in that program's counters. `features` indicates
whether scoring was enabled by a selector. The probe never asks CUDA for
additional scores. The reported application is the selected request before
span clipping. Compare it to `round_end.width` for the actual launch.

`delivery` fires after each successful single-slot text channel send.
Its timestamp starts at generation. The delivery p95 uses the nearest
rank among successive send intervals. Client gaps measure receipt of
nonempty text chunks. `execution_ns` accumulates host interpreter time,
including waiting for statistics access and excluding external collection.
Inspect the capture's final loss delta and revision before relying on replay.
The layer-zero filter is deliberate. All-layer expert emission can exceed
the queue within a single completion even with a concurrent reader.

## Proposal and expert measurements

On single-slot Qwen4 CUDA with DFlash2, a `select_verify_width` handler can
read `p_min`, the minimum over the first four draft probabilities. A selector
read enables proposal scores. The `features` flag in `width_decision`
reports this even when only the minimum is read. A width observer alone
does not enable the producer.

The fields `last_distinct`, `last_groups` and `last_width` describe the
preceding resolved verification launch. The first two sum layer counts
over its first `min(width, 8)` rows, and the third gives that prefix length.
The first decision has zero history. Requesting history enables device
counting. For a width-only baseline, keep the preceding width in a state cell
updated at `round_end`. The [paired experiment](../../ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/04-held-out-results.md)
compares both choices.

`expert_launch` reports totals for the first four and first eight rows,
clipped to actual width. Because each token routes to eight distinct experts,
every expert in either prefix occupies one eight-row group. `expert_layer`
also exposes full-launch distinct experts, groups, assignments and errors
for each layer. Both hooks run after the existing verification fence. Count
loss before joining records, especially when collecting all layers.

Only enable `delivery_id` for a trusted operator on an approved workload.
The event contains the raw token ID and zero-based send index. Use the
ordinary `delivery` hook for timing without recording reconstructible content.

## GPU activation summaries

On a single-slot Qwen4 CUDA engine, use the private program socket and the
[operator example](../../ttmp/2026/12/19/DC-016--gpu-activation-probes-and-model-interventions/scripts/02-operator-example.py) to
generate a version 1 `activation_summary` artifact. Its `activation` member
specifies the canonical model path, layer and operation. A probe can select
`mlp_input`, `projected_block`, a QSA head or an expert. Only summaries
leave the device. Read the example for the field order, then inspect and
drain the attached revision with the usual programs commands.

A model edit requires a separate startup option,
`--activation-policy /private/policy.json`. The operator owns this regular
file. Keep it inaccessible to group and world writers. The vector is part
of the policy. An attachment selects its name and an approved scale.
`zero_head`, `zero_expert` and `zero_layer_updates` require explicit
ablation permission. Changes affect subsequent requests using the revision.
Edits invalidate prompt reuse on revision changes and detach. Any probe
change invalidates captured launch graphs that depend on the binding.

The [matched study](../../ttmp/2026/12/19/DC-016--gpu-activation-probes-and-model-interventions/index.md) includes the
control runs and the difference between prefill, generation and verification.
Summaries of verification include rows whose tokens were never committed.
