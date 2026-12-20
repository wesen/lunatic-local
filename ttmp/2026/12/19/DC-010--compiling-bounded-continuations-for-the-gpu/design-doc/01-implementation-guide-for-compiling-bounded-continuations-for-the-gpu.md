---
Title: Implementation guide for compiling bounded continuations for the GPU
Ticket: DC-010
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Device acceptance and state advancement
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Direct and captured continuations
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Capture and stream synchronization
    - Path: repo://ttmp/2026/12/19/DC-008--programmable-gpu-execution-and-expert-routing/scripts/02-compare.py
      Note: Graph parity checks
ExternalSources: []
Summary: Trace host decisions between CUDA graphs, measure the maximum removable time and condition a bounded continuation experiment on that evidence.
LastUpdated: 2026-12-19T22:52:42.995827149-05:00
WhatFor: Establish whether moving dispatch to the GPU can improve warmed Qwen4 DFlash2 throughput.
WhenToUse: Read before profiling the inter-round gap or extending the compiler and CUDA runtime for E4.
---

# Compiling bounded continuations for the GPU

A Qwen4 DFlash2 verification round already runs several dependent operations on the GPU. The target evaluates candidate tokens, a kernel finds the accepted prefix, other kernels update model state, and the drafter prepares the next candidates. The CPU still regains control between rounds. This guide explains how to measure the part of that interval that a device decision could remove. The measurement determines whether to extend the compiler.

**Scope and status.** The code paths and archived measurements below exist in this repository. The additional timestamps, continuation representation and device execution experiment are proposed work for DC-010. The first comparison uses one GB10, one active slot, fixed Qwen4 target and DFlash2 draft weights, the same greedy numerical path, the same tokenized requests and the same cancellation contract. Each tested shape must pass DC-013's output and state checks, referred to here as E1. Proposal §§4.7 and 6.5 call the subsequent performance experiment E4. The [ticket index](../index.md) states its decision criterion.

## Follow a single verification round

A **verification row** is one target input position. At the start of the round the engine has already selected the next input token, called the **anchor**. The ordinary eight-row DFlash2 block holds the anchor and seven proposed successors. The target output at row zero predicts the token that would occupy row one. Comparing each successive prediction to its proposed successor determines the number of consecutive matches. A mismatch ends the comparison. When every proposal matches, the final target row supplies an extra prediction.

For an illustrative four-row round, let the proposed inputs be `[A, B, C, D]`. Suppose the target predicts `[B, C, X, Y]` with `X != D`. The first two proposals agree. The accepted target inputs are `[A, B, C]`, and the new output tokens are `[B, C, X]`. The new anchor is `X`. The target evaluated `D` speculatively, so `Y` cannot determine a subsequent output on the chosen prefix.

```text
row                   0   1   2   3
target input          A   B   C   D
target prediction     B   C   X   Y
compare with          B   C   D   -
match                 +   +   -

retained inputs       A   B   C
produced tokens       B   C   X
next input anchor             X
```

Read `q4_df2_accept_advance` in `crates/cuda/cu/qwen4_dflash2.cu` alongside `launch_df2_round` in `crates/cuda/src/qwen4_runner.rs`. If `m` tokens match in width `w`, then `0 <= m <= w - 1` and the device advances by `m + 1`. The kernel writes this latter count to `d_accepted` and the next input to `d_anchor`. It also writes a pinned result record that both the device and host can access. Element zero gives the count, subsequent elements hold the tokens, and element 63 carries the next position. Reading these fields on the host requires completion of the device writes.

The **published** prefix may be shorter. In the archived greedy trace at position 49 in DC-001's `scripts/dc1-qual.log`, width 16 yielded 14 matches. The device advanced to 64. Only six tokens remained in the request budget. The trace records 15 retained inputs, 15 produced tokens and six deliveries. A device policy that starts another round solely because it sees a valid next anchor has already missed a termination condition. Any later cache reuse must be justified against the prefix the service can actually reuse.

## Identify the existing execution boundary

Start in `crates/cuda/src/qwen4_runner.rs`. `generate_inner` pins the program session for the request. `generate_pinned` handles prefill, the first output, iterative verification and the final context boundary. Instrument the repeated section separately from prefill and the final single steps.

```text
CPU   choose plan and prepare inputs
             |
             v
GPU   forward -> head -> accept and advance
                             |
                 recurrent and history updates
                             |
                 draft state and next block
                             |
CPU   wait returns <---------+
      read result -> run callbacks -> update history
                            |
                 prepare successor inputs
                            |
GPU                  next target operation
```

Several dependencies determine where a continuation may start.

- `DflashRound::choose` and `verify_span` in `crates/cuda/src/host.rs` choose the requested width and shorten it before crossing the indexer budget. Extension from token history can make twelve or sixteen inputs available. Near a boundary, even a legal request can yield a smaller effective width. For example, a request for eight with three positions left below the budget executes three rows.
- `run_df2_round(plan, head, confidence)` in the runner selects direct launches or a captured CUDA graph. A graph records a fixed sequence for repeated launch. Its key includes effective width, short-context mode, head and whether confidence storage is active. The graph path handles widths 4, 8, 12 and 16. A miss captures `launch_df2_round`, instantiates and uploads the executable, synchronizes, inserts it and launches it. A hit replays it. A true `RoundTrace.graph` after dispatch alone cannot distinguish those cases.
- `q4_gdn_commit_all` advances the recurrent state from the retained input rows. Where enabled, `q4_ple_commit_hist` and `q4_ple_advance_prev` maintain token history used in later embeddings. The draft model consumes intermediate activations through `commit_ctx_async` and prepares candidates through `propose_block8_async`. These operations already appear in the launch sequence. Their cost remains even with device selection.
- The host synchronizes, consumes the result, updates the moving average of matches and invokes the sink until the budget or a stop condition intervenes. A callback can decline further tokens. Count attempts, service publication and cancellation separately. `note_tokens_async` schedules further history work. Account for its completion wherever the successor depends on it.

A graph embeds buffer addresses. Inspect `bind_routes` for an existing graph invalidation when the route bindings change. A correct key for shape selection alone cannot establish that every pointer still refers to the intended allocation.

## Establish a reproducible baseline

These commands run from the repository root on the archived data. The compiler check requires the compiler-toolkit submodule and the Node setup in `tools/decoding-compiler/README.md`. They do not start an inference service.

```sh
cd ttmp/2026/12/19
python3 DC-003*/scripts/02-report.py \
  DC-003*/scripts/dc3-warm.log
python3 DC-008*/scripts/02-compare.py
cd ../../../..
node tools/decoding-compiler/compile.mjs \
  --check --replay \
  ttmp/2026/12/19/DC-001*/scripts/dc1-qual.log
```

The replay matched 111 native decisions and rejected an invalid width policy. DC-008's comparison matched 13 scenarios and reported eight route samples. These are useful checks on policy and execution coverage. Neither measures the gap between launches.

DC-003's native row reported 768 delivered tokens at 134.775 tokens/s. Its width counts sum to 202 rounds. Multiplying by the reported mean `control_ns` of 73 gives about 14.7 microseconds over roughly 5.70 seconds of request time. This small measurement covers only part of host preparation. The clock ends after plan selection. It excludes subsequent input preparation, submission, synchronization and callback work. The separate `elapsed_us` clock covers device work and callbacks but ends before later observer and history activity. Subtracting those two fields would mix unrelated costs.

## Measure exposed delay before extending the compiler

A dependency is **exposed** when it delays the earliest start of useful work. A CPU thread blocked for the entire duration of target execution may expose no delay at all. To identify a removable interval, establish both device readiness and the precise host operation preventing dispatch.

1. Extend the existing `RoundStudy` instrumentation with a per-request sequence number, slot generation, effective graph key, binding generation and the dispatch mode observed **before** lookup. Separate capture, upload, replay and direct cases. Save request-level timing boundaries alongside the round records for DC-012.
2. Use host `Instant` timestamps around synchronization, result consumption, callbacks, cancellation checks, auxiliary input construction and graph submission. Record first stop observation and final publication. Keep the same observer mode on both sides of a comparison.
3. Use `Event::new_timed`, `record` and `stop.elapsed_ms(&start)` in `crates/cuda/src/runtime.rs` for ordered device intervals. `crates/cuda/src/cohere_asr.rs` supplies a timing example. Place markers after the predecessor's last relevant work and before the successor's first operation. Preserve cross-stream dependencies with `wait_on` where required. Read completed markers after the measured sequence. Synchronizing every marker would add a new decision boundary.
4. Correlate the host submissions and GPU executions on a common profiler timeline by request and round. Independent CPU and GPU clocks cannot be subtracted directly. Within each event interval identify mandatory history work, other device activity, input dependencies and time waiting exclusively for host dispatch. Save uncertain intervals separately. Measure marker overhead by repeating the same plan with instrumentation disabled.

```text
GPU    [round i]....[history]........[round i+1]
CPU    [  wait  ][sink][choose][send]
                            ^        ^
                            |        |
          required inputs ready      actual start

Only exposed portions a replacement can remove count.
```

For a conservative first test, treat the full ordered gap between rounds as a ceiling, including ambiguous time. The ceiling must also cover any earlier exposed host intervals the proposed mechanism could remove. Count overlapping intervals once. Include fixed terminal and cancellation work in the denominator even if there is no successor. The following pseudocode describes the analysis, with the same timing window used throughout.

```text
for each matched, warmed request:
    T = finish_time - start_time
    possible = empty interval set
    for each transition to a successor:
        locate producer completion and first successor work
        add all possibly removable intervals to possible
        tag mandatory, observed idle, and uncertain spans
    H_upper = duration(union(possible))
    retain T, H_upper, graph modes and cancellation times

fraction = sum(H_upper) / sum(T)
```

Let `N` be the fixed number of useful tokens, `T` the warmed graph time and `H` the removable critical-path time. With unchanged device work and a hypothetical zero-cost continuation, the rate ratio is `(N / (T - H)) / (N / T) = T / (T - H)`. A 3% gain requires `H / T >= 3 / 103`, approximately 2.91%. This figure follows from E4's proposed target. It is a necessary condition under this timing model.

For illustration, if 10 seconds of warmed requests contain at most 200 milliseconds of removable time, even perfect removal gives `10 / 9.8 - 1`, about 2.04%. Report a negative feasibility result if the upper uncertainty bound remains below the requirement. Gather more paired observations if the interval overlaps it. A high ceiling alone is weak evidence. Before coding, identify a concrete removable dependency whose measured time can also pay for dispatch, synchronization and additional storage.

## Conditional implementation of a bounded choice

Proceed only when the timing evidence supports it. A **continuation** here is an already authorized successor computation with specific inputs and an obligation to resolve its result. The simplest implementation remains host replay of the warmed graph. It serves the goal whenever the exposed cost is too small. A kernel that returns a width for the CPU to read retains the dispatch dependency. The useful experiment must launch real successor work without that round trip.

Begin with the smallest causal choice supported by the traces. For example, use an eight-row ready block and the existing four-versus-eight greedy rule when neither history extension nor extra host inputs are needed. Keep the same history configuration in every arm. The compiler restricts this trial to prepared shapes with the same indexer mode. Cases requiring another host decision continue through the existing runner and count against coverage.

```text
proposed prepared record
    slot generation and request contract
    current position and publication limit
    input versions and producer dependencies
    allowed graph IDs and binding generation
    output storage and last-reader dependency
    remaining authorized steps
    one pending result owner
```

- Extend the typed decision tree in `tools/decoding-compiler/compile.mjs`. Reuse its width verifier and generated Rust vectors. Lower each eligible leaf to an index in a host-prepared table. The program receives neither arbitrary device pointers nor a CUDA launch API. The trusted runtime resolves the index against the live record.
- First run a minimal two-branch dispatch probe on the pinned driver. Register two prepared branches that write distinguishable results, verify which branch executed, and measure its cost. The current `Graph` and `GraphExec` wrappers expose host capture and replay. Extend `runtime.rs` through its existing `cudarc::driver::sys` bindings, adding driver support if a required operation is missing. If the driver cannot execute the required captured work, publish that result before changing the model path.
- Add the trusted selector's argument definition in `crates/cuda/src/params.rs` and its CUDA implementation under `crates/cuda/cu/` with the registration required by `crates/cuda/build.rs`. Keep the existing target, acceptance and state-update kernels. Reuse stable input bindings or allocate a separate output for each outstanding producer until its last reader completes.
- Initially allow at most one successor beyond the host boundary. This is the minimum that can demonstrate removal of one dispatch. Even this requires a measured cancellation allowance and a way to isolate tentative state. When a callback can immediately forbid progression and no such isolation exists, keep the host boundary. Never advance the reusable slot on an unresolved tentative prefix.

```text
when producer completes:
    check record generation, versions and dependencies
    check remaining legal work and cancellation authority
    if authorization or a dependency is missing:
        yield the resolved predecessor to the host
    else:
        id = checked_choice(ready_block, match_history)
        launch authorized branch into reserved storage
        notify the sole result owner

on resolution:
    publish only the prefix permitted by the service
    commit or discard tentative state exactly once
    wait for the last reader before reusing storage
```

To test the lifetime rule, let the host stop on the first callback while the GPU finishes the next tentative block. The session must suppress all later publications, wait for readers, discard tentative draft and recurrent state, then verify reuse against an independently prepared prefix. The host needs a separate result record for the tentative block because the callback may still be reading the preceding one. Measure the time from cancellation to safe reuse as well as the amount of discarded work.

[TimelyRT](https://arxiv.org/abs/2612.14413) motivates explicit ordering and lifetime information. [Mirage Persistent Kernel](https://www.usenix.org/conference/osdi26/presentation/cheng) studies broader multi-GPU execution. This single-device experiment tests a specific dispatch dependency. A persistent worker would add occupancy and scheduling decisions before establishing a need for them.

## Qualification and decision

For each eligible request, compare direct launch, warmed graph replay and any device implementation using identical actions. Check the ordered candidate blocks, effective widths, numerical heads, position changes, token IDs, stop points and the next request after slot reuse. Include zero matches, interior mismatches, full acceptance, short-context clamps and the truncated output case at position 49. Force cancellation while the predecessor is pending and while its successor holds tentative state. Delay a reader and vary the binding generation to test storage ownership. DC-013 must qualify each new shape before it enters the performance sample.

Report coverage, graph misses, amortized setup, instrumentation cost, device contention, useful output rate and callback p95 per workload. Use the paired uncertainty protocol in DC-011. E4 requires at least 3% over warmed graphs with at most 5% p95 regression under the proposal's criteria. A faster direct-launch comparison alone cannot satisfy that decision. Save the timing traces, reduction command, uncertainty bounds and feasibility decision with this ticket even when the experiment stops before device implementation.

## Later

- Persistent multi-GPU execution requires cross-device dependencies and resource budgets beyond the measured single-device boundary.
- Sampled heads require their own random-draw and rollback qualification before they can share this comparison.
- Arbitrary device programs require a separate isolation and resource contract. The prepared table suffices to test dispatch.
