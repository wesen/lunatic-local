---
Title: Implementation guide for gpu activation probes and model interventions
Ticket: DC-016
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_moe_sm120.cu
      Note: Validated device reductions and routing
    - Path: repo://crates/cuda/src/params.rs
      Note: Kernel ABI
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Activation lifetimes and graph bindings
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Pinned readout and stream synchronization
ExternalSources: []
Summary: "Expose bounded GPU activation summaries and evaluate authorized interventions with isolated caches and matched controls."
LastUpdated: 2026-12-19T22:53:41.861281791-05:00
WhatFor: "Expose bounded GPU activation summaries and evaluate authorized interventions with isolated caches and matched controls."
WhenToUse: "Start here before implementing or reviewing DC-016."
---

# Measuring and changing Qwen4 activations on the GPU

A model can select a different set of experts and still produce the same text. In a recorded Qwen4 run, one router adjustment increased selections of expert zero at layer zero from 8 to 94 over 94 rows. The 32-token response retained the same fingerprint. The response records what text the client saw. The routing counts tell us which experts were selected. Neither measurement establishes how much an expert contributed to the residual stream.

DC-016 proposes a way to measure intermediate tensors and run controlled interventions during inference. The reference source is `ccef9d1`. Routing instrumentation and the historical measurements exist today. The activation hooks, reduction record and intervention operations described here are proposed work.

## Define the experiment

A tensor is a multidimensional array. An activation is a tensor computed while evaluating an input. A mixture-of-experts layer has a router that selects a subset of feed-forward networks for each token. In this model, the layer combines eight weighted expert outputs with one always-active shared expert output. The same scratch allocation can hold several unrelated activations during one forward pass. A useful probe names the producer, the layer, the point before a consumer reads the tensor, and the interpretation of its dimensions.

Start with single-device, single-slot Qwen4 CUDA generation on the Spark configuration supported by the existing routing experiments. Cover prompt prefill, ordinary decoding and DFlash-2 target verification. Keep top-eight routing and the existing runner's shape checks. Apply one named intervention per request across all of its target-model phases, with optional read-only summaries. The draft model runs its existing computations. Scoring, independent batch slots and tensor parallel ranks stay outside this experiment.

A **probe** reads values and updates a separate summary buffer. An **intervention** changes a named activation before its next consumer. The distinction affects authorization, graph construction and prefix caching. A user who can count activations should gain no implicit ability to change a model output.

The questions we can answer are deliberately specific.

- What fraction of the mixed feed-forward input is zero at this layer during prefill?
- How does a prescribed perturbation of that input change the next-token scores at the same prefix?
- What changes when a selected attention head, a routed expert contribution or both residual updates from one layer are zeroed?
- Which differences persist when the next request runs with the intervention removed?

## Locate the tensor in the forward pass

Open `crates/cuda/src/qwen4_runner.rs` at `forward_body` and then inspect `launch_hc_mix` and `launch_moe_and_shexp`. Write `M` for rows in this invocation, `C` for the configured number of residual streams and `H` for the hidden width. BF16 and FP32 denote two-byte and four-byte floating-point storage respectively. The residual allocation `res_hc` has an extra dimension for hyper-connections, the parallel residual streams maintained by this model. The mixer computes one vector of width `H` per row for the next block. Editing this vector and editing every residual stream have different effects.

```text
residual streams [M, C, H]
          |
     attention mixer
          |
     GDN or QSA
          |       QSA head output before projection
          v
     projected block [M, H]
          |
     residual combine + normalization
          |
     feed-forward mixer
          |
     mixed_bf16 [M, H]       <- steering site
       /            \
shared expert     routed experts
       |             |
 [M, H]          [M, 8, H]   <- expert site
       \            /
   residual combine + normalization
          |
     next layer
```

The attention branch depends on the layer weights. A Gated DeltaNet (GDN) layer updates recurrent state. A Qwen Sparse Attention (QSA) layer appends keys and values, selects context and computes head outputs. Each uses its own projection. Read the following sites in their execution order.

- **QSA head output.** `qsa_attn_out` is BF16 with shape `[M, nh, hd]`, where `nh` and `hd` are query head count and head dimension. Place the hook after dense and split reductions have written all tiles and before `qw.o_proj`. A hook inside the split loop would miss rows handled by the dense path. A head activation here is a weighted value vector. It does not contain the attention probabilities.
- **Projected attention or recurrent output.** `blk_out` contains BF16 `[M, H]` immediately before the first `q4_hc_combine_norm` after the two branches join. The same allocation has other uses later. Identify this call by its `lw.mlp_hc.norm` argument.
- **Feed-forward input.** The call to `launch_hc_mix` with `lw.mlp_hc` writes BF16 `mixed_bf16[M, H]`. Insert the hook before `launch_moe_and_shexp` so the shared expert and router see the same adjusted input. The earlier mixer for `lw.attn_hc` also produces draft features at selected layers. It is a different site.
- **Routed contribution.** After the expert output projection, `moe_partials` holds FP32 `[M, 8, H]` in token and route-slot order. `moe_ids[row * 8 + slot]` gives the actual expert ID. Read the weighted output projection in `crates/cuda/cu/inkling2_moe_sm120.cu` to confirm that a route slot already incorporates its weight. The independent `shexp_out` buffer holds BF16 `[M, H]` for the shared expert.

Read `q4_moe_hc_combine_norm` in `crates/cuda/cu/qwen4_hc_ple.cu` before writing a kernel. Its argument named `blk_out` points to FP32 partials in this call. The ordinary combine kernel interprets the corresponding pointer as BF16. A hook that infers type from the argument name will read the wrong bytes.

## Separate operator authority from program execution

Use the private operator channel in `crates/inference-programs/src/control.rs` and the existing revision mechanism in `crates/inference-programs/src/lib.rs`. Add an explicit server option for interventions, disabled by default. A server configured for observation accepts only the read capability. HTTP generation requests cannot supply tensor addresses, vector bytes, CUDA code or permission flags.

A proposed operator attachment carries the following information. The operator registers the steering vector locally against the exact model revision and site. Only its immutable identifier travels in the attachment.

```text
ProbeSpec
    model_revision, layer
    site = mlp_input | projected_block
           | qsa_head(head) | expert(expert_id)
    measurement_stage = before | after

InterventionSpec
    model_revision, layer
    operation =
        steer_mlp(vector_revision, scale)
        | zero_qsa_head(head)
        | zero_expert(expert_id)
        | zero_layer_updates
```

Add the descriptor to the existing attach and replace operations. Resolve its vector and validate it once when registering the revision. Store the descriptor with the immutable program in `Registry` so that `Request::queued` pins the same revision as the program. In `generate_inner`, bind that revision on the runner before entering `generate_pinned`. Re-reading the current operator configuration inside a layer loop could change the computation halfway through a request.

Verify the model revision, zero-based layer index, branch kind, head and expert ranges, vector length and element type against loaded weights. Validate finite vector components, scale and scaled components. Admit only registered vectors and operator-approved scales. Limit the number of active sites, device memory, pinned memory, reduction work and output records with explicit deployment budgets. Use checked shape products before allocating. Report a mismatch at attachment with a concrete message such as `QSA head requires a QSA layer`. Do not allow a program to calculate an unchecked pointer or launch grid.

Expose the resulting summaries as a read-only `activation_summary` event. Add its scalar field names to `crates/inference-programs/schema.json`. Include numeric identifiers for the layer, site, stage, phase and revision with the fields defined below. Both the runtime validator and `tools/decoding-compiler/programs.mjs` consume this schema. Dispatch records through `Session::observe` so ordinary programs can count completed measurements or emit selected fields. Keep intervention validation in the operator binding. Running the general program interpreter in every CUDA thread would duplicate the verifier and require new device-side state semantics.

The current compiler already supports the needed counter operation. I compiled `tools/decoding-compiler/programs/expert-count.ts` with `node tools/decoding-compiler/programs.mjs` and obtained nine instructions, three per counter. After the new event is registered the following proposed handler can count all observed nonfinite values.

```ts
const bad = counter("nonfinite")
on("activation_summary", a => {
  bad.add(a.nonfinite)
})
```

## Reduce on the device

A full tensor readback after every layer forces the host to process values the operator may never use. Instead accumulate one record per selected site, measurement stage and phase for the current request. Label phases explicitly at the `forward_body` call sites. An invocation with one row could be either a prompt tail or an ordinary decode step.

Use a fixed 64-byte record for the first implementation. Its size follows from five unsigned 64-bit counts and three 64-bit floating-point accumulators.

| Field | Definition |
| --- | --- |
| rows | Physical input rows visited |
| selected | Rows contributing a vector at this site |
| finite | Finite scalar elements visited |
| zeros | Finite elements equal to zero |
| nonfinite | NaNs and infinities |
| sum | Sum of finite values |
| squares | Sum of squares of finite values |
| maximum | Largest finite absolute value |

For an expert-specific probe, `selected` counts rows in which the expert actually occurred. A selected vector of zeros differs from an expert absent from all rows. For a full input probe, `selected = rows`. Derive the mean from `sum / finite` and the root mean square from `sqrt(squares / finite)`. Mark these statistics unavailable when the denominator is zero. Keep nonfinite counts visible and withhold numerical conclusions from affected runs.

Use one CUDA thread block per selected record initially. A block is a group of GPU threads that can synchronize and share intermediate results. Threads iterate over the selected elements, reduce local accumulators in a fixed order and let one thread merge the result. The existing single stream orders successive invocations. This ownership eliminates cross-block updates to the same record. Measure the cost on large prefill chunks before splitting the work into multiple blocks.

```text
for each assigned row:
    vector = select_site(row, descriptor)
    local.rows += 1
    if vector absent:
        continue
    local.selected += 1
    for value in vector:
        if finite(value):
            x = widen_to_double(value)
            local.finite += 1
            local.zeros += (x == 0)
            local.sum += x
            local.squares += x * x
            local.maximum = max(local.maximum, abs(x))
        else:
            local.nonfinite += 1

merge_block_into_site_record(local)
```

For parallel element traversal, elect one thread to count each row and each selection. The remaining threads contribute scalar statistics only. Test the invariant `finite + nonfinite = selected * vector_width`. Use the corresponding head width for a single attention head.

At `H = 2048`, the BF16 mixed input occupies 4,096 bytes for one row, 32,768 bytes for eight rows and 528,384 bytes for 129 rows. I computed these sizes from `2 * M * H`. A single 64-byte record for the eight-row case reduces the data copied to the host by a factor of 512. The kernel must still read the activation. This byte ratio cannot predict execution time.

### A measurement that misses a real change

I evaluated three small vectors in Python using the definitions above. Their components are exactly representable in BF16.

| Vector | Mean | RMS | Zeros | Maximum |
| --- | --- | --- | --- | --- |
| `[3, 4, 0, 0]` | 1.75 | 2.5 | 2 | 4 |
| `[4, 3, 0, 0]` | 1.75 | 2.5 | 2 | 4 |
| `[4, 4, 0, 0]` | 2 | sqrt(8) | 2 | 4 |

Adding `[1, -1, 0, 0]` to the first vector changes two coordinates while preserving all eight stored fields. Adding `[1, 0, 0, 0]` changes the mean and RMS. Use both cases in the kernel tests. Inspect the full small output buffer there, then use aggregate readback for real requests. Equal summaries cannot prove equality of tensors.

## Define each intervention mathematically

Apply an intervention after any before-stage measurement and before its after-stage measurement. Keep all operations in the runner's stream, the ordered sequence of work submitted to the GPU. An ablation sets a chosen contribution to zero so its effect can be measured at a fixed input.

1. **Steering.** For each mixed feed-forward element, compute `x'[r,i] = BF16(fma(scale, v[i], FP32(x[r,i])))` with one FP32 fused multiply-add and a final BF16 rounding. Use an explicit zero-scale branch that performs no store. Use the vector fixture above to test the nonzero path. Record nonfinite outputs as invalid experiments.
2. **Attention-head ablation.** Set the selected QSA head slice to zero for every row before output projection. Its first element is at `(row * nh + head) * hd`. Keep the key/value append, indexer and other heads unchanged. This tests the head's output contribution while preserving its existing distribution over context positions.
3. **Expert ablation.** For each matching ID in `moe_ids`, zero the corresponding weighted FP32 partial before the final merge. Preserve the other partials and shared expert without renormalization. A large negative `before_route` bias would choose a replacement expert and alter the experiment. Zeroing a partial keeps the original selection and the original amount of expert computation.
4. **Layer update ablation.** Zero the projected attention or recurrent output before the first combine. Then zero every routed partial and the shared output before the second combine. Continue to run both normalizations, positional embedding logic, recurrent updates and cache writes. This removes the two residual additions from a selected layer. It does not skip the layer or save its compute time.

## Integrate with graphs and cached state

Follow the existing `bind_routes`, `collect_routes` and `begin_prompt` implementations. A CUDA graph records kernel launches, their arguments and the addresses they reference for repeated execution. The prefix cache stores model state computed under particular weights and interventions. They require separate checks.

```text
pin attachment revision
        |
validate shapes and allocate stable buffers
        |
invalidate graphs if launch layout changed
        |
check prefix against effective model revision
        |
zero summaries -> prefill -> decode or verify
        |
one summary transfer -> synchronize -> observe
        |
release binding after outstanding device work
```

Include operation, selected sites, dimensions and captured arguments in the graph identity. On a change invalidate `graph_m1_short`, `graph_m1_long` and `graph_df2` as `bind_routes` does. Reuse a graph across coefficient revisions only when it reads the updated descriptor at an unchanged device address. Otherwise recapture. Allocate and clear buffers outside graph capture. A graph replay must add to the current request's summary.

Replace the route-only prefix revision check with a joint identity containing the routing revision and intervention revision, including the vector revision and scale. Invalidate when either changes, including detach. Observation alone can reuse a prefix. Report the cached token count separately because these rows never reach the probe. Apply the same identity checks when an unmodified scoring or priming operation follows modified generation. Release active descriptors on completion, cancellation and generation errors only after device work has finished.

Verification can process rows beyond the first rejected proposal. Count every physically evaluated row, including speculative suffixes. Use `round_end` to report matched, produced and delivered work separately. A summary accumulated across a complete verification block cannot reconstruct the activations of the accepted prefix alone.

## Implementation and evidence

- Add the descriptor checks, event schema and operator controls first. Test a read-only server, a mismatched model, a head on a recurrent layer, a wrong-length vector and a replacement while another request is queued.
- Implement the reduction in `crates/cuda/cu/qwen4_hc_ple.cu`. Mirror kernel arguments with `#[repr(C)]` and `impl_kargs!` in `crates/cuda/src/params.rs`. Verify size, offsets and exported kernel names. Use `DeviceBuffer`, `HostMappedBuffer`, `LaunchConfig`, `memset_zero_async` and `copy_dtoh_raw_async` from `crates/cuda/src/runtime.rs`. Preserve the adjacent kernels' launch dependency ordering.
- Extend `crates/cuda/tests/qwen4_kernels.rs` beside `qwen4_hc_ple_gdn_qsa_router_kernels_match_cpu_reference`. The helper `maybe_gpu` can return without running GPU assertions. Record the device and actual execution in the test log. Check exact integer counts and exact representable fixtures. For general floating-point sums compare against a host calculation with an error bound derived from the reduction depth and sum of absolute terms.
- Add the four interventions individually. Check the changed slice and every unchanged neighboring slice on small inputs. Exercise the single-row packed route, fused routing and the separate prefill path above the existing 64-row dispatch boundary in `launch_moe_and_shexp`.

### Replay the existing routing control

From the repository root, run the archived comparator in the DC-008 ticket using the following shell command.

```sh
python3 ttmp/2026/12/19/DC-008*/scripts/02-compare.py
```

I reran it against `spark.log` and `direct.log`. It matched 13 scenarios and eight routing samples across captured and direct execution. The observer recorded 158,720 selections with zero routing errors. In the 129-row case, 1,032 selections equal eight per row. The `base-small` and `biased-small` cases produced the unchanged response and different expert-zero counts described at the beginning. `restored` returned to eight selections. These are historical routing measurements. They establish a useful control for the future activation experiment.

### Run a matched intervention study

Adapt the DC-008 `scripts/live8.py` panel. Hold model, quantization, prompt IDs, seed, output limit, draft configuration and cache state fixed. Record device, kernel build, active revisions and graph capture separately from warmed replay. Compare disabled, probe-only, zero adjustment, nonzero adjustment and detached runs. Alternate order across repeated panels and retain raw timings. Run both cold and matched warm prefixes.

The HTTP panel returns a fingerprint of the formatted message. Measure exact token IDs in the runner's generation callback. For the score comparison add a test-only experiment that binds the pinned descriptor, invokes `Qwen4Cuda::eval_logits` on the common prefix, synchronizes and releases it. That method already reads back a floating-point score for every token. Its public path does not bind generation programs. Keep this replay outside the timed panel and run both members of the pair through the same prefill path.

Require matching emitted token IDs and next-token scores for disabled, read-only, zero and restored cases on the same deterministic path. For a changed run, compare scores at the last common prefix before following divergent outputs. Record selected rows, summary deltas, first changed token if any, wall time, transferred bytes, graph recaptures and completed tokens per second. A successful manipulation can leave greedy text unchanged. A performance claim needs measured end-to-end timings with and without the added launches.

## Later

- Accepted-prefix summaries require per-row contributions retained until verification resolves.
- Tensor-parallel execution needs rank-aware reductions and intervention placement.
- Raw activation export needs a distinct data-access policy and transport budget.
- Editing attention probabilities or skipping execution changes kernel and state semantics beyond these contribution experiments.
