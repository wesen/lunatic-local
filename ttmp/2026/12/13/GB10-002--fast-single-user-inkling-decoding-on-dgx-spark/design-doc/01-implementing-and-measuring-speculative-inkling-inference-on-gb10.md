---
Title: Implementing and measuring speculative Inkling inference on GB10
Ticket: GB10-002
Status: active
Topics:
    - architecture
    - intern-guide
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: Validation harness
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Head geometry and selector
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Shared drafter implementation
    - Path: repo://crates/cuda/src/runner.rs
      Note: Target graph, slot and state
    - Path: repo://ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/00-inputs.txt
      Note: Pinned input metadata
ExternalSources: []
Summary: A practical guide to native module selection, greedy verification, the shared draft interface and repeatable GB10 experiments.
LastUpdated: 2026-12-13T19:27:15.500332663-05:00
WhatFor: ""
WhenToUse: ""
---

# Faster Inkling inference on NVIDIA GB10

**Implementation guide for a new engineer · GB10-002 · December 2026**

A language model takes a sequence of integers called token IDs and predicts another ID. On a single DGX Spark, one version of our program generated about 49 tokens per second. Another generated 69 on the same questions. It also gave different answers. Our job is to understand the difference, preserve the ordinary decoder's choices and improve the number of tokens delivered per second.

The program is LunaRoute's `lunatic-local`. The target, Thinking Machines' Inkling-2-Mini, decides what to emit. A smaller network called a drafter guesses several upcoming tokens. The target checks those guesses together. A **round** consists of checking the guesses, keeping the usable prefix, updating state and preparing a new guess. **Width** counts the input positions checked together. **Progress** counts the output tokens we can actually keep.

This guide describes the starting code at `3b3fc97`, measurements from GB10-001 and the changes to implement next. It is a design document. Timings labeled baseline were measured. New performance objectives and proposed interfaces are identified explicitly. The running record in this ticket collects subsequent results.

## 1. The contract and the experiment

Start with one NVIDIA GB10 on Linux AArch64, one GPU, one active text request, a native Inkling-2-Mini safetensors directory, a nonempty prompt and enough context to hold it and the requested new tokens. The performance study uses 32,768 tokens of capacity and short prompts. Greedy here means choosing the highest scoring valid token, with sampling disabled and zero speculative acceptance margin. The supplied checkpoint contains a DSpark drafter. The planned alternative is the Inco Inkling-2-Mini-DFlash2 checkpoint in an explicit second directory.

For a comparison, render the same chat template once, record its token IDs, and hold target settings and stop rules fixed. Exact agreement means the returned vectors of IDs have the same values in the same order and the same length. Also compare a continuation after a partially accepted round. Two programs can print identical text up to a stop while leaving different histories for a subsequent request.

Three facts determine the implementation order.

- The published release targets an RTX 5090 CUDA architecture and an Ampere architecture. The Spark needs its own compiled modules. A one-line experiment and an explicit build flag already demonstrated feasibility.
- With the native modules, the existing greedy test agreed on three of five prompts. Find the first unequal computation before evaluating a new draft network. A better guess can mask a verification defect.
- The largest directly measured improvement opportunity is in how many tokens a round advances. An earlier attempt to reuse one expert's weights more often could have eliminated at most 224 out of 34,007 logical reads of one projection on the observed request.

The benchmark goal is to approach or exceed the best comparable public single-user result while satisfying the same output check. A first reference point is 83.34 tokens/s from the published three-question vLLM experiment. Another project reports 105.5 as a mean over eight different prompt categories. We must reproduce the respective workloads before comparing those statistics. They are research objectives, not acceptance thresholds computed from this model.

### A complete worked example

The **anchor** is the most recently emitted ID. It has not yet been consumed as a model input. Suppose the anchor is 41 and a drafter suggests 17, 23 and 91. The target processes four positions in one call. Each output can use only its position's input and the earlier inputs. This is the causal attention rule. The entries below are illustrative integers.

```text
row            0     1     2     3
input         41    17    23    91
prediction    17    23    58    12
proposal      17    23    91     -
decision      yes   yes   fix   discard
```

Return 17, 23 and 58. The prediction 12 depends on the rejected input 91. Its state must not affect later tokens. The next anchor is 58. The three **consumed** inputs are 41, 17 and 23. The three **emitted** IDs are 17, 23 and 58. Keeping this distinction explicit prevents a common one-position indexing error.

```text
start with last emitted token as anchor
check [anchor, proposals...] in one target pass
k = 0
while k + 1 < width and pred[k] == inputs[k+1]:
    k += 1
count = k + 1
retain state for input rows [0, count)
emit predicted IDs [0, count)
set anchor to pred[k]
advance position by count
```

The proof of greedy equivalence is short. If every checked target prediction on a valid prefix equals the one-row prediction on that prefix, each matching proposal extends it correctly. The first correction also comes from that same target prediction. If the full proposal matches, the last row supplies a bonus prediction. The state update has to preserve this property for the next round. A proof about prefix selection alone cannot establish equality of floating-point implementations at different widths.

## 2. Where one request goes

The server and benchmark meet at the CUDA engine. Work above the engine constructs the text and controls how the user sees the answer. Work below the engine keeps device arrays alive and runs the target and draft kernels. Follow the data through these stages before opening a large CUDA file.

```text
POST /v1/chat/completions       perf_inkling
          |                         |
     template + tokenizer      fixed fixture
          |                         |
          +------ prompt IDs -------+
                       |
             CudaEngine::open_auto
                       |
               InklingCuda, TP=1
                       |
         prefill prompt, predict first ID
                       |
             +---------+---------+
             |                   |
        step_m1             draft + verify
             |                   |
             +---- token IDs ----+
                       |
              callback and stats
                 /           \
            SSE text       ID test
```

**Prefill** processes all prompt positions and uses the last output to predict the first answer token. Incremental **decode** processes positions that follow. The CLI times a 128-token answer by dividing 128 by elapsed generation time less recorded prefill. A streamed answer has a different denominator. If the first and last nonempty text or reasoning deltas arrive at times $t_0$ and $t_1$, the post-first-token rate is $(N-1)/(t_1-t_0)$ using the server's completion token count $N$. Count usage, since one transport event can carry several IDs.

The input is a directory containing `config.json`, the tokenizer files, an index and safetensors weights. Safetensors describes named arrays with shapes, element types and byte extents. `crates/cuda/src/safetensors.rs` maps the files and validates tensor access. The GGUF and sidecar paths support other uses. The native checkpoint here requires neither a GGUF conversion nor a new sidecar.

### Public surfaces and call sites

These are abbreviated calls that show the existing argument order. See the specific files for Rust lifetimes and ownership. TP means tensor parallelism. TP=1 keeps the model on one GPU.

```rust
let mut engine = CudaEngine::open_auto(
    model_path, draft_path, ctx_len, chunk,
    opts, slots, tp, devices,
)?;
let (ids, stats) = engine.generate_stream(
    &prompt_ids, max_new, None, &mut sink,
)?;
```

- `crates/cli/src/bin/perf_inkling.rs` contains `run_cuda` and `open_plain_for_parity`. The latter preserves the target options and switches off MTP, or multi-token prediction. The built-in parity loop renders five fixtures and compares vectors. The current exit status only indicates that the command ran.
- `crates/serve/src/http.rs` contains `chat_completions`. `GET /v1/models` identifies the loaded service. `POST /v1/chat/completions` with streaming and usage enabled is the service benchmark.
- `crates/serve/src/lib.rs` contains `render_chat_inkling` and the native service constructor. At the starting revision the native Inkling call to `open_auto` passes `None` for the draft path. Propagate the existing CLI argument there.
- `crates/cuda/src/engine.rs` selects `CudaEngine::InklingTp1`. `generate_stream` takes a slice of `u32` IDs, an output budget, optional sampling parameters and a callback. The callback returns whether to continue. It returns a vector of IDs and `CudaSpecStats`. Wire the draft selection through the native TP=1 branch.
- `crates/cuda/src/runner.rs` owns `InklingCuda`, `CudaOpts`, `SingleSlot` and `Scratch`. Look here for graph capture, input positions and the lifetime of intermediate arrays. `crates/cuda/src/weights.rs` selects vector and matrix kernels for each storage format.

In a reproducer, inspect the first rendered IDs before looking at model math. The HTTP low-effort question and the CLI binary-search prompt produce different inputs. Compare each with its own plain control.

## 3. Starting the device correctly

An NVIDIA cubin contains code already compiled for a particular target. `crates/cuda/build.rs` generates the quantization lookup header, compiles CUDA translation units and embeds tables of cubins. `runtime.rs` converts a device's compute capability to an architecture name. `Kernels::load_auto` selects a table and retrieves the exported functions.

The previous probe tried the actual expert source. The driver rejected the 5090's `sm_120a` image with `CUDA_ERROR_NO_BINARY_FOR_GPU`. The assembler rejected the four-bit E2M1 conversion for generic `sm_121`. Building for `sm_121a` loaded all 14 modules. The necessary change is to associate capability 12.1 with that exact name and build the corresponding table. Preserve the existing architecture overrides and packaging tests. Do not select a different chip's architecture-specific image by a numeric near match.

```text
build time                         runtime
CUDA_ARCHS=sm_121a                 (12, 1)
         |                            |
    nvcc -cubin              Sm::from_cc, arch_name
         |                            |
embedded CUBIN_TABLES <--------- "sm_121a"
         |
   cuModuleLoadData and symbol lookup
```

For a native build, from the repository root on an AArch64 Spark with Cargo and CUDA installed, use the explicit setting already tested by GB10-001 after the architecture mapping is present.

```bash
CUDA_ARCHS=sm_121a cargo build --locked --release \
  --no-default-features --features cuda \
  --bin perf_inkling --bin lunatic-local
```

The earlier integration control used `sm_120a,sm_86,sm_121a`. It passed 14 module and loader tests, 11 draft tests and seven runner tests. A native-only build also needs meaningful checks. Keep checks of the shipped default set under the actual default configuration, and test the exported kernels and native lookup of the active table. An architecture test should catch the case where the compiler created the right modules but the runtime searched under a different name.

## 4. The target's state and arithmetic

The target updates a vector of 2,304 numbers at each position. These vectors are hidden states. A **layer** identifies a set of weights. A **visit** is an execution with a particular input and history. Six layers execute once, twelve middle layers execute three times and the last six execute once. That gives $6+3(12)+6=48$ visits using 24 physical layers. Look at `Inkling2TextConfig::num_visits` and the visit mapping in `crates/cuda/src/config.rs`.

A normalization step called RMSNorm divides a vector by the square root of its mean squared component plus a small constant, then applies learned per-component gains. After the final normalization a vocabulary projection gives one score per token. These scores are called **logits**. Greedy decoding uses the index of the highest eligible score, a reduction called **argmax**. A tiny change in a hidden state can change this index when the largest scores are close.

Attention computes a query for the current position and compares it to saved keys. The scores determine how to combine associated values. Saving keys and values in the **KV cache** avoids recomputing earlier positions. The target has 24 query heads, eight KV heads and 128 components per head. Local visits attend over a sliding window of 1,024 positions. Global visits keep more history. The target uses relative position features. The draft has its own attention geometry and positions.

A short convolution mixes a few neighboring input vectors. Its rolling history must advance only over consumed rows. The target keeps key, value, post-attention and feed-forward convolution state at each visit. During speculative checking it saves the per-row inputs temporarily. `ink2_sconv_commit_batched` moves the retained prefix into the continuing histories. Advancing just the integer position cannot restore a convolution history that already contains rejected rows.

```text
Engine lifetime
  model weights and loaded device modules
  scratch allocations at stable addresses
Request lifetime
  slot position, target KV, short convolutions
  draft KV, observed tokens, calibration
Round lifetime
  proposed IDs and confidences
  activations, route descriptors, partial outputs
  predictions, count, new anchor
```

A CUDA graph records operations and their dependencies for replay. It captures addresses and launch arguments. A variable in the Rust caller changing later cannot update a captured scalar. The implementation stores positions, draft IDs, target winners, confidence values, emitted length and emitted IDs in `SingleSlot::d_round_io`. Use its existing pointer methods. In particular, the maximum storage for a round can exceed its active width. Stable storage does not imply stable contents. Save diagnostic values before the next proposal overwrites them.

### The expensive part of a visit

A mixture-of-experts layer chooses eight of 128 feed-forward networks per position. Each assignment is a **pair**. A group descriptor names one expert and up to eight positions. If expert $e$ has $c_e$ assignments, $M$ rows produce $8M$ pairs and $\sum_e \lceil c_e/8\rceil$ groups. Two eight-row calls can therefore require very different weight traffic.

For example, two positions might choose experts 3 and 7, then 7 and 4, using just two choices for this illustration. Input-order pair IDs are 0, 1, 2 and 3. One valid grouping by expert has pair order 0, 3, 1, 2. The `dst2src` array restores the original identities so partials 0 and 1 contribute to the first position. Combining grouped neighbors instead would mix positions.

The first 44 visits use NVFP4 experts and the last four use MXFP8. The four-bit path stores eight bytes of codes and one scale byte for every 16 weights. W13 computes the gate and up projections. The gated activation includes the Inkling routing multiplier. An intermediate quantizer finds a row-wide scale. W2 projects the 1,152 intermediate values back to 2,304 components. Summing gate, up and down, one group of positions sharing one expert needs a logical weight payload of

$$
3 \cdot 2304 \cdot 1152 \cdot 9/16 = 4{,}478{,}976\ \text{bytes}.
$$

At eight groups per visit and 235.77 GB/s observed in the separate read control, this payload would take about 152 microseconds. Our isolated three-kernel median was 170.45 microseconds. This comparison excludes cache behavior and other traffic. It makes a small tile change a less promising first experiment than eliminating entire rounds. Profile `ink2_moe_prep_fused`, `ink2_nvfp4_w13_m8`, `ink2_nvfp4_quant_mid` and `ink2_nvfp4_w2_m8` in `crates/cuda/cu/inkling2_moe_sm120.cu` if new evidence points to this layer.

## 5. Find the first incorrect decision

Begin with the built-in TLS 1.3 question. The earlier two modes agreed on the first token and disagreed on the second. There is no need for an extended generation to reproduce that boundary. The stored release log gives the prefix length, but neither the token IDs nor their logits. Do not guess which operation was responsible.

The relevant alternatives are a disagreement in the target computation and an error in consuming the computed result. Separate them by observing one common input. Use the actual greedy kernel. Asking for the entire vector of logits via `step_logits` can select a different matrix implementation. An auxiliary trace of that path cannot replace the failing comparison.

```text
reset each engine to the same empty history
render once, prefill and verify the common anchor
copy anchor, actual width and proposals before reuse
record each verifier winner before acceptance
record emitted IDs and position after acceptance

if pred[0] differs from plain(anchor):
    compare the input, output and route of each visit
    bisect the first unequal operation inside that visit
else:
    check count, output offsets and the callback order
```

Perform the probe in a separate research checkout or a small test with dedicated storage. A diagnostic copy must be ordered behind its producer. Reading overlapping scratch after the graph finishes may show an unrelated tensor. An eager diagnostic pass can simplify inspection. Confirm any fix again with the captured graph and no diagnostic overhead.

Inspect these branches, treating each as a hypothesis.

- `decode_m1_device_body` calls the post-embedding pass with direct convolution commit. `verify_bs_device_body` saves candidate histories. Compare identical row zero, then compare subsequent accepted inputs against repeated one-row steps.
- In `run_layer_gpu`, global attention has a specialized one-row kernel. Verification with several rows can choose a different reduction and partitioning. Matching shapes at the output does not establish equal rounding. Check what changes if both use the same reduction order.
- A routed layer can amplify a small difference when the last selected expert changes. Locate the first unequal vector upstream of that choice. Check the dense projections, attention, weighted activation and final vocabulary reduction independently.
- After the target winners match, check `ink2_spec_accept_advance`, the short convolution commit, the old context length and host position. Compare the next token after a forced early mismatch and after a full match.

If one numerical path must change, identify which ordinary predictions changed. A solution that merely disables speculation would make a parity test vacuous. Retain the number of rounds, checked positions, accepted proposals and first disagreement. Run release builds under the five fixtures, multiple widths, reset, near-capacity and stop conditions and the three HTTP questions. Exact comparison means equality, with no numerical tolerance on IDs. Tests for intermediate numeric values should specify the reference's rounding.

## 6. How to connect a second drafter

The current DSpark runner in `crates/cuda/src/mtp.rs` consumes selected target activations, builds a private attention context and proposes seven tokens. Its recurrent part uses an embedding of the previous prediction and precomputed features. It returns confidences used to choose a width. The starting repository already has a block drafter in `qwen4_dflash2.rs` and `cu/qwen4_dflash2.cu`. Reusing this code is less risky than writing a second transformer and selector. Treat the model-specific assumptions as real implementation work.

The external Inco network is a **block drafter**. It receives the anchor's embedding and seven copies of the learned mask token's embedding. It computes seven positions in parallel using five dense layers. At each position it scores promising successor IDs using the target's vocabulary projection. A small sequential calculation selects a consistent path through the candidates. The target still verifies every proposed ID that could be committed.

```text
Target after each retained row
   visits 5, 23, 41, final norm (48)
         |        |        |       |
         +--------+--------+-------+
                    |
      concatenate 4 x 2304 components
                    |
         fc -> RMSNorm -> context K,V
                    |
       five independent draft KV rings
                    |
anchor + masks -> five draft layers
                    |
          seven candidate sets
                    |
      walk from anchor, score edges
                    |
           IDs and confidence
                    |
          existing target verifier
```

### Establish the shape contract at load time

We read the target configuration and the public safetensors header at revision `4f9088ea`. The source notes below identify the full revision. These specific dimensions define the supported input for the new integration. They come from the pinned checkpoints. No additional format or automatic sibling discovery is needed.

| Quantity | Inco Inkling DFlash2 |
|---|---:|
| Block rows and predicted positions | 8 and 7 |
| Hidden and MLP widths | 2,304 and 6,912 |
| Attention layers | 5 |
| Query heads, KV heads, head dimension | 32, 8, 128 |
| Local context capacity per layer | 2,048 |
| Rotation base | 10,000 |
| Dynamic convolution taps and group size | 2 and 16 |
| Selector rank and candidates per position | 256 and 16 |
| Vocabulary storage and valid target IDs | 201,024 and 200,058 |
| Mask ID | 200,056 |

`DFlash2Config::from_json` at the starting revision reads a top-level rotation base or a default intended for Qwen. Inco supplies `rope_parameters.rope_theta`. Rotary position encoding rotates pairs of query and key components through angles determined by the position and the configured base. A default of ten million in place of ten thousand produces valid-looking arrays representing the wrong positions. Parse and test the nested value. Retain the existing Qwen meaning when the configuration supplies its current fields.

Verify the hidden width, feature indices, head geometry, mask index, convolution shape, selector rank and number of candidates before indexing the embeddings and launching fixed-size kernels. Use the existing safetensors shape checks for the 81 tensors. The context projection is `[2304, 9216]` and the codebooks are `[201024, 256]`. The dynamic convolution projection has $2 \times 2 \times (2304/16)=576$ outputs. A comment mentioning 512 describes a different hidden dimension.

### Use the same engine and request loop

Select the alternative with the existing explicit `--draft` path. No draft path should preserve normal DSpark discovery for this target. `--no-draft` must select the ordinary control. A named draft must actually appear in startup diagnostics. Quietly falling back to DSpark could generate an entire table of incorrectly attributed results.

The following sketch describes the proposed division of responsibility. Keep the choice at the native runner boundary. Both drafters need reset, context commit, token notification and proposal operations. Reuse the existing target verification, host callback and width policy rather than duplicating the generation loop.

```text
open native target with its original target options
select drafter from explicit path and draft enablement
allocate slot and scratch with the selected tap list

prefill:
    execute target in chunks
    pass retained features to active drafter
    predict first token
    prepare initial proposal

ordinary graph round:
    verify w rows in target
    compute prefix length and emitted IDs
    commit target history for consumed rows
    commit just those rows to active drafter
    propose next block from next anchor
    synchronize and deliver emitted IDs
```

`InklingCuda::prefill` currently stores the four taps in separate `d_captured_taps` buffers. The DFlash2 context projection expects a contiguous row containing all four features. For rows A and B, the order must be `A5 A23 A41 A48 B5 B23 B41 B48`. Simply appending a complete buffer for each tap would instead begin `A5 B5 A23 B23`. Reuse an existing gather or concatenation operation where its stride and data type agree. Otherwise add a single packing kernel and a row-order test.

For a dynamic commit the existing draft KV kernel computes its start as end position minus committed count. For prefill it can use an explicit start. When a prompt chunk exceeds the 2,048-entry ring, earlier rows that will be overwritten cannot concurrently write the same slots as later rows. Commit the surviving tail using its true position or split the work into ordered chunks. After a rejection, neither unused rows nor an uncommitted anchor belong in the rings.

Check reset and prefix reuse carefully. A prefix cache can restore the target's arena and still leave stale DFlash2 rings allocated elsewhere. Only reuse a saved prefix with matching state for its active drafter. Recomputing an uncached prompt is a simpler initial choice than extending the snapshot format. Measure that choice separately from fresh prompts.

### Draft attention and score calculation

`Qwen4DFlash2::commit_context_batch` and `propose_block8_batch_async` are the relevant starting methods. A block of eight positions enters a sequence of attention, dynamic convolutions, residual additions, normalization and gated dense projections. Each query head uses its assigned key/value head. Inco uses four query heads per KV head. The existing Qwen ring kernel computes the query index as KV head times group size plus warp index, with eight warps launched. Work beyond four warps per head would address other heads and eventually exceed the output. Match the launch to the actual group and confirm bounds with the device test.

The draft configuration declares noncausal block attention. The committed context consists only of accepted target rows. Within the draft block, mask positions are constructed inputs and can attend to the other constructed positions according to the draft's rule. The target continues to enforce causality. Preserve the Qwen causal branch. Test the actual sliding-window edge and the mask attention separately.

For the selector, candidate generation uses only the target's real vocabulary. The remaining stored rows are padding. The two codebooks supply a predecessor vector and a successor vector per ID. With draft hidden projection $z_j$, previous ID $p$ and proposed ID $c$, the corrected score is

$$
s_j(p,c)=u_j(c)+\sum_{i=1}^{256}P_{p,i}z_{j,i}S_{c,i}.
$$

Here $u$ is the vocabulary projection score and $P$ and $S$ are the codebooks. Apply the checkpoint's softcap after correction, $30\tanh(s/30)$. The ordering for ideal real scores is monotonic, but confidences and finite-precision ties depend on this transformation. Write the chosen ID, then use it as the predecessor at the next step. Match the output layout expected by `SingleSlot`. Never pass an uninitialized confidence buffer to the width policy.

A probability normalized over only the best 16 candidates is conditional on that subset. Treat it as an estimate and measure acceptance on reached proposals. A full draft vocabulary search is the simplest reference for evaluating shortlist recall. A shortlist can reduce how much of the vocabulary projection must be read. Measure it only after verifying the basic drafter. The **target** must still choose over all valid IDs.

## 7. Measuring and choosing a verification width

A longer draft is useful only if enough of it survives. Let $p_j$ estimate the chance that proposal $j$ is correct given that the preceding proposals were correct. The chance that the first $j$ are all correct is the product of the first $j$ conditional probabilities. A round always emits one target token. Each survived proposal adds another. For estimated round duration $C(w)$ the ordinary policy seeks the largest value of

$$
R(w)=\frac{1+\sum_{j=1}^{w-1}\prod_{i=1}^{j}p_i}{C(w)}.
$$

If the first three conditional probabilities are 0.8, 0.5 and 0.1, the expected progress at width four is $1+0.8+0.4+0.04=2.24$. The fourth row adds only 0.04 expected tokens. Using the previous Spark startup costs, width three gives 2.20 tokens in 31.48 ms while width four gives 2.24 in 33.96 ms. Width three wins in that example. Keep the existing output and context bounds. Check historical suffix extensions separately because copied tokens can have a different probability of success.

`SpecCalibration` learns from proposals the verifier reached. A failure on the second proposal supplies evidence about proposals one and two. Later predictions assumed the wrong prefix. Counting all those as failures biases future decisions. `pick_calibrated_verify_width` combines the estimated probabilities with the measured cost array. `warmup_and_capture_graphs` times startup widths 1 through 8, 10, 12 and 16 and interpolates intermediate costs.

We can test the cost model in aggregate. For the previous release code question, startup costs times observed width frequencies predicted 2,090.0 ms. The median observed verification timer was 2,366.3 ms. On math the corresponding values were 1,775.0 and 1,873.6 ms. Both have no final plain step. Uniform scaling of every cost leaves the ranking unchanged, so these totals alone cannot prove that different choices would help.

### Collect useful measurements without adding synchronization

The existing synchronized graph launch supplies a natural timing boundary. Correlate each measured duration with the actual width, proposed count and accepted count. First implement a report that can be disabled for timed runs. Avoid copying route statistics back through the host every layer. A diagnostic census in a separate run can test why costs changed.

```text
for each completed verification round:
    time_ms[w] += elapsed_at_existing_sync
    calls[w] += 1
    output[w] += emitted
    record prefix length, width and accepted count

for each observed width:
    cost_ms[w] = time_ms[w] / calls[w]
    throughput[w] = 1000 * output[w] / time_ms[w]
```

The selected widths already depend on draft quality. An average over wide rounds is biased toward easy continuations. Use measurements to estimate costs, keep probability calibration separate, and rerun the same requests under a candidate policy. Use startup costs for widths without data. A simpler fixed width provides a control. Prefer on-device or existing host timing over a second scheduler implementation. Keep a decision only if the measured improvement persists when switching the run order and preserving IDs.

### Reading the throughput budget

The previous code question took 61 rounds for 159 transitions. It averaged 38.79 ms per round and 2.61 emitted tokens per round. At unchanged round time, 83.34 tokens/s requires about 3.23 tokens per round, and 100 requires 3.88. A slower drafter raises both requirements. Instrument the complete round including context commit and preparation of the next proposal. The CLI's printed `draft` timer covers the first proposal on the pipelined path.

A second approach is to make the target faster. In the original Nsight Systems study W13 and W2 together consumed 55.63% of summed speculative kernel durations. Dense projections also remained significant. Programmatic dependent launch permits overlapping kernels. A sum of kernel durations can exceed the interval from the first kernel's start to the last one's completion. Use whole-graph elapsed time to decide whether a kernel change actually helped.

## 8. Run order and evidence

Each substantial feature gets its own ticket before implementation. The parent benchmark record supplies links across tickets. The controls below deliberately separate functionality, exactness and speed so a faster but different answer cannot silently replace a baseline.

1. **Module support.** Exercise native and ordinary package builds. Record the driver, toolkit, compiler, selected table and loaded kernels. Run the small CUDA tests on the actual Spark. A skipped GPU test on a developer laptop is not a device result.
2. **Greedy agreement.** Save the first divergence in the actual greedy path. Keep a regression that fails on the original code. Verify the corrected engine on both compact and full checkpoint inputs, including partial acceptance and fresh state.
3. **DFlash2 integration.** Confirm which model loaded. Verify the four tap rows, selector math, proposal bounds, state advance and context wrap. Compare the ordinary engine, DSpark and the new head without changing target options. Include short tails and reset.
4. **Optimization.** Compare measured width costs, draft quality and target costs. Run the baseline, candidate, candidate, baseline order to expose drift. Change one thing at a time and keep negative trials. Rerun without trace collection for timing.
5. **Prompt processing.** Measure 512 and 4,096 input positions independently of decode. A 4,096-row matrix is a different workload from one-row generation. Compare the same token sequence and cache state. Report time to first token separately.

Use `perf_inkling --model DIR --ctx 32768 --tp 1` with the following choices. Replace DIR with the actual target directory. The new path in the last line is a planned addition to native Inkling.

```text
--no-draft --iters 128       ordinary control
--iters 128                  bundled DSpark
--verify-parity              five fixture comparison
--pp 512                     synthetic prefill
--pp 4096                    longer synthetic prefill
--draft DRAFT_DIR --iters 128  proposed DFlash2 run
```

For serving, run `lunatic-local info DIR --ctx 32768 --slots 1` and check capacity before launching an unfamiliar build. Run the server in tmux on loopback. Confirm its model ID, then send the three public questions three times, always in the same order, after one warm-up. Request low reasoning effort, zero temperature, 160 generated tokens and usage in the stream. Preserve first and last delta times, actual counts and output hashes. A hash of the rendered response is useful for checking transport. It cannot locate an ID mismatch.

Keep scripts, inputs, raw output and summarized results in the owning ticket, with source revision, exact experimental diff or generator, model and binary fingerprints, enabled options, timing boundary and load conditions. Record unsuccessful runs with the diagnostic and the next control. Retain weights, build products and large profiler databases outside Git. Link compact exported data to the analysis. Never combine profiled and unprofiled timing in a speedup ratio.

## 9. Source map and further work

Use the pinned [lunatic-local source](https://github.com/lunaroute/lunatic-local/tree/3b3fc97b35c64f1d2980006cc24f518d61032932) to find the entry points before edits. The local `GB10-001` guide and E01–E16 logbook document the hardware controls. `GB10-002/scripts/00-inputs.txt` holds the metadata for this integration.

- [NVIDIA DGX Spark hardware](https://docs.nvidia.com/dgx/dgx-spark/hardware.html) specifies the shared 128 GB LPDDR5x memory and its rated 273 GB/s bandwidth. The read control above is a measurement on our machine.
- [Inco Inkling DFlash2](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/tree/4f9088ea66c21f2b99ed657d1941c306b03e84d2) supplies the draft configuration, 989,975,616-byte safetensors file and reference integration. Its SHA-256 begins `217980ab00d11669`. Verify the full digest before loading.
- [Inco's DFlash2 description](https://inco.ai/blog/dflash2/) explains the parallel candidates and dependent choice of successors. The exact checkpoint governs dimensions and attention settings.
- [Spark comparison protocol](https://github.com/sxuff/inkling-2-mini-spark/tree/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2) gives the three-question benchmark. [TensorFold work](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark) gives a separate eight-category mean.
- `crates/cuda/tests/kernels_smoke.rs` exercises module contents and the device. `runner_parity.rs` checks the target with a compact checkpoint. `mtp_spec.rs` covers speculation. Add regression cases beside the existing behavior that they protect.

### Later

- Multi-slot service needs separate simultaneous-request state and a throughput and tail-latency protocol.
- Tensor parallelism needs tests for communication and replicated draft state across devices.
- Stochastic speculative decoding needs a sampling distribution contract independent of the greedy ID check.
- Deep-context throughput requires a history-depth sweep with genuinely populated caches.
