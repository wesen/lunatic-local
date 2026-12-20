---
Title: Defining a target distribution and sampling it consistently
Ticket: DC-007
Status: active
Topics:
    - architecture
    - intern-guide
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_mtp.cu
      Note: CUDA row sampler
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Draft agreement and advancement
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: First ordinary and verification heads
    - Path: repo://crates/model/src/sample.rs
      Note: FP32 filters draws and fixed candidate helper
    - Path: repo://tools/decoding-compiler/calculus/ir.ts
      Note: Fixed draw and exact comparison
ExternalSources: []
Summary: "Define programmable target sampling and verify the same rules across ordinary and speculative generation."
LastUpdated: 2026-12-19T20:54:27.192587957-05:00
WhatFor: "A custom sampler runs for the first token and later draws, respects masks and advances request state only for the resolved prefix."
WhenToUse: "Build on DC-004 through DC-006. Use the point-proposal semantics and exact examples in DC-002."
---

# DC-007 / Defining a target distribution and sampling it consistently

A request permits two possible tokens. Their raw scores are zero and minus one. The user chooses temperature one and asks the sampler to discard tokens whose probability is less than half that of the most likely token. Can the second token ever appear? The ordinary CPU sampler in this checkout correctly answers no. A second function that verifies a fixed proposal can return it.

This ticket lets an operator program the rule that selects a token. The implementation has to specify where the rule runs, which history it sees and when state changes become permanent. A program that works for the first draw but disappears during speculative verification silently changes the meaning of a request.

## Reproduce the discrepancy

A **logit** is a real-valued score produced for a token. To obtain relative probabilities at positive temperature T, subtract the largest score and exponentiate each difference divided by T. For the two scores above the relative weights are one and exp(−1), approximately 0.368. The `min_p` threshold rejects the latter. Renormalizing the remaining weights gives token zero probability one.

The ticket's Rust exercise imports the actual `crates/model/src/sample.rs` from revision `0a3d1c4`. It compares ordinary sampling with `accept_or_resample_f32` for a fixed proposal of token one. Start in the repository root. The checkout used for this measurement already had a Cargo-built `half` library. On a fresh checkout build the model library first. The commands assume Cargo's default debug output directory on Linux. The dependency path must point at the library built for the active Rust toolchain.

```sh
cargo build --locked -p model --no-default-features
lib=$(find target/debug/deps -name 'libhalf-*.rlib' \
      -print -quit)
rustc --edition=2024 --crate-name filter_probe \
  -L dependency=target/debug/deps --extern half="$lib" \
  ttmp/2026/12/19/DC-007*/scripts/01-filter.rs \
  -o /tmp/dc007-filter-probe
/tmp/dc007-filter-probe
```

With seed 42 and the 100,000 draws used by section 5.2 of *Compiling the Decoding Round*, the result on this branch was

```text
ids=[0] p=[1.0] excluded=26806
```

The ordinary route never selected token one. The helper reconstructs a separate candidate distribution and omits this filter. Without the filter the second token's probability is approximately 0.269. The observed frequency is consistent with that explanation. The separate sampler change in PR 108 addresses the helper. Recheck the active revision before planning work on the helper. This experiment establishes a CPU discrepancy. It says nothing about how often a server reaches this function or whether a particular CUDA sampler exhibits it.

## What is the target?

For each generated position, a **target distribution** assigns probabilities to the next token conditional on the prompt and earlier accepted outputs. A sampling program may deliberately change that rule. Name the policy revision and parameter set as part of the request so the ordinary and speculative implementations agree on the target.

In contrast, a verification-width policy in DC-006 is supposed to preserve that target. One may compare ordinary and speculative generation using the *same* new sampler. Comparing an experimental repetition penalty against an unmodified sampler and calling every difference an error would make it impossible to test intentional changes.

The first domain includes single-request FP32 host sampling and single-slot Qwen4 CUDA on Spark, ordinary generation and fixed candidate verification. A program may use bounded history summaries, masks over token IDs, score adjustments, temperature, top-k, top-p, min-p and a declared selection rule on a bounded candidate set. The reference for requests with no sampling program remains the selected backend's existing sampler. Include both greedy selection and stochastic draws. Require a nonempty allowed set for every reachable history before offering a constrained program.

### Read the native paths first

Start in `crates/model/src/sample.rs`. Find `SampleCfg`, `target_distribution`, `draw_from_probs`, `sample` and both `accept_or_resample_*` variants. For positive temperature the FP32 path selects up to `MAX_K` candidates, orders them, applies temperature and the relative floor, takes the nucleus and normalizes. A nucleus is the shortest ordered prefix whose cumulative mass reaches `top_p`. Greedy `sample` goes directly to `argmax`. A program attached only inside `target_distribution` would therefore miss greedy requests.

In `crates/serve/src/lib.rs`, `cuda_sample` transfers the settings and seed. Open `crates/cuda/src/qwen4_runner.rs` and follow all three paths.

```text
prefill_first -----> sample_logits_gpu ----+
ordinary step -----> sample_logits_gpu ----+--> sampled head
verification ------> launch_df2_round -----+         |
                                                    v
                                      ink2_sample_rows_f32
                                                    |
                            speculative only        v
                                     q4_df2_accept_advance
```

The diagram shows stochastic execution. Greedy execution can choose a dedicated head without materializing all scores. A mask that can remove the winning token needs access to scores before that reduction. Select an eligible head at admission for such a program and report its added cost.

Study `sampling_row` and `launch_sampled_head`. The former packs temperature, top-p, min-p and top-k in that order. The latter computes FP32 logits, passes row parameters and seeds, then launches `ink2_sample_rows_f32` from `crates/cuda/cu/inkling2_mtp.cu`. The CUDA kernel has its own shortlist and selection behavior. CPU `MAX_K` is 64, while the GPU kernel uses a local selection limit up to 256 and has additional handling for larger or unspecified top-k. Do not assume that setting top-k to zero means the same algorithm on both. Record backend, head and effective controls in comparisons.

## Designing the hook

Use DC-004's parser, capabilities, bounded operations and per-request program revision. Publish one target contract with three phases. These names are proposed program interfaces.

- `before_sample(view) -> Transform` reads prior history, effective controls and available logit summaries. It returns masks, finite adjustments and parameter changes.
- `select_sampler(view, candidates) -> Rule` supplies a deterministic choice or a bounded weighting rule. The engine performs the random draw. The program cannot request a fresh draw after inspecting the outcome.
- `sample_end(resolved)` is DC-005's observation point. It reports a resolved token. The sampler's own persistent history advances through the engine's commit operation.

Expose the candidate view through the shared runtime in `crates/inference-programs/src/`. The backend owns the score buffer. Encode operations such as `mask(token_id)`, `add_bias(token_id, delta)` and `set_temperature(value)` as typed mutations of a transform description. The proposed property assignment below lowers to `set_temperature`. Give the loader the actual vocabulary length and the available history fields. Store per-request repetition and constraint state separately from any aggregate metrics.

A proposed program forbids immediate repetition of a designated delimiter. The delimiter in the example is a token in an illustrative vocabulary. An application should obtain its actual ID from the active tokenizer.

```ts
on("before_sample", s => {
    if (s.previous_id == 7) s.mask(7)
    if (s.remaining == 1) s.temperature = 0
})
```

Suppose the last token was seven and logits rank seven ahead of nine. On the final position this policy must choose nine. Masking the winner after a top-one reduction leaves the program with no candidate. Apply exclusions and score adjustments before any reduction that would discard the replacement. This example also explains why the backend must advertise a full-logit transform separately from a post-shortlist rule.

### The order of operations

```text
row_view = projected_history(committed, draft_prefix)
ops = checked_before_sample(row_view)
apply hard exclusions and score edits
if effective temperature selects greedy:
    choose highest eligible score using backend tie rule
else:
    build candidates with effective top-k
    compute temperature weights and min-p floor
    apply top-p, then the declared weighting rule
    normalize the eligible weights
    draw once from the engine-owned random input
return selected ID and tentative state update
```

For programmable constraints a token that was excluded cannot be reintroduced by a later weighting rule. Track eligibility separately from the resulting weights. Require valid vocabulary indices and bounded access to history. Reject an impossible all-masked outcome before drawing with a diagnostic such as `no allowed token at this position`. Do not implicitly substitute token zero. An explicit terminal action, if supported by the request contract, is decided separately.

For a first implementation, encode a mask and penalty as trusted operations that the existing head applies before selection. Add bounded per-candidate expressions to the same checked representation for a custom weighting rule. For example, square each retained positive weight and renormalize. The pair 0.75 and 0.25 becomes 0.9 and 0.1. The result follows from dividing 0.5625 and 0.0625 by their sum. Use this example to detect a missing final normalization step.

## Making a stateful rule work for several rows

At output index i the next target draw depends on the committed history. At index i+1 in a speculative block it depends on the first proposed token, conditional on that token matching. At index i+2 it depends on the first two proposals. Construct those views with a bounded projection of the request state. Mutating a single global repetition counter while evaluating every row would let rejected proposals affect later decisions.

```text
committed suffix     [5]
drafts               [7, 9, 4]

row 0 sees           [5]           target 7   match
row 1 sees           [5, 7]        target 3   correction
row 2 sees           [5, 7, 9]     ignored

new logical suffix   [5, 7, 3]
next anchor          3
```

The target selected seven then three. The correction becomes the pending input. For a continuing request the sampler history includes both generated tokens even though the recurrent model has yet to consume the correction. If a callback ends the request after seven, preserve only the logical output prefix for any exposed continuation. The existing checkpoint or reset protocol handles device state that has advanced further.

`q4_df2_accept_advance` in `crates/cuda/cu/qwen4_dflash2.cu` compares selected target IDs to known draft IDs. For a fixed candidate d and an independent target draw y, return the pair `(y == d, y)`. This is exactly the `fixedDraw` case checked in `tools/decoding-compiler/calculus/ir.ts`. A genuinely random proposal using acceptance ratios and residual resampling needs its own joint-distribution argument. The fixed-candidate shortcut does not establish that result.

CUDA `sample_seed(seed, emitted + i)` assigns random input by logical output index. Keep this association for tentative rows. An unused row cannot consume the next ordinary draw. CPU `Rng` is a mutable sequence. Commit its state after the consumed draws, or draw only as rows become valid in a sequential host implementation. Cross-backend equality of random sequences is a separate claim. Check reproducibility within each specified path.

## Implementation and qualification plan

1. **Specify target identity.** Add capability descriptions for full-score edits, bounded candidate operations and available history. Pin the policy revision at request start. Attach the identity to execution traces. A sampling-only rule can reuse prompt state when it changes no hidden activations.
2. **Start with ordinary execution.** Route approved settings through the existing CPU distribution builder. Add masks before top-k and custom weighting before the final draw. Test the two-token case, the delimiter example, ties, an empty eligible set and the 0.9 weighting result.
3. **Implement CUDA operations.** Extend the shared head parameters and kernel arguments for validated operations. Supply row-specific state instead of blindly repeating the same controls across rows. Check the first-token call, the ordinary tail and the verification head. Include any changed buffer binding in the graph lifetime and capture decision.
4. **Qualify speculation.** Use forced rejection at each position, a fully matched block, partial delivery and a subsequent appended prompt. For each case compare the emitted sequence, next sampler history, next random input and next ordinary draw. If a rule cannot project its state safely, execute it through the supported ordinary path and report why speculation was unavailable.
5. **Report evidence by claim.** Exact finite mass checks test the specified distribution. Seeded comparisons test a concrete implementation. Device timings quantify the extra work of accessing logits and computing transforms. Report these separately. A sampled frequency alone cannot demonstrate that a forbidden token is impossible.

An intern should finish by demonstrating a mask, a stateful adjustment and a custom selection rule through loadable programs. A reviewer should be able to recover which rule ran for any output index, including the first token and the correction after rejection.

## Later

- FP16 host verification needs independent filtering and rounding analysis before advertising the same contract.
- Random proposal couplings and branching candidate trees require a proof covering the information revealed to each policy.
