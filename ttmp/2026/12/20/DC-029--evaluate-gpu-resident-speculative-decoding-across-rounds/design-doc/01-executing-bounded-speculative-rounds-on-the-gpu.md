---
Title: Executing bounded speculative rounds on the GPU
Ticket: DC-029
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/rounds.rs
      Note: Differential state tests
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Device acceptance and advancement
    - Path: repo://crates/cuda/src/host.rs
      Note: Round validation and shape resolution
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Draft state and dynamic shortlist
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Commit, synchronization and delivery
    - Path: repo://crates/cuda/src/round_timing.rs
      Note: Timing intervals
ExternalSources: []
Summary: "Test whether keeping successive speculative rounds on the GPU can reduce exposed host time while preserving state, delivery and cancellation."
LastUpdated: 2026-12-20T18:54:00.777722807-05:00
WhatFor: "Guide a new contributor through the current code, decisions and qualification for DC-029."
WhenToUse: "Use before changing the verification loop or its state ownership."
---

# Executing bounded speculative rounds on the GPU

After the GPU verifies a group of candidate tokens, the CPU reads the result, delivers tokens and requests another group. Could we remove one of those waits by letting the GPU execute two consecutive verification rounds? There are two separate questions. How much time does the wait actually expose? Which state must be correct before the second round can begin?

This ticket evaluates a bounded continuation, meaning that the device performs a fixed amount of extra decoding before returning control to the worker. The experiment is useful even if it ends at measurement. Earlier traces suggest a very small time budget for such a change. The worked design below describes the smallest experiment capable of exposing a genuine dependency between rounds. It gives a reviewer enough information to decide whether to build it.

## What one round produces

A **draft** is a short proposed continuation from DFlash2. The larger Qwen4 target evaluates several positions at once. The **anchor** is the most recent output ID. It has already been delivered in the ordinary successful case, but the model still has to process it as an input. The target's persistent state represents the inputs preceding that anchor. The next input position is the **cursor**.

Suppose the cursor is 43. The width-four block starts with anchor 10 and draft IDs 20, 30 and 40. The target predicts 20, 99, 7 and 8. The first draft matches, the second fails. The engine emits the matched 20 and the correcting target draw 99. Only the input rows for 10 and 20 should advance the persistent model state. Position 45 is the next input cursor and 99 becomes the next anchor.

```text
cursor before        43  44  45  46
inputs               10  20  30  40
target draws         20  99   7   8
compare with         20  30  40   -
                     yes  no
retained inputs      10  20
produced outputs     20  99
next round                    99  ...
```

The invariant is that the number of produced outputs equals the matched prefix length plus one, and the cursor advances by exactly that many processed inputs. The stored input sequence and the emitted output sequence differ by one position. Feeding 99 twice would corrupt the continuation. Treating all four input rows as committed would preserve two incorrect draft positions.

A **delivery** is a callback to the consumer. Production can run ahead of delivery when the callback stops, the consumer disconnects or the output budget runs out. Record produced, retained and delivered counts separately. The difference is central to the design.

## Trace the current engine before moving any code

At source revision `5179ac4` start with `crates/cuda/src/qwen4_runner.rs`. The worker binds a session and determines the sampling and proposal paths in `generate_pinned`. Prefill computes the first output. A first draft is available before the verification loop. Thereafter one invocation of `launch_df2_round` already includes substantial work for the next round.

```text
CPU  choose shape -> submit ------------------ wait
                       |                        |
GPU                    target forward           |
                       target IDs               |
                       accept and advance       |
                       commit state             |
                       propose next block ------+
                                                |
CPU  next selection <- deliver <- check progress
```

A **CUDA graph** captures an ordered set of operations for repeated launch. `run_df2_round` uses a graph for supported widths and a direct path for other shapes or when graphs are disabled. Replaying a graph avoids resubmitting all its constituent kernels. A fast host submission can overlap a previous kernel. Only a delay that leaves the dependent device work waiting is potentially recoverable.

Read the following implementation boundaries in order.

- `crates/cuda/src/host.rs` defines `DflashRound::new`, `verify_span` and `DflashRound::resolve`. A requested width can be shortened at the indexer boundary. Resolution uses one completed record to check a positive advance no larger than the resolved width and the identity between start, advance and end.
- `crates/cuda/cu/qwen4_dflash2.cu` implements `q4_df2_accept_advance`. In the single-slot path the first output word holds the produced count, subsequent words hold IDs and word 63 holds the new position. The device variable named `d_accepted` actually receives the produced count, including the correcting or bonus token.
- `launch_df2_round` commits Gated DeltaNet recurrent state from saved intermediate rows, updates the token histories used by per-layer embeddings and commits the draft context through `Qwen4DFlash2::commit_ctx_async`. It then calls `propose_block8_async`. The next proposal is already part of the graph.
- After the worker's stream synchronization, `generate_pinned` reads the output, updates host token histories and the acceptance estimate, invokes the delivery callback and records round observations. `qwen4_dflash2.rs::note_tokens_async` may also update the draft vocabulary shortlist.

Moving only the acceptance calculation would duplicate an existing CUDA kernel. The opportunity is the remaining host transition. A timer around the blocking synchronization includes the preceding model work. It cannot by itself measure that opportunity.

## Quantify the possible saving

DC-010 recorded the CPU and GPU timelines on GB10. Its `scripts/00-run.sh` drives the release benchmark with `--study-gaps`. The raw profiler export was reduced to `intervals.jsonl`. Each row has a generation ID, a round sequence, the preceding producer's ready time and the dependent GPU graph start. `profiled.txt` contains request records, including the post-first-token duration.

Run the new analysis from the repository root.

```sh
s=$(echo ttmp/2026/12/20/DC-029*/scripts)
python3 "$s/01-pair-bound.py"
```

This experiment pairs adjacent warmed graphs within each request, starting with rounds zero and one. It assigns the entire gap before the second graph of each pair to the removable interval. It preserves both model executions, keeps the first launch in each pair and leaves unmatched final rounds alone. It checks that every sequence index aligns with the recorded rounds.

| Quantity | Archived observation |
|---|---:|
| Warm graph executions | 244 |
| Disjoint pairs within requests | 120 |
| Pairs with equal realized widths | 92 |
| Total decode interval | 6,361.072366 ms |
| Gaps before all graphs | 5.301408 ms |
| Gaps before second graphs | 2.522080 ms |

For total time T and charged delay H, the gain in throughput at fixed output after removing H is T divided by (T minus H), minus one. Here it is **0.039664 percent**. The mean available saving is 21.017 microseconds per pair. That is the average extra work that would consume the entire estimated saving. It is a measured break-even calculation for these traces, not a launch budget for every model.

The calculation is deliberately favorable. It counts all 120 transitions even though 28 pairs changed width. It does not subtract other stream activity, charge new bookkeeping or check that each second shape was knowable in advance. Equal widths alone do not establish eligibility. A fixed width of four changes which graphs run. The measured 0.039664 percent describes only the archived schedule. Collect new gaps on the fixed-width control before estimating savings for the prototype. The estimate does not cover any separate algorithmic change that reduces the number of model evaluations.

### Make a measured decision first

Refresh the DC-010 traces under the matched workloads from DC-025. Use `crates/cli/src/bin/perf_qwen4_cuda/gaps.rs` and `crates/cuda/src/round_timing.rs` to record marked and unmarked controls. Preserve cold capture separately. Align by generation and sequence. Compare exact IDs, positions, widths and delivered counts before interpreting timing.

The historical research question used a 3 percent throughput target. That requires the removable fraction to reach 3 divided by 103, about 2.91 percent of elapsed time. The archived pair experiment falls far below it. If the refreshed bound remains below the target, publish the negative result and keep ordinary warmed replay. If a different workload exposes enough time, record its shape and actual sources of delay, then apply the experiment below. A changed target is a new research question and needs an explicit rationale.

## A minimal two-round design

Start in the benchmark executable, with a single slot, one GB10, the same HF target and draft, greedy target draws and a fixed requested width of four. Two rounds are the smallest sequence that removes one inter-round host transition. Four is the smallest routinely captured DFlash verification width and is also exercised by the DC-024 trace. Compare against the same width-four policy using two separate launches. A comparison against adaptive widths changes the algorithm.

For each eligible pair the proposed runner must prove the following using the current state **before** submission.

1. Both rounds fit. The first advance lies between one and four. Check `verify_span` at the current position and every possible second position. Both widths and short-context flags must match the captured plan. Apply the existing `room_for_round` test to every possible starting cursor and preserve its two extra positions. Restrict pairing to cases with room for eight outputs, the largest two width-four rounds can produce.
2. Every input needed for the next round is available on the device. A host-only per-layer embedding lookup in `fill_ple_host_seq` requires freshly accepted token IDs. Pair only when the device table or absence of that dependency is established. A prompt cache hit says nothing about this condition.
3. No intervening host selector, sample plan, grammar decision, draft extension or stateful observer may alter the second round. Start with the fixed policy and record its identity. Retain the ordinary one-round path for unsupported bindings and context tails.

A single launch still has to respect stop tokens and cancellation. The first prototype is an isolated measurement with no production client state carried forward after an interrupted pair. It must account for extra work and prove safe reuse. Do not expose a lower-latency mode in the HTTP service on the basis of a benchmark result alone.

### Resolve the shortlist dependency explicitly

The draft model may score a subset of the vocabulary. Its dynamic part includes recently seen token IDs. `note_tokens_async` consults a host membership map and ring cursor, then enqueues updates for missing IDs. Delaying that update across a pair can change the proposals and invalidate the fixed-work comparison.

Begin with a matched configuration in which `note_tokens_async` is already a no-op for both arms, such as an absent dynamic ring. Record that configuration in the manifest. The normal dynamic configuration also needs a comparable path before any conclusion about deployment. Mirror the current insertion order, membership, replacement index and gather data on the device using a bounded update stage. Reuse the existing shortlist gather. Test duplicate IDs, static membership and wraparound against the host algorithm. If the changed configuration would remove the original measured opportunity, stop at the corresponding bound rather than claim a production gain.

### Preserve two independent completions

The current graph writes a single mapped output buffer. The next proposal also reuses verification storage. Save the input block to a dedicated slot before `propose_block8_async` overwrites it. The two slots must have stable, distinct addresses while the graph remains resident. Launching the graph twice and reading the same final record would lose the first transition. Introduce two fixed records per experimental graph, one for each step. Allocate them before capture and keep them alive until all graphs that reference them have been destroyed. Use the existing 64-word record contract for each completion and retain a separate copy of each input block before proposal overwrites it. Preserve the original position and the head's chosen shape for independent checking.

```text
host verifies eligibility for the full pair
device for step in [first, second]:
    save step input and cursor
    evaluate the target at the device cursor
    run the existing acceptance and commit kernels
    write the step's own completion record
    produce the next draft at the same logical point
    perform required shortlist maintenance
host waits on the owning stream
for each ordered record:
    validate advance using the previous end cursor
    update host mirrors from saved retained inputs
    deliver output IDs in order until stopped
```

Implement the capture by factoring the existing round launch to accept a completion destination and the relevant device state. Capture two ordered copies in one graph. This is a proposed extension of `Graph::begin_capture_relaxed` and `GraphExec::launch`, not an assumption that the current graph is safe to enqueue twice. Inspect every launch argument that previously used `self.slots[0].pos`. Replace values that change between steps with a read from the existing device cursor or prove that the captured value is shape-invariant. Count each logical round and each physical graph separately.

Add a distinct experimental graph variant in `mode_graphs.rs`. Include both shapes and all captured execution options. In the worked example the first record must start at 43 and end at 45. Validate the second record from 45, even though that value was unknown when the graph was submitted. Reading the final device cursor twice would leave the first advance unverified. Use the existing runner owner and the bounded storage rules of DC-026. A persistent kernel with its own scheduler would also have to reproduce the launch dependencies of every model operation. The fixed pair is sufficient to test whether one removed boundary matters.

## Interruption and state qualification

If a sink closes during the first record, the GPU may already have advanced through the second. Stop delivering immediately. Mark the second physical completion as withheld, with delivered count zero. Keep the slot exclusively owned until the producing stream has finished. Record the physical advance and the delivered prefix separately. Invalidate the advanced continuation and reset affected state before slot reuse, including shortlist mirrors. Reuse only an independently valid saved prompt checkpoint. Do not publish the undelivered suffix as reusable conversation state.

DC-013 provides a reason to check the live continuation. In its single-slot study all 182 uninterrupted ordinary suffix comparisons agreed. Only 142 of 182 comparisons with a fresh prefill agreed. Reconstructing the history by concatenating text and running a fresh prefill is therefore an unreliable oracle for the paired execution. See `ttmp/2026/12/19/DC-013*/scripts/qualification.md`.

First run the current host progress test. It checks exclusive completion ownership and the entry position without requiring a GPU.

```sh
cargo test --offline --locked -p cuda --lib \
  completion_tracks_writer_and_entry_position
```

Use `ttmp/2026/12/19/DC-013*/scripts/run.sh` for the Spark handoff command and `ttmp/2026/12/19/DC-010*/scripts/00-run.sh` for the existing timing workflow. Write new output in the current ticket. Extend `crates/cli/src/bin/perf_qwen4_cuda/rounds.rs` and `Qwen4Cuda::study_rounds`. Force first mismatches at every draft position and a fully accepted block in either step. Compare saved inputs, outputs, anchor, cursor, recurrent and per-layer histories, draft state and subsequent ordinary suffixes with uninterrupted one-round execution. Force an indexer transition and verify the single-round path. Cancel before delivery, in either record and at the boundary. Immediately submit an unrelated prompt after each cancellation. Poison a discarded row using the existing handoff test to detect reads of stale state.

Finally measure time to first delivery, callback gaps, extra undelivered work, paired coverage, memory and end-to-end throughput. Holding the first record for a second round can visibly delay streaming even if total throughput rises. Include that latency in the decision. The ticket can conclude with a reproducible negative bound or with a qualified experimental result. Neither outcome changes the default service path by itself.

## Later

- Adaptive device widths require a separate decision contract for unavailable candidate information and changing graph shapes.
- Seeded policies and grammar cursors require tentative-state validation at each internal boundary.
- Multi-slot scheduling requires independent ownership and equivalence evidence for each slot.
