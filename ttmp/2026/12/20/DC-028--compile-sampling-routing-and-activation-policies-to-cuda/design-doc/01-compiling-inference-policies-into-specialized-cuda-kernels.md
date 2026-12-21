---
Title: Compiling inference policies into specialized CUDA kernels
Ticket: DC-028
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_moe_sm120.cu
      Note: Expert ranking and dispatch
    - Path: repo://crates/cuda/cu/inkling2_mtp.cu
      Note: Programmed sampling semantics
    - Path: repo://crates/cuda/cu/qwen4_activation.cu
      Note: Activation arithmetic
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Model launch and sampling sites
    - Path: repo://crates/inference-programs/src/activation.rs
      Note: Target and policy checks
    - Path: repo://crates/inference-programs/src/application.rs
      Note: Grammar cursor and delivery semantics
ExternalSources: []
Summary: "Specialize sampling, constrained decoding, expert ranking and activation edits without changing their defined semantics or access policy."
LastUpdated: 2026-12-20T18:53:59.815508247-05:00
WhatFor: "Guide a new contributor through the current code, decisions and qualification for DC-028."
WhenToUse: "Use before adding a generated policy at any of the three model sites."
---

# Compiling inference policies into specialized CUDA kernels

The current engine can compile a scalar expression for each token score. It still interprets the program that constructs the sampling plan, prepares grammar masks on the CPU, binds a table of expert biases and dispatches a fixed set of activation kernels. This ticket asks which of those operations benefit from specialization, and which parts of the existing CUDA code must remain common to every policy.

A **policy** specifies an allowed change to inference. **Specialization** resolves the parts known when a particular program and model are bound. For example, a policy may always mask one token, use a constant probability cutoff and apply steering at one layer. The compiler can eliminate unrelated cases from its generated code. The current position, previous token, actual scores, remaining output budget and invocation seed still vary during execution.

The experiments below use the single-device, single-slot Qwen4 HF CUDA runner on GB10. References describe `5179ac4`. DC-026 supplies the checked operations, code generator and per-invocation storage. DC-025 supplies comparison workloads. DC-027 supplies observation when enabled. A change in output can be the purpose of a policy. The test of the compiler is whether the generated and existing implementations of the **same** policy agree on identical inputs.

## Locate the three policy sites

A transformer evaluates a sequence of layers. At certain layers a mixture-of-experts router assigns scores to candidate expert networks and chooses a subset. **Activations** are the intermediate numerical values passed among these operations. At the end of the model, the output projection produces one score per token in the vocabulary. The sampler selects the next ID. Rewriting a score at the very end has different cache implications from changing an intermediate layer.

```text
input token and retained prompt state
              |
     +------ layer -------------------------+
     | attention -> head or projected edit  |
     | MLP input -> authorized steering     |
     | router -> rank -> experts -> combine |
     +--------------------------------------+
              | repeat through the layers
         output projection
              |
     score transform, bias and eligibility
              |
     ranking, filters and seeded draw
              |
     target IDs -> verification -> delivery
```

Here MLP denotes the layer's feed-forward network. The diagram shows the relevant sites, omitting residual paths. A device policy has access only to its declared site. A sampler may not reinterpret an activation address as a vocabulary row. A route edit may not change how many expert slots were allocated.

### Current APIs and the intended change

| Current entry point | Present responsibility | Specialize |
|---|---|---|
| `Session::sample_plan` | Interpret edits for a tentative position | Pure row controls and ordered sparse edits |
| `Cursor::project` | Compute allowable token masks | Project from immutable token edges on the device |
| `Session::route_bias` | Materialize layer-by-expert ranking bias | Evaluate permitted rank expressions at the router |
| `Registry::resolve_activation` | Bind a model, site and allowed operation | Keep authorization on host, emit the selected arithmetic |
| `ModeGraphs::select` | Own a function and graphs for a compatible configuration | Key the complete set of generated stages |

## Sampling is an ordered computation

Open `crates/cuda/src/qwen4_runner.rs` at `prepare_sample_rows`. Each verification row predicts one token given an assumed prefix. The first row uses the last committed input. Later rows assume preceding proposals were accepted. The CPU obtains a plan for `index + i`, using `previous[i]` and request controls. `SamplePlan::pack` records temperature, top-p, min-p, top-k, the square flag, edit count and the ordered ID/delta pairs. The seed is derived from the logical output index. Replaying a graph must never substitute a launch counter for that index.

`launch_sampled_head` projects scores to FP32. DC-024 applies the optional dense map. `q4_program_sample` in `crates/cuda/cu/inkling2_mtp.cu` invokes `sample_rows_f32<true>`. This is the algorithm that the specialized entry must preserve.

1. Apply dense operations to each score, then sparse deltas in the declared order. A token mask is represented by negative infinity. Intersect with the eligible grammar IDs and honor the live-row count.
2. Determine the highest eligible score using the existing tie rule. Preserve the existing empty-support signal, temperature cutoff and top-k equal to one shortcut.
3. For positive-temperature draws, keep the original candidate reduction. Min-p sets a threshold relative to the best score. Top-k limits the shortlist and top-p retains a prefix by probability mass. The current kernel caps the candidate list at 256 and has a separate mass calculation when the requested top-k exceeds that limit or is unrestricted.
4. If requested, square weights after filtering. Draw with the existing random mapping and row seed. Report row errors before exposing selected IDs.

### Follow a source program into the sampler

The current compiler accepts this example. In `tools/decoding-compiler/inference.mjs` the handler is parsed and specialized into host instructions. Compiling the example produced four edit instructions in order, interspersed with the operand definitions. The stored constant for 0.1 was 0.10000000149011612 after conversion to binary32.

```text
program Adjust {
  on before_sample(s) {
    s.mask(7)
    s.min_p(0.1)
    s.bias(8, -1.5)
    s.square()
  }
}
mode Edited { use Adjust output text stream }
```

In the proposed compiler, decode the checked edits into fixed operations and explicit reads of dynamic row fields. Preserve order when a token ID occurs more than once. The interpreter in `crates/inference-programs/src/lib.rs` uses binary64 registers for ordinary arithmetic and comparisons, including fields such as `index` and `previous_id`. It narrows values at the plan boundary. Replacing that calculation with binary32 throughout could take a different branch. Emit the existing precision and rounding sequence, including validation of any runtime-dependent ID before using it as an index. Only specialize inputs proven constant.

```text
checked edits -> policy-specific row preparation
                          |
compiled model code -> shared sampler routines
generated CUDA      -> same sampler routines
                          |
                   chosen ID and row error
```

Compare the recorded plan values, then the row results. If the same plan yields a different ID, inspect the shared reduction and random draw before investigating the source parser.

### A counterexample to arithmetic reordering

From the repository root run the following host experiment.

```sh
s=$(echo ttmp/2026/12/20/DC-028*/scripts)
python3 "$s/01-order-and-cost.py"
```

The script enumerates all 16 pairs from the four exactly representable inputs used by the DC-024 sampler fixture. It halves and clamps scores to the interval from minus two to two, then adds a bias of one to ID 0. Moving that bias before the dense operation changes the greedy winner in one case.

| Input scores | Calculation | Final scores | Chosen ID |
|---|---|---|---:|
| 1, 3 | Map then bias | 1.5, 1.5 | 0 |
| 1, 3 | Bias then map | 1.0, 1.5 | 1 |

Because the values are exact in binary32, no floating-point tolerance explains this change. Retain this fixture as a negative test for the compiler. A scheduler can combine operations in a single launch without changing their order.

### Generate a sampler without copying the algorithm

The simplest implementation would retain the DC-024 pass and write a second full generated sampler. That would create two versions of the shortlist, filtering and random draw logic. Extract the device routines and required types from `inkling2_mtp.cu` into a shared CUDA source fragment. Have the static build and the generated entry consume the same routines. A policy-specific function supplies ordered score access and row controls. Use the existing planned sampler as the oracle on the same driver.

The static build in `crates/cuda/build.rs` invokes nvcc on sources with local includes. The DC-024 NVRTC compiler uses a headerless source string. Those environments are different. Put only the shared device helpers, fixed-layout arguments and necessary declarations into the generated translation unit, using repository-owned source assembled at build time. Track the fragment in Cargo rebuild dependencies. First compile and load a no-edit specialization and compare its draws on the Spark. Resolve any incompatible include, intrinsic or compiler-flag assumptions before advancing. The prior headerless experiment could not use `stddef.h`. Full helper reuse in NVRTC remains an implementation test.

Use the existing sampled-head block to apply a policy while reading scores. If a score is reread during ranking, compute it consistently from the original row or store a single prepared value before all readers. For the initial fused kernel, materialize edited scores once in the existing scratch row, synchronize the block and run the common selection body. This replaces the separate map launch. It need not eliminate a full read and write. Profile actual traffic before claiming a bandwidth saving.

## Grammar projection and delivery

The existing application profile is a finite set of permitted byte strings. `Profile::compile` in `crates/inference-programs/src/application.rs` builds token edges between prefix states. Each state has a distance to a terminal state, measured in tokens. `Cursor` records the committed state and remaining output allowance. The server's profile loader in `crates/serve/src/profiles.rs` controls which profiles exist. The inference-mode catalog and application profiles have separate admission paths.

Consider a profile allowing the strings `true` and `false`. Suppose the tokenizer can express `true` either as one token or as `tr` followed by `ue`. With a single output remaining, the first form can finish, while `tr` cannot. A mask that checked only whether an outgoing edge existed would admit a dead end.

Compile the existing profile into immutable, bounded arrays of state offsets, token IDs, destination indices, distances and terminal flags. Bind the arrays to the exact model vocabulary and profile revision. Reuse the checked host profile rather than introducing another grammar. Inside the current profile path provide a checked read-only view of the compiled transition data for upload. A mode alone cannot authorize access to a private profile.

```text
state = committed node
for i in tentative rows:
    if i reaches remaining budget: stop projection
    if i > 0:
        follow proposed token previous[i]
        stop on an impossible continuation
    if state is terminal: stop projection
    allow edge if distance(destination) < remaining - i
    write this row's eligibility bits
return number of live rows
```

A prepass computes tentative nodes in order. Threads then fill separate mask words from outgoing edges. Zero the mask storage before use, including the dead suffix. Preserve the mapped header's distinction between a live count of zero meaning no grammar and an exhausted grammar that must not be sampled. The current four-row bitset for 248,320 tokens needs 124,160 bytes excluding header and row errors. The ticket script verifies that size. A device prepass may cost more than the mapped host plan for small profiles. Measure both.

Keep `Session::deliver` as the authority for advancing the committed cursor after the sink accepts the ID. Generating a tentative mask never advances that cursor. Test a mismatch at every tentative offset, a terminal transition, a budget-limited edge and a refused callback. Compare the live count and every mask word against `Cursor::project` before comparing final text.

## Routing must agree at both launch shapes

`Session::route_bias` currently evaluates `before_route` once per layer at binding. It constructs a dense bias table. Ranking uses the adjusted score while the selected weights derive from the original scores. A layer with two simplified scores 3 and 2 and biases 0 and 2 ranks the second expert first. Using the adjusted score 4 in the weight calculation would also change its contribution. This example illustrates the two score domains. Production retains its configured expert count.

Review the small-row and large-row branches in `qwen4_runner.rs`. At up to 64 rows the current route is inside `ink2_moe_prep_fused`. Larger projections use a separate linear operation, `ink2_route_topk8` and offset construction. Both implementations live in `crates/cuda/cu/inkling2_moe_sm120.cu`. Modifying only the stand-alone selector would miss the small verification shapes. Turning every request into a large-row dispatch would also change its cost and potentially its arithmetic.

Introduce a common generated rank expression at the point each branch constructs the selection score. Start with equivalence to the existing authorized bias. Then allow a pure expression of the current local router score, layer and expert ID, subject to the same concrete shape and finite-value checks. Keep the original score separately. Preserve selected count, expert order, weights, packed layout and expert offsets. Use the existing `q4_route_count` path to cross-check dispatch totals. Do not read future draft acceptance or accumulate discarded proposals into a decision about the next committed token.

## Activation edits and cache ownership

`Registry::resolve_activation` in `crates/inference-programs/src/activation.rs` verifies the target model, layer, head or expert bounds and the process owner's edit permissions. For steering, the vector name, layer and scale must be authorized. A source program cannot supply an arbitrary vector or widen the policy.

`crates/cuda/src/qwen4_runner/activation.rs` binds the resolved plan. Its `activation_site` selects the pointer, row width, stride and phase. A head can occupy a slice of a wider matrix. Advancing by slice width instead of full row stride edits the wrong head in the next row. `qwen4_activation.cu` supplies the existing before-and-after summaries, arithmetic and conversion rules.

Specialize only an approved operation at the approved site. Cover input steering, zeroing a head or expert and zeroing layer updates across the projected, routed and shared sites. Prove untouched neighboring columns with guard values. Compare cases with zero selected experts as well as cases where the target appears. A compiled arithmetic expression must never replace the permission check.

## Bind, measure and decide

The proposed `PolicyPlan` groups verified fragments by stage. Its identity includes code constants, authorized site layout, captured flags and any address-sensitive binding. At request bind resolve profiles, routes and activation permissions first. Generate missing functions before capture. Extend `ModeGraphs` to retain the corresponding modules until all graphs are retired. Pass changing values through stable runner-owned storage and regenerate seeds per logical row.

Keep prompt validity independent of graph reuse. `begin_prompt` already invalidates stored prefix state when routing or activation edit revisions change. Include any new edit that affects the forward pass in that identity. A change confined to the final draw can reuse compatible prompt computation. A graph hit cannot justify reusing a prompt computed under a different model intervention.

Implement one site at a time and retain a matched baseline for every comparison.

- **Sampling and grammar.** Compare individual scores, masks, seeds, failure words and selected IDs on the same inputs. Cover a tie, empty support, partial acceptance, the first token and the context tail.
- **Router.** Compare expert IDs, weights and dispatch mappings at each existing branch, including the 64-to-65 row boundary. Compare each shape with its own baseline.
- **Activations.** Exercise rejected policies at admission and approved edits at each point. Check raw storage and summaries before evaluating the resulting text.
- **Composition.** Alternate A, B, A, unload a pinned revision and cancel mid-response. Check that neither state nor graph pointers leak across requests. Repeat direct and captured paths.

The archived Half request projected 49 rows, accounting for 97,341,440 logical bytes in a separate full map pass. Identity projected 33 rows, corresponding to 65,556,480 bytes if the pass executes. These are arithmetic estimates. They say nothing about actual cache traffic or optimization of the identity expression. For performance, use the DC-024 device fixture to copy the same original row before each timed sample. Record stream events around the existing map plus sampler and around the fused sampler, excluding the reset. Include the same seed, sparse plan and mask in both arms. Report candidate counts and mismatches, then run DC-025. Publish cold compilation and warm throughput separately. A changed target distribution requires an independent quality study before using it as a default.

## Later

- Variable expert counts require new dispatch shapes and a model-quality evaluation.
- General context-free grammars exceed the finite token-edge contract.
- Cross-request adaptive policies require explicit state isolation and accounting for discarded speculation.
