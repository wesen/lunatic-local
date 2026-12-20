---
Title: Choosing legal speculative actions at runtime
Ticket: DC-006
Status: active
Topics:
    - architecture
    - intern-guide
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/host.rs
      Note: Decision rules and span guards
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Single slot and multi slot dispatch
    - Path: repo://crates/model/src/burst_draft.rs
      Note: SpecGovernor history
    - Path: repo://crates/model/src/qwen4_gpu.rs
      Note: DFlash MTP and burst selection
    - Path: repo://crates/serve/src/lib.rs
      Note: Queue scheduling and all greedy guard
    - Path: repo://tools/decoding-compiler/compile.mjs
      Note: Policy source and replay
ExternalSources: []
Summary: "Let verified programs select eligible proposals, verification widths and scheduling actions with reproducible decision records."
LastUpdated: 2026-12-19T20:54:03.357226757-05:00
WhatFor: "The loaded baseline reproduces the recorded choices and passes device stop and replay tests. Policy swaps preserve request state."
WhenToUse: "Requires DC-004 and the event definitions in DC-005. Compare against DC-001 through DC-003."
---

# DC-006 / Choosing legal speculative actions at runtime

At token position 2,045, Qwen4 has prepared sixteen input rows. A policy chooses sixteen. The runner executes three. This is a successful decision. Understanding which part of the system made each choice is the first step in replacing a controller without changing the meaning of generation.

This ticket gives an operator a way to change which work the engine attempts. A **policy** is a program that selects an action from a list the engine supplies at a particular instant. The engine still prepares memory, executes the forward pass, accepts a prefix and updates model state. A policy can prefer a draft method. It cannot decide to discard an unfavorable target token after seeing it.

## How a round makes progress

During prefill a model consumes the prompt and chooses its first output. That last emitted token remains to be consumed. Call it the anchor. A drafter predicts several possible following tokens. The target model evaluates the anchor and proposed inputs together. At the first disagreement, the target supplies a correction. Later rows depend on an incorrect history and are discarded. If all proposals match, the final prediction gives one extra output. A width of eight therefore covers one anchor and seven proposals.

A committed history contains the inputs an engine has retained. To resume generation, the engine also needs its pending anchor, recurrent state and the correct positions in its attention cache. A worker can finish computing more tokens than it reports when an output limit intervenes. This is why a runnable action depends on the current state and why its result must be resolved once.

```text
ready inputs     [anchor, d1, d2, ..., d15]
policy request    16
index boundary    2048 - 2045 = 3
executed inputs  [anchor, d1, d2]
target result    [correction, ignored, ignored]
next position     2046
```

The three-row launch uses short-context attention and direct dispatch. An attention indexer changes the implementation at position 2,048. `verify_span` keeps one launch inside one regime. The next decision is made at 2,046 because only the first result was retained. Neither the requested width nor the executed width determines the advance by itself.

## Run the archived decision experiment

On `research/decoding-compiler` at `0a3d1c4`, run this Python 3 program from the checkout root. It loads a recorded stream of eligible single-slot requests and builds a width menu from each ready span.

```sh
python3 ttmp/2026/12/19/DC-006*/scripts/01-replay-choices.py
```

The experiment reproduced all 111 natural decisions, including 22 shortened by the index boundary. Another 192 first blocks were injected by the qualification harness. They bypassed the policy and are excluded. Always asking for eight rows would change 48 of the 111 requests for a width. This is a useful negative control. A replay test should detect a policy that ignores its inputs.

The replay fixes the recorded entry states. An alternative that succeeds on a longer prefix will reach different future positions. Estimating end-to-end time by summing only the times of the old decisions would ignore that effect. Use replay for decision correctness and a new device run for performance.

## Find the three decision sites

There are three related control problems in this checkout. They have different owners and legal actions. Begin with the width case on Spark. Add the other two at their own sites so that one backend never advertises operations implemented only in another.

### A. Choosing the verification width

In `crates/cuda/src/qwen4_runner.rs`, `Qwen4Cuda::generate_inner` constructs a block and may extend it with periodic or suffix history. The history search is gated in part by recent acceptance. The value `ext_w` expresses how many rows have already been initialized. Read it after extension and before the plan is selected. The runner has already prepared a proposal at this point.

In `crates/cuda/src/host.rs`, `RoundPolicy` is a Rust enum. `DflashRound::choose` handles native, fixed and generated choices. `DflashRound::adaptive` computes the confidence and expert-adjusted scores. `DflashRound::new` applies `verify_span`. Keep this last function as the authority on executed span. `run_df2_round` decides between captured graph replay and direct launch.

A graph is a previously recorded sequence of GPU operations with concrete argument bindings. Changing a plan cannot make an incompatible capture valid. In particular, confidence requires the proposal producer to write an additional buffer. The existing graph key distinguishes this binding. The current study path allocates that buffer. Request admission must provision it for a live policy that needs it.

### B. Choosing a proposal

Read `Qwen4Gpu::generate_stream_spec` in `crates/model/src/qwen4_gpu.rs`. On this path an edit prediction or repeated suffix can supply a retrieval proposal via `ShadowBurstDrafter`. DFlash2 and multi-token prediction (MTP) are neural alternatives depending on the loaded model. `SpecGovernor` in `crates/model/src/burst_draft.rs` tracks cost and yield. Search for `burst_prop`, `use_burst` and `flush_pending_mtp`.

The runner can owe an MTP update that uses the previous target activations. A retrieval burst may overwrite them. Resolve this dependency before issuing the burst. The policy sees the eligibility of retrieval. The engine owns the flush, remaining context calculation and proposal preparation.

The single-slot CUDA runner has a different state transition. Its fused round prepares a next draft. Its ordinary tail in `generate_inner` does not advance the drafter in the same way. Offer ordinary generation for the remainder of the request when that transition is qualified. Re-entry to DFlash after an ordinary interval needs an explicit state catch-up and a qualification case before becoming an eligible action.

### C. Scheduling a compatible group

In `crates/serve/src/lib.rs`, `pick_next_aged` preserves an aging rule for queued requests. `drain_generation_queue` builds active slot, token, position and sampling arrays. It checks `all_greedy`, `spec_cooldown` and `can_batched_spec` before `step_batched_spec_slots`. The ordinary step is `step_batched_slots`. In `crates/cuda/src/qwen4_runner.rs`, inspect `can_batched_spec` for capacity and context limits.

Expose selection among compatible actions for the current active group. Preserve aging and cancellation in the service. A sampled neighbor removes grouped speculative verification from the menu. It does not give the policy permission to make that neighbor greedy. If slots are reordered, move request identity, position, random state and output destination together.

## API design for a checked decision

DC-004 supplies the program loader, bounded interpreter and per-request attachment snapshot. DC-005 supplies observation and aggregate maps. Add a result type for **one selection**. Allow several independent observers but only one active selector per decision site. A second selector can run in observation mode for comparison. The following API is proposed.

```text
select_proposer(view, menu)      -> ActionId
select_verify_width(view, menu)  -> ActionId
select_batch(view, menu)         -> ActionId

enumerate(state, readiness, capabilities) -> LegalActions
resolve(actions, choice, current_version) -> BackendPlan
execute(plan)                             -> Ticket
finish(ticket, stop_rule)                 -> Outcome
```

An action ID refers to a specific entry in this menu. Use an opaque type so arithmetic cannot turn an integer width into permission to run it. The menu carries the slot identity, the generation of that slot, the decision sequence and backend capabilities. Generation changes when a slot is reassigned. Sequence distinguishes two decisions made by the same owner. A batch carries the participant versions together.

A **ticket** here is the private runtime handle to one in-flight operation. It owns the version, outstanding completion event and any tentative state. It has no cloning operation. Resolve by consuming the handle. If a worker is cancelled with work pending, quarantine the affected slot until its last writer has completed, then use the existing reset or checkpoint protocol. No policy operation publishes arbitrary cache lengths.

```text
current state -> enumerate -> choose -> revalidate
        ^                                   |
        |                              execute plan
        |                                   |
        |                          ticket owns results
        |                                   |
        +------ next decision <------- resolve once
                                            |
                                      stop and release
```

Validate the choice immediately before dispatch under the state owner's control. If the slot changed before any draw, discard the stale choice and use the newly valid native decision. Once a target draw is known, selectively retrying it changes the output distribution. Preserve the resolved outcome or end the request. Keep a record of why an action was unavailable separately from why the policy preferred another.

## Loading the baseline and the alternatives

A proposed source program can express the native preference order as follows. The compiler checks menu membership paths and returns a menu-issued ID. Keep `native` available as the engine's choice for this decision.

```ts
on("select_verify_width", r => {
    if (r.has(16)) return r.pick(16)
    if (r.has(12)) return r.pick(12)
    if (r.ema < 2.15 && r.has(4)) return r.pick(4)
    if (r.has(8)) return r.pick(8)
    return r.native()
})
```

The tests in `has` ask whether a requested width is available. A successful `pick` returns its action ID. Keep the requested action in the trace even if two entries produce the same shortened launch. Otherwise a mismatch in preference can go undetected at position 2,045.

The exponential moving average `ema` starts at 3.5 and updates to 0.7 times its old value plus 0.3 times matched proposals. The threshold and constants reproduce the current implementation. Use single-precision comparisons. The source vectors in `crates/cuda/src/host/vectors.txt` include neighboring representations at the threshold. Reuse the lowering and checks in `tools/decoding-compiler/compile.mjs` and the DC-004 capability schema.

The adaptive policy compares widths four and eight by estimating additional progress. Form successive products of the seven available draft confidences. Add products ending at positions four through seven. These estimate the four ways an eight-row block can expose an additional output. The historical fitted threshold is approximately 1.6287. Keep full precision from `crates/cuda/src/host/generated.rs`. The distinct-expert and grouped-work variants divide the score by the relative work estimate from DC-003. Expose the read-only score inputs as authorized features. Never expose the future target draws to improve the choice.

### Following a policy change through the service

A proposed controller file declares its decision site and the features it reads. The compiler emits a typed result instruction in the DC-004 artifact. Store the selected program revision on the request when it enters the queue. Build the view from the actual runner state each time the hook fires. For a group, use a shared scheduling decision only when the requests are compatible with the selected policy. A newly attached group selector must not reinterpret an old request's pinned policy.

```text
view, menu = engine.choices(slot_versions)
id = program.choose(view, menu)
if observation_mode:
    compare(id, menu.native_id)
    id = menu.native_id
plan = engine.resolve_current(menu, id)
ticket = engine.execute(plan)
outcome = engine.finish(ticket, stop_rule)
history.record(outcome)
```

Read history only from completed decisions. During a shadow trial the candidate's answer is logged while native execution proceeds. Its observations therefore describe the native trajectory. Log the hook and artifact revision, menu, feature presence and floating-point bits, selected ID, actual span, launch kind and resolution. This makes an individual decision reproducible without a model.

## Implementation checkpoints and tests

1. **Extract a width menu.** Use the current ready count and backend guards. Replay the archived experiment and all generated vectors. Add a negative test with sixteen requested from eight initialized rows. The verifier should identify `width 16 requires 16 ready rows` at the unguarded branch.
2. **Attach in observation mode.** Compare the entire plan including attention mode. Deliberately change the threshold to exhibit a disagreement. Check that observation never changes the native result. Exercise replacement during a request.
3. **Enable selection.** Run forced rejections at every candidate, full acceptance, partial callbacks and subsequent prompt append. Compare retained positions and token IDs with the DC-001 reference. Include stale action IDs and a cancelled slot subsequently reused by another request.
4. **Add proposer and group decisions.** Test a pending MTP update followed by retrieval on its supporting backend. On CUDA test an all-greedy group, a sampled neighbor, a finished slot and a context boundary. Verify output routing and queue aging. Do not claim model-side GPU coverage from a CUDA width test.
5. **Measure the loaded policies.** Repeat the DC-003 panel after warming each policy on each prompt. Its generated baseline had identical widths and measured 134.495 tokens/s against 134.775 native. Confidence reached 137.827 on that workload. Use those historical figures to interpret a new run. Measure the timing budget for the target workload separately. Record interpreter time, feature costs, callback gaps and total delivered throughput for the new implementation.

Completion means the operator can replace a live selector, reproduce a recorded choice and explain both the selected and executed action. A three-row launch following a choice of sixteen should be an expected, searchable outcome.

## Later

- Arbitrary draft trees require a new verification and state-retention contract.
- Migration between devices requires transfer of outstanding state and random streams.
