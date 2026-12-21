---
Title: Designing parallel inference programs with CTK and CUDA
Ticket: DC-026
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/logit_jit.rs
      Note: Runtime compiler and launch
    - Path: repo://crates/cuda/src/mode_graphs.rs
      Note: Residence and retirement
    - Path: repo://crates/inference-programs/src/logit.rs
      Note: Validated device operations
    - Path: repo://tools/decoding-compiler/inference.mjs
      Note: Source grammar and specialization
    - Path: repo://tools/decoding-compiler/logit.mjs
      Note: Existing CTK lowering
ExternalSources: []
Summary: "Lower parallel row operations, associative reductions and request-local device state through CTK. Fuse compatible operations and validate the generated plan."
LastUpdated: 2026-12-20T18:53:58.163350731-05:00
WhatFor: "Guide a new contributor through the current code, decisions and qualification for DC-026."
WhenToUse: "Use when extending the typed device language or graph owner."
---

# Designing parallel inference programs with CTK and CUDA

A Qwen4 output row contains 248,320 scores. Suppose a program needs the two highest scoring token IDs in every row and a count of the rows examined so far. The GPU already holds the scores. Returning them all to the host just to select two IDs would transfer about a megabyte per row. We want the author to specify the calculation while the engine chooses a safe layout for the threads, memory and result.

This ticket extends the implementation in DC-024. A **map** applies the same scalar function independently to each element. A **reduction** combines many elements into a smaller result. A **device state** declaration reserves bounded storage that one invocation can update across launches. **Fusion** evaluates a producer inside its consumer so intermediate arrays need not be written and read again. The first implementation will use all four concepts to summarize score rows. DC-027 consumes the summaries. DC-028 uses the same compiler infrastructure to generate operations that change model behavior.

## Start with one row

A logit is the score assigned to a possible next token before probability normalization. For the example, token IDs are column indices. Let the scores be 4, 8, 8 and 2. A read-only observer views each score multiplied by one half. Its input to the reduction is therefore 2, 4, 4 and 1. Order the candidates by descending score and then ascending ID. The winners are IDs 1 and 2. They have different identities even though their scores agree.

The difference between the highest and second-highest score is the **margin**. This row has margin zero. Another row, 6, 2, 0 and 4, gives IDs 0 and 3 and margin one after scaling. A request that has examined just these two rows has a row counter of two, even if speculation caused the decoder to discard the second position.

The proposed language below is a design sketch. Current `.inference` files support `transform_logit`, which rewrites each score. They cannot yet express this observation.

```text
program Margins {
  device counter rows
  on logits(r) {
    let pair = top2(r.values * 0.5)
    rows += 1
    observe margin(pair)
  }
}
```

The counter increments exactly once per evaluated row. If the first head contains one row and the next head replays a four-row graph twice, the totals after those launches are 1, 5 and 9. A second invocation using the very same graph starts at zero.

Here `r.values` is a read-only view of one projected row. The factor creates a temporary value within the observer. It must never change the sampled row. The observed scalar goes to a per-row result slot. DC-027 defines the histogram and event consumers of those slots.

## What is present at revision 5179ac4

The author runs the Node compiler in `tools/decoding-compiler`. Its only output is data. The worker that owns the model is responsible for native code generation and GPU memory. Read these files in execution order.

1. `inference.mjs` parses declarations and resolves mode arguments in `specialize`. A program can have multiple handlers for different points of inference.
2. `logit.mjs` uses Compiler Toolkit (CTK) from the pinned submodule. `tk.ir` defines operations and their operands. `tk.lower` rewrites each source operation into target operations. `verifySSA` checks the single static assignment structure, where every value has one definition. The target builder constructs a list of instructions.
3. `crates/inference-programs/src/lib.rs` decodes single handlers and bundles. `src/logit.rs` in that crate validates operand bits and constructs an immutable map. The worker cannot rely on every client having used Node.
4. `crates/cuda/src/logit_jit.rs` emits a trusted source template, compiles with NVRTC, the CUDA runtime compiler, and loads a binary module. `runtime.rs` supplies the context, module, function, stream and launch interfaces.
5. `Qwen4Cuda::bind_execution` selects a configuration before graph capture. `launch_sampled_head` projects the hidden vectors, applies a map if present and selects the sampler. `mode_graphs.rs` keeps two execution configurations and their captured graphs.

A CUDA graph records device operations for replay with the recorded function and arguments. Recording a graph once must not turn an invocation's mutable data into shared state. In particular, embedding a first request's temporary pointer in a reusable graph would give later requests the wrong allocation.

## From scalar instructions to a checked row plan

The current map has a single implicit accumulator. That representation cannot distinguish an element, a whole row and a pair of winners. Add a row operation family beside the existing scalar family using CTK's operation definitions and lowering machinery. Use typed values in the compiler and a compact descriptor in the deployment. Retain the existing single-handler and bundle envelopes.

```text
Source                 Typed value          Device plan
r.values               Row<f32,V>           read scores
r.values * 0.5         Row<f32,V>           mul 0x3f000000
top2(...)              Pair<Score,Id>       best two
margin(pair)           Scalar<f32>          difference
rows += 1              Effect<counter>      add row count
```

The names in the diagram describe types and responsibilities. The prototype below exercises only the first three operations. The letter V is a symbolic width. The model binding supplies the actual vocabulary. The descriptor stores the operation order, folded binary32 constants and declared destinations. It carries no address, user CUDA text, compiler flags or unbounded iteration count. The Rust verifier reconstructs the shapes and effects for every handler. A valid graph of definitions alone cannot prove that a row has two columns or that an input is writable.

### The first supported domain

Support single-device, single-slot Qwen4 HF on the current CUDA path. Use contiguous finite FP32 target scores with at least two columns and the existing positive row shapes through `MAX_VERIFY_W`. Use the DC-024 finite scalar chain, then a two-best reduction over distinct column IDs, one row result and a request-scoped count. The bounded state layout also supports fixed arrays of counters indexed by a verified bin, the second consumer needed by DC-027. No operation accepts a model pointer as a language value.

- The authoring compiler checks names, operand kinds, ownership and the existing program budget. A scalar supplied to `top2` should be diagnosed there with “top2 requires a row”.
- At admission, `File::check` checks the same shape transitions from the serialized data, bounds state declarations and keeps device effects out of host instructions. Preserve the 65,536-byte artifact and aggregate 256-instruction limits already enforced in `lib.rs`.
- At bind, use checked products for element and byte counts. Bound the observation buffer by maximum verification rows and the approved result layout. Use the existing 256 statistic buckets as the total histogram budget. This prevents a tiny descriptor from requesting an unbounded allocation.
- Keep the two winning IDs internal. A difference of finite FP32 values can overflow FP32. Compute the difference after widening both winning scores to binary64, then compare with the declared finite boundaries in that type. Counts stay integral.

### A compiler experiment you can repeat

```sh
s=$(echo ttmp/2026/12/20/DC-026*/scripts)
node "$s/01-reduction.mjs"
```

Use the same Node setup as `tools/decoding-compiler/PROGRAMS.md` with the submodule initialized. The experiment defines a small CTK source and target family, verifies both modules and executes the target builder. It emitted `[["mul",0.5],["best2"]]`. The executable script uses a readable numeric factor for illustration. The proposed deployment uses the existing binary32 bit encoding.

The second half tests the merge rule on the host. Scores repeat every seven columns, creating deliberate ties. At widths 255, 256, 257 and 248,320, every partition count of one, 32 or 256 produced winners 6 and 13 at score 1.5. Those counts exercise the serial, warp-sized and existing sampler-block partitions. All 12 comparisons agreed with the sorted row. This verifies the CTK extension point and a partition rule on these examples. It does not execute a new GPU reduction.

## Derive a parallel implementation

Partition the columns among threads. Each thread keeps its best two distinct candidates. Any candidate excluded locally has two distinct better candidates in its partition under the same total ordering. Those two will still outrank it globally. Therefore a merge needs only the union of the local winners. This argument would fail if a partition discarded a tied candidate using a different tie rule.

```text
scores for row j
    |      |      |      |
  lane 0 lane 1 lane 2 lane 3  ... strided columns
    |      |      |      |
   best2  best2  best2  best2
       merge         merge
             merge
               |
       result[j] and bin
```

The four lanes in the figure illustrate the reduction tree. A lane is one participating thread here. Use one block per row for the first kernel. It permits an in-block reduction with no cross-block barrier, and follows the organization of `sample_rows_f32` in `crates/cuda/cu/inkling2_mtp.cu`. Start with its 256-thread block as a comparison point. It is not known to be optimal for a one-row reduction. Measure at real widths before accepting the launch plan.

```text
for each row j in parallel:
    each lane starts with zero valid candidates
    for i = lane, lane + block_size, ... below V:
        v = apply_ordered_ops(scores[j, i])
        insert (v, i) in this lane's best two
    merge valid candidates in shared memory
    synchronize participating threads at each level
    the winning lane writes one summary at j
after the row kernel on the same stream:
    fold summaries in increasing row order into state
```

Represent an empty partial by its valid count. Padding inactive lanes with token zero duplicates a real ID. Use a single ordered fold over the small number of summaries for the first stateful implementation. It avoids competing updates to the same bin and gives an explicit order for event selection. The simplest alternative, an increment in every lane, counts columns. A global atomic per row could count correctly but does not determine event order.

Fuse the pure multiply and clamp chain into the reduction's column load. Materializing the scaled array would require a temporary full-sized buffer and an extra pass. Preserve the original sequence of rounded operations. Keep the state fold after the producer because the row blocks cannot assume that other blocks have finished. Never fuse across a score edit, a host-visible observation or a change in sampling order without proving the same values are observed.

## Interfaces and implementation order

Proposed names below identify responsibilities. Reuse the existing compiler and driver rather than creating another language runtime.

1. **Language and plan.** Extend `crates/inference-programs/schema.json` and `tools/decoding-compiler/inference.mjs`, then add `lowerRows` beside `parseLogit`. Use the shared scalar operand rules. If factoring those rules out of `logit.mjs`, exercise both the existing destructive handler and the read-only reduction. Add fixture comparisons to `inference.test.mjs`.
2. **Verification and composition.** Introduce `RowPlan::check` in `crates/inference-programs`. Dispatch a `logits` handler from `File::check` to the device verifier before ordinary register checking. Retain the same version-one handler in a version-two bundle when combined with other hooks. Exclude the checked handler from `Program::run` just as the current scalar map is excluded. Return a plan containing typed stages, output slots, counter extents and a read/write classification. Add the session accessor beside `Session::logit_map`. Let the catalog enforce a single owner per state namespace and bind observation slots by pinned program order.
3. **Generation and dispatch.** In `crates/cuda/src`, extract the existing NVRTC compilation and module-loading parts of `logit_jit.rs` for both map and row kernels. Keep the two source templates distinct. Define each by-value launch argument in `params.rs`, check offsets and sizes on both sides, then use `Kernels::launch_function`. Retain the module through its last graph.
4. **Storage.** Allocate the runner's fixed-capacity result and state buffers before capture. Give each bound invocation sole use of its slots. Zero the active slots with `memset_zero_async` before execution, outside captured replay. Resetting inside the graph would erase the preceding round. Synchronize and consume final values before reuse, including cancellation.
5. **Residency.** Add the verified plan and any captured layout or operation constants to `Configuration` in `mode_graphs.rs`. The key excludes the invocation ID and current counts. Keep graph destruction before kernel destruction. If a buffer address must change, retire any graph that contains the old address before releasing it.

## Qualification

Test the lowering with literals, specializations, negative zero, an invalid source shape and a handcrafted descriptor with a mismatched destination. Preserve the ordinary scalar fixture byte for byte. Use the existing `crates/cuda/src/logit_jit/tests.rs` direct and captured launch setup to compare every reported winner and count against the independently sorted input. Exercise all-equal scores, negative values, signed zeros, opposing finite extremes, tail columns and adjacent storage guards.

Run A, B, A with the same dimensions and different factors, then republish A. Check for independent per-request totals and reuse of the same code. Interrupt one request after delivery and reuse the runner with a different plan. A stale total identifies a storage-lifetime error even when output text agrees. Verify that the observer leaves score bits and delivered IDs unchanged.

Measure compilation, loading, first capture, warm device intervals, state readback and end-to-end cost separately under DC-025. The meaningful comparison for fusion is identical observations over identical scores. The ticket is complete when the typed and admitted plans agree, the generated GPU implementation passes those checks and DC-027 can consume a bounded result without knowing the physical score address.

## Later

- A multi-block reduction per row requires a measured utilization problem and an extra partial-result layout.
- Arbitrary persistent state shared across users requires an isolation and scheduling contract.
- General floating-point sums require an accumulation order and a numerical error argument distinct from ordered selection.
