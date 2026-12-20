---
Title: Implementation guide for round contracts and differential state verification
Ticket: DC-013
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/rounds.rs
      Note: Forced acceptance and stop controls
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Prefill, verification and state handoff
    - Path: repo://tools/decoding-compiler/calculus/proof.ts
      Note: Exact flow checker
    - Path: repo://ttmp/2026/12/19/DC-006--programmable-speculation-and-execution-scheduling/scripts/batch6.py
      Note: Multi-slot divergence reproducer
ExternalSources: []
Summary: "Qualify finite sampling laws and test continuation state on single and fixed two-slot CUDA runs."
LastUpdated: 2026-12-19T22:53:29.718737444-05:00
WhatFor: "Qualify finite sampling laws and test continuation state on single and fixed two-slot CUDA runs."
WhenToUse: "Start here before implementing or reviewing DC-013."
---

# Qualifying a decoding round

In speculative decoding a draft model proposes tokens. The target model evaluates the proposed sequence, returning one row of scores per input position. Each row predicts the next token. A scheduler can change how many rows run together in one GPU launch. The request still has a specified sampling distribution, and the next launch needs a valid history. DC-013 tests these requirements separately. A round can return every expected token and leave a recurrent state containing the first rejected draft. The first visible error may occur several launches later.

The concrete problem is already observable. In DC-006, concurrent greedy requests returned different messages when a hook selected ordinary batched decoding. Each variant repeated its own result in the final pair of runs. To determine whether scheduling changed semantics, we need to find the first unequal transition under controlled membership. A timing comparison with different outputs cannot answer this question.

This guide covers the existing code at the start of DC-013 and the changes to make. The proposal in *Compiling the Decoding Round* defines the reference semantics in §§2.2 and 2.10, physical handoff in §3.1 and the E1 correctness experiment in §6.2. E1 qualifies one declared scope. Passing a finite experiment does not qualify a GPU kernel.

## 1. Follow a token from prefill into the next round

The runner keeps each active sequence in a slot. A slot owns the attention cache, recurrent state and current input position for one sequence. A generation number identifies a particular allocation of that slot. It changes when a later request reuses the same memory.

Prefill processes the prompt and predicts a first output token. This token, called the **anchor**, is visible to the output callback. It has yet to be processed as a model input. For an input of length 38, the next input position is 38. A width of four means one anchor and three proposed successors.

```text
input position       38   39   40   41
verification input    A    B    C    D
target successor      B    C    X    ?
draft match           +    +    -
retained input        A    B    C
next input                           X
```

Compare each target successor with the *next* input. The first two comparisons match. The model predicts X after C, so the round emits B, C and X. The input D has no place in the retained history. The new position is 41. The next ordinary step consumes X at that position. If all three drafts had matched, the prediction after D would supply a fourth output, called the bonus.

For a completed nonterminal round with `m` matches, both `produced` and `retained_inputs` equal `m + 1`. Their token sequences differ by one position. The first retained input is the old anchor. The last emitted token is the next anchor. For the example, comparing equal counts alone would miss a faulty implementation that retained B, C and X.

The existing implementation is in `crates/cuda/src/qwen4_runner.rs`. Start at `Qwen4Cuda::generate_pinned` and follow `prefill_first`, `run_df2_round` and `launch_df2_round`. The target evaluates rows in parallel. The acceptance kernel records the count, output IDs and new position. After synchronization the host reads `round_out_host`, updates its slot and calls the sink. The sink may stop after B while the device has already advanced through C.

- `RoundTrace.produced` counts device outputs. `delivered` counts callback attempts, including the call that declines further output.
- The service separately decides whether to send a token. An end token, a failed send and a client acknowledgement have different meanings.
- A terminal callback ends the request. Its abandoned slot must be discarded or reinitialized before reuse. A continuation test requires a nonterminal boundary.

## 2. Define which behavior must agree

### Supported inputs and reference record

The mathematical experiment uses the binary alphabet, all histories through four tokens and both entry flags defined in `tools/decoding-compiler/calculus/model.ts`. The device experiment starts with the existing single-slot, single-device Qwen4 CUDA runner on Spark, DFlash2 loaded, public nonempty tokenized prompts and sufficient context for the forced round and continuation. Use both greedy and the harness's seeded sampler. Treat greedy two-slot execution as a separate diagnostic.

Extend the qualification output in `crates/cli/src/bin/perf_qwen4_cuda/rounds.rs` with a versioned reference record. Store constant fields once per run. Join observations by run, request, slot generation and round. Keep the record with the replay data so a change in defaults cannot silently change the comparison.

| Record | Fields required for replay |
| --- | --- |
| Target | Model and draft identifiers, quantization, tokenizer, prompt IDs, program revisions |
| Sampling | Filters, edited target, seed convention, logical draw index, stop IDs and length limit |
| Visibility | Hook, readable fields, when each field becomes available, observation boundary |
| Execution | Backend, numerical mode, ordered slots, graph or direct launch, actual width and indexer mode |
| State | State version, generation, retained range, anchor, pending work, last writer and reuse condition |
| Claim | Exact terminal law, exact token replay, physical comparison and applicable controls |

A single label such as “lossless” leaves the comparison ambiguous. Choose the reference from the hook's effect.

- An **observer** such as `round_end` may count outcomes. Compare visible outputs with observation disabled under the same numerical execution.
- A **scheduler** such as `select_batch` chooses among qualified actions for the information visible at selection. Verify the preconditions of every offered action, including draft availability and eligible slot membership.
- A **semantic edit** such as a sampling transform or router bias changes the target. Apply the same edit in ordinary decoding. Match the program revision and the logical predecessor for each row.

`crates/inference-programs/src/lib.rs` already checks hook fields and instructions in `File::check`. `Session::select` restricts the action to the runtime menu. These checks prevent an unsupported action from being executed. They do not establish that the menu entries preserve the same output distribution. Add the qualification check where the runner constructs the menu. Retain the host decision when an alternative lacks evidence. Give DC-009 state updates access only to the resolved facts covered by the contract.

### A visibility counterexample

At the empty history, let a fair draft X and a fair target Y be perfectly coupled, so X equals Y. A second action independently draws from the same fair target. Each action alone is correct. A rule that keeps the coupled answer on draft one and redraws on draft zero produces one with probability

```text
P(X = 1) + P(X = 0) P(redraw = 1)
    1/2  +   1/2    *      1/2       = 3/4
```

This is why an action choice made after seeing a proposal needs a conditional argument. Selecting on entry information is simpler. For this experiment, prevent the scheduler from inspecting unresolved drafts. Preserve this example as a failing control for any broader visibility claim.

## 3. Check complete output distributions exactly

Here a kernel is a probability transition rule. A kernel K assigns each entry state a probability distribution over exits. W completes the history by ordinary target draws and erases the hit flag. For every starting state s and terminal history z, require

```text
sum over t of K(s,t) W(t,z) = W(s,z)
```

Hold the starting flag fixed when checking a row. The final observation hides only the destination flag. The state `+01` has a hit and a history ending in one, so the next one has probability 3/4. A history ending in zero gives 1/3. The empty history gives 1/2. Enumerating both signs of every prefix yields `2 × (1 + 2 + 4 + 8 + 16) = 62` entries.

Run the current tests from the repository root.

```sh
node tools/decoding-compiler/calculus/test.ts
node ttmp/2026/12/19/DC-013*/scripts/01-coupling.mjs
```

The starting suite passed 15 tests. The ticket script checked all 62 entries for each of two laws and rejected the visibility counterexample. `rational.ts` supplies exact probabilities. `model.ts` provides `checkJoint`, `verify`, `draw` and `finish`. `proof.ts` checks row flow in `seal`. Reuse these APIs and compare `seq(round, finish)` against `finish` for every entry as the direct terminal test.

### Three ways to verify a draft

A fixed candidate is an ID with no accompanying draft probabilities. Draw once from the target and compare the draw with the candidate. Commit the draw in either case. `accept_or_resample_f32` in `crates/model/src/sample.rs` implements this rule. Check both returned ID and random-state advancement against `sample` using identical random inputs. A second draw on rejection violates this replay contract.

For the finite comparison, average that rule over independent fair candidates. A hit has probability 1/2 at every prefix. With at most three candidates and a bonus, the expected number of outputs from the root is `1 + 1/2 + 1/4 + 1/8 = 15/8`.

[Leviathan, Kalman and Matias](https://proceedings.mlr.press/v202/leviathan23a.html) use draft and target probabilities. At one position maximal coupling puts the smaller of their two masses on each matching pair. The residual masses supply mismatches. The current finite script measures `41/12` outputs. Distributional agreement permits different outcomes for an individual seed across these couplings.

For the third comparison implement [Sun et al., Algorithm 2 and equations 4–5](https://arxiv.org/pdf/2403.10444#page=4). Let g be the smaller of three and the remaining horizon minus one. A terminal entry stays fixed and g equal to zero uses `draw`. For each possible length-g fair draft, let P be the conditional target law and Q the fair draft law. Compute the following for that path.

```text
r[0] = 1
h[0] = 1
for i in 1 through g
    P = target after the first i-1 drafts
    r[i] = min(1, r[i-1] * P(x[i]) / Q(x[i]))
for i in 0 through g-1
    P = target after the first i drafts
    D[i,y] = max(0, r[i] * P(y) - Q(y))
    d[i] = sum over y of D[i,y]
    if i > 0
        h[i] = d[i] / (d[i] + 1 - r[i])
h[g] = r[g]

remaining = probability of this draft path
for i in g down to 0
    weight = remaining * h[i]
    remaining = remaining * (1 - h[i])
    skip zero weight
    append the first i drafts and one token
    use target after all drafts if i equals g
    otherwise normalize D[i] by d[i]
    accumulate each exit with its probability
```

The final accepted prefix is the longest successful test. Iterating backward accounts for the failure of every longer test. Skipping zero mass avoids normalizing an unused residual. An independent calculation using exact Python fractions over the eight equally likely root draft paths gives an expected `167/48` outputs. The improvement over maximal token coupling is `1/16` of a token per round in this model. Check the terminal masses independently of that expectation. These results supply no GPU timing estimate. A list of deterministic DFlash IDs does not provide the conditional draft probabilities required here.

## 4. Compare the live continuation with a fresh prefill

### What the existing harness covers

`qualify` in `crates/cli/src/bin/perf_qwen4_cuda/rounds.rs` uses `Qwen4Cuda::study_rounds`. It first obtains ordinary target IDs. It copies successors into `RoundStudy.first_drafts` and changes one ID to force a mismatch. The target still evaluates the rows. The harness requests widths 4, 8, 12 and 16 and calls `cuda::host::verify_span` to obtain the actual width. A repeated prompt ending three rows before `indexer_budget` exercises clipping and a transition to the long-context path.

The DC-006 archive in `scripts/qual.log` reports 192 forced cases. For width w the old matrix has w all-match stop points and w−1 forced mismatches. The four widths contribute 76 cases. Four clipped widths of three contribute 20. Greedy and seeded runs double the total. The existing restored-prompt comparison tests the next request. A restored checkpoint can overwrite a damaged live slot, so that check alone cannot establish correctness of a handoff.

### Proposed runner changes

Make one completion consumable by a single owner. Record slot generation, old and new position, retained inputs, anchor, emitted count and pending work. Keep ownership in the runner. Copy just the observations to `RoundTrace`. Consume the completion in the ordinary continuation or the terminal discard path. Validate the generation before exposing a slot to a successor. A copied trace cannot confer ownership.

```text
prefill prompt -> A -> verify A B C D
                           |
                     commit A B C
                           |
                    sink B C X
                     /       \
              continue        terminal
                 |              |
            step X once    retire generation
                 |              |
            8 outputs      wait, reset, reuse

fresh prefill prompt A B C
                 |
            step X once
                 |
            8 outputs
```

Add a study option to leave the verification loop after the first completed nonterminal round. In `generate_pinned`, take that branch after the existing `finished` check and `note_tokens_async` call. Reuse the ordinary single-row loop below it. This preserves the runner's position, current token, sample index and program session without implementing a second decode loop.

For the independent reference, save the prompt and precisely the retained input IDs. Reset, disable prefix reuse and prefill those IDs through the normal prefill body. Start the same ordinary loop with the saved anchor and logical output count. In the example, A, B, C and X have been emitted. The next target draw uses index four. `prepare_sample_rows` must receive X as predecessor and `sample_seed` must use the original request's absolute index. Calling a new generation request with X appended to its prompt would reset that index.

```text
for each prompt, entry mode, sampler, actual width w
    for matched in 0 through w-1
        force matched successes then mismatch or bonus
        produced = matched + 1
        run a complete handoff and compare 8 steps
        for k in 0 through produced
            stop after k round outputs
            retire, wait, reset and reuse the slot
            compare the new request to a cold run
```

Eight steps is the continuation length specified in §6.2. Test cold prefill, a restored prefix and the indexer boundary. For k equal to zero, arrange cancellation after device commit and before the first round callback. A sink that returns false on its first call has already observed an ID. Exercise this distinction explicitly.

### State inspection and controls

- Compare exact token IDs, anchor, positions and logical draw indices. Check the generation against the owner within each run. Inject one extra retained row and verify that the comparator identifies the first bad position.
- Inspect the live attention ranges, gated delta network recurrent state, convolution buffers, per-layer embedding history and indexer tails. `reset_seq_slot` lists the mutable fields. Review `checkpoint_regions` for the device ranges copied at prompt restore. Restrict comparisons to live ranges. Poison a discarded row in test-owned storage and check that the continuation stays unchanged. Deliberately reading the poisoned row must be detectable.
- Record staged DFlash features and any pending multi-token prediction (MTP) work needed by the next consumer. Mark an unused head absent. A single-row ordinary continuation cannot test that a future drafter can consume staged features. Verify such state directly before admitting that continuation.
- Use the existing stream order where all accesses share a stream. For a delayed writer on a second stream, record an `Event` after its write and order the consumer with `Event::wait_on` in `crates/cuda/src/runtime.rs`. Delay a final reader as well. Attempt immediate reuse and verify the successor sees its own generation only. Use explicit dependencies so the control does not depend on a sleep duration.
- Compare transformed sampling rows and masks. Choose a row with positive mass below the configured min-p cutoff. Removing the filter must change its support. The same sampled ID on one seed can hide the fault.

Measure floating-point differences on repeated reference runs first. Save maxima and the distribution by component and numerical mode. Declare any tolerated variation from those controls before evaluating the optimized run. An exact greedy ID mismatch still fails an exact replay claim.

## 5. Locate the first two-slot difference

The DC-006 files `scripts/batch6.py` and `scripts/batch.log` contain concurrent greedy requests for “List typical tree algorithms.” and “List potential indexing algorithms.” Each requests 64 tokens. The repeated control's first message hash was `cf2db33c4a29d212` and the forced ordinary result was `2d6457d1454b76e0`. The log also contains a different earlier control. These are hashes of serialized messages. HTTP arrival order, batching and token trajectories are unresolved.

In `crates/serve/src/lib.rs`, follow `select_batch` from the ordered active list through `can_batched_spec` and the two step calls. The plain path processes one input per slot. The speculative path proposes eight rows per slot, may extend to sixteen and commits a variable count independently for each slot. At batch size two the speculative verification path calls `launch_batch_spec_verify_commit` directly. Record the ordinary graph choice independently.

Start inside the existing CUDA benchmark so the scheduler cannot change membership. Tokenize both requests with the service template and save the IDs. Use the same initial state and ordered slot IDs in both runs.

```text
for arm in [ordinary, speculative]
    reset both slots
    anchors = prefill_ragged_slots(same two requests)
    record anchors and positions
    while both slots are eligible
        if arm is ordinary
            call step_batched_slots
        else
            call step_batched_spec_slots
        append each slot's outputs to its own trace
        advance each position by that slot's count
        carry the last output as next anchor
compare traces by slot and logical output index
```

Stop at the common coverage boundary if either slot leaves eligibility. Do not refill a finished slot during this comparison. Compare the prefill anchors first. Locate the earliest unequal successor with the same preceding IDs, then replay its prefix with forced inputs. Save slot and generation, absolute position, width, execution shape, program revision, top two scores and their IDs. For a greedy tie, retain the actual tie-breaking order.

If the first unequal input predates the logits, inspect slot binding, retained rows and recurrent state. If identical inputs and state produce different rankings, compare fresh runs at each shape and inspect the score margin. Swap slot order, vary grouping and repeat with one request only after recording the fixed-membership result. A difference that follows physical slot reuse points to a different experiment from one that follows numerical shape. Minimize the failing prompt and retain the original trace alongside it.

## 6. Publish the scope of E1

Publish a row per reference version, hook revision, execution mode and continuation. Include tested cases, detected controls, first disagreement and the location of replay artifacts. A passing finite row establishes the declared terminal law for its 62 entries. A passing single-slot row covers only the measured combinations of model, sampler, entry state and execution plan. Keep two-slot scheduling outside the qualified set while its counterexample remains unexplained. Report unexecuted device tests separately. Only compare performance within a qualified scope.

## Later

- Cross-device handoff needs a representation and transfer contract for live device state.
- Arbitrary branching proposals need conditional laws and a state relation for every branch.
- A full-vocabulary stochastic study needs prespecified events and simultaneous uncertainty intervals. Finite enumeration and seeded traces cover narrower claims.
