---
Title: How lunatic-local runs Inkling on DGX Spark
Ticket: GB10-001
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_moe_sm120.cu
      Note: Expert grouping and weight layout
    - Path: repo://crates/cuda/src/runner.rs
      Note: Speculative width, timing and commits
    - Path: repo://ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/23-results.txt
      Note: Release measurements
    - Path: repo://ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/25-results.txt
      Note: Plain HTTP baseline
    - Path: repo://ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/27-report.py
      Note: Measured totals and charts
ExternalSources: []
Summary: A measured study of speculative decoding, expert reuse, kernel design and greedy disagreement on a single Spark.
LastUpdated: 2026-12-13T19:07:11.459537654-05:00
WhatFor: ""
WhenToUse: ""
---

# How lunatic-local runs Inkling on DGX Spark

One request asked Inkling-2-Mini to implement binary search in Python. The answer contained 128 tokens. The ordinary decoder processed one new position at a time and reported **48.74 tokens per second**. With the model's small prediction network enabled, the same program reported **99.27 tokens per second**. In a separate profile, each pass through the main network took considerably *longer* with prediction enabled. How did doing more work per pass cut the time per output token in half?

The main network can evaluate several proposed tokens together. It can share part of the work across their positions. If enough proposals agree with its own predictions, it can return several tokens before running again. Three counts determine how well this works on Inkling. How many positions did the GPU evaluate? How many distinct sets of weights did it use? How many tokens could the program keep?

This is a study of LunaRoute's [lunatic-local](https://github.com/lunaroute/lunatic-local/tree/3b3fc97b35c64f1d2980006cc24f518d61032932) inference engine, from a request arriving at its Rust server to the way GPU threads read four-bit weights on an NVIDIA GB10. Running the stock math on a DGX Spark required a native CUDA build and a one-line change to the runtime's device selection. Once it ran, we profiled both decoders and tested a new way to share weights.

> [!summary] What the measurements support
> - In the release server, the median of nine streamed requests rose from **48.91 to 68.76 tokens/s**. Code and math took almost the same time per speculative round. Math needed twelve fewer rounds.
> - The new kernel targeted a second read of an expert's output weights. Only **224 of 34,007** groups in a real generation qualified. Even a synthetic case designed to favor the kernel gave no speedup.
> - In a separate comparison of generated token IDs, only **three of five** prompts gave identical greedy answers. The first disagreement on one prompt was at token two. That is the next result to explain before calling the faster path exact.

![Release server throughput by prompt and decoder](../scripts/gb10-inkling-rounds.png)

The earlier [[PROJECT REPORT - Inkling 2 Mini on one DGX Spark - Every Inference Method Measured - Files, Runtimes, Speculation and Batching - A Technical Deep Dive|Inkling runtime comparison]] measured llama.cpp and vLLM, including the effects of changing the model file and serving several users. Here we hold the native checkpoint fixed and examine a single runtime closely. The companion [[ARTICLE - LLM Inference from First Principles - Inkling 2 Mini on one DGX Spark - A Textbook|textbook on inference]] develops the underlying mathematics. Sections 1–5 follow an answer through the runtime. Sections 6–11 derive the performance model and test two CUDA changes. Sections 12–15 relate those results to the project history, other Spark implementations and the unresolved output differences.

## 1. Counting the work of one answer

A language model takes a sequence of integers called **token IDs** and assigns a score to each possible next ID. The tokenizer defines how the integers encode text. A score before conversion to a probability is a **logit**. Greedy decoding chooses the ID with the highest logit. After adding that ID to the sequence, the program has a new prediction problem.

Consider the first two output tokens. The engine first processes the prompt, an operation called **prefill**. The result at the last prompt position predicts the first output token. Much of the work for earlier positions can be retained. To predict the second output token, the engine supplies the first one as a new input and consults that retained state. This incremental operation is called **decode**. For an answer of length 128, there are 127 transitions after prefill.

A **target** is the full model whose predictions define the answer. A **drafter** is a cheaper predictor that suggests a continuation. Inkling ships a drafter named DSpark in `mtp.safetensors`. MTP stands for multi-token prediction. A speculative **round** checks a sequence of proposals with the target and advances by the number of usable results. An accepted proposal must agree with the target under the verification rule. One more target prediction ends the round, either correcting the first failed proposal or extending a completely successful sequence.

### Reading the actual counters

The release log contains the following observations. The excerpt shortens the diagnostic line by omitting the timing arrays. The prompt used the benchmark's built-in request for a concise Python implementation and a step-by-step explanation of time complexity. The chat template and tokenizer made it 39 input tokens long.

```text
[spec] out=128 rounds=26 drafted=180 accepted=100 (4.88 tok/rnd) v_ms=1287.3
accept = 100/180 (55.6%, mean 4.85 tok/round, 26 rounds)
verify=1287.3ms draft=1.8ms prefill=126.5ms
```

The two averages differ. To see why, account for every output ID exactly once.

| Origin of an output ID | Count | Reason |
|---|---:|---|
| Last position of prefill | 1 | The prompt already predicts an answer token. |
| Accepted proposals | 100 | Each survived comparison against the target. |
| Other target predictions in rounds | 26 | Every complete round supplies one. |
| Final ordinary decode | 1 | The request had room for just one more token. |
| **Total** | **128** | **The request reached its budget.** |

The harness prints $(100+26)/26$ rounded to **4.85** tokens emitted inside rounds. The runner divides all 127 transitions by 26, spreading the final ordinary step across those rounds. That gives 4.8846, printed as **4.88**. The fraction $100/180$ describes something else again. It tells us how many of the checked proposals survived. A predictor that correctly suggests one token each round could score 100% on that statistic and advance by only two tokens per round.

The 180 proposals also tell us how much work the target attempted. Each round needs one input token whose ID is already known, called the **anchor**. The target evaluated $180+26=206$ rows in speculative rounds and one additional ordinary row. Plain decoding would have evaluated 127. The speedup therefore requires a reduction in the average cost per evaluated row large enough to compensate for 80 extra rows and the cost of producing the proposals.

### Two ways to measure the answer

The [command-line harness](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cli/src/bin/perf_inkling.rs#L365-L440) processes a 24-token warm-up generation, resets the runner, and measures a new generation. It divides the full output length by wall time less the recorded prefill interval. This convention includes the first predicted token in the numerator. The plain and speculative results including prefill were **46.54 and 90.40 tokens/s**. The reported decode-only values were **48.74 and 99.27**. Neither includes loading the checkpoint.

For a person reading a streamed response, two natural observations are the delay until any text arrives and the rate after that. We sent `POST /v1/chat/completions` requests over loopback and recorded a monotonic timestamp on every nonempty reasoning or answer delta. The **time to first token** (TTFT) here means time to the first such delta. The server's final usage record gives the generated token count $N$. Our streaming rate was

$$
R_{\mathrm{stream}}=\frac{N-1}{t_{\mathrm{last\ delta}}-t_{\mathrm{first\ delta}}}.
$$

The client requested 160 tokens, temperature zero, low reasoning effort, `top_p=1` and usage in the stream. It sent one warm-up question about snow, then code, prose and math in that order, three times. Each measured response yielded 160 tokens and 160 nonempty deltas. A transport event can contain several tokens in general. Counting network events as tokens would make the result depend on the server's output buffering.

| Prompt | Plain tokens/s | DSpark tokens/s | Plain TTFT, ms | DSpark TTFT, ms |
|---|---:|---:|---:|---:|
| Code | 48.90 | 67.14 | 139.22 | 138.80 |
| Prose | 48.91 | 68.76 | 134.31 | 136.17 |
| Math | 49.11 | 84.77 | 125.84 | 124.86 |

Each cell is the median of three requests. The medians over all nine rates were 48.9146 and 68.7567, a ratio of 1.406. The two modes ran in separate server processes, sequentially. There was one question per category. Repeatability on the same question says little about the range of difficulty within that category. We kept a digest of the rendered reasoning and answer for each run. All three repeats agreed within a mode for a given question. **Every question changed output between modes.** These measurements describe the observed service rates for two continuations of each prompt. They cannot establish how fast either decoder would produce the other's exact text.

## 2. From an HTTP message to a GPU operation

The server and the benchmark share a CUDA engine. Following their paths explains which parts of an experiment need a live server. A change to the chat template can alter every input ID. A change to a matrix multiplication can be isolated much closer to the device. A change to the number of tokens delivered together can affect a streaming client even if all calculated logits stay the same.

The HTTP handler parses the request, the serving layer formats the messages using Inkling's template, and the tokenizer converts the result to IDs. The CLI benchmark creates its own rendered request. Both eventually operate on token IDs. The Rust runner reports output IDs through a callback, which a server can use to send text as server-sent events (SSE).

```mermaid
flowchart TD
    H["HTTP chat request"] --> T["Render Inkling messages"]
    B["perf_inkling fixture"] --> T
    T --> I["Tokenizer produces prompt IDs"]
    I --> E["CudaEngine and single request slot"]
    E --> F["Prefill and first output ID"]
    F --> P["Plain step"]
    F --> S["DSpark proposal and target verification"]
    P --> O["Output ID callback"]
    S --> O
    O --> C["Benchmark counters or ID comparison"]
    O --> R["Text decoding and SSE"]
```

Here is the calling pattern with storage types and error handling abbreviated. The configuration for this study uses one GPU, one request slot and a context capacity of 32,768. The optional sampling argument is absent on the greedy path. Returning false from the callback asks the generator to stop.

```rust
let mut engine = CudaEngine::open_auto(
    model_path, draft_path, ctx_len, chunk,
    opts, n_slots, tp_size, devices_spec,
)?;
let (ids, stats) = engine.generate_stream(
    &prompt_ids, max_new, None, &mut sink,
)?;
```

The [engine dispatch](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/engine.rs#L861) chooses a model and device implementation. The path of interest is `CudaEngine::InklingTp1`. TP stands for tensor parallelism. A value of one keeps the computation on a single device. The [streaming method](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/engine.rs#L1682) returns the generated IDs and statistics. That return value is the place to test exact sequence equality, before any change of representation into text.

### Which weights are in memory?

The repository supports two substantially different input arrangements. A GGUF model can use a persistent `.qsc` sidecar that separates weight codes from their parameters. The experiment used the native Hugging Face configuration, index, safetensors, tokenizer and optional MTP weights. The [weight loader](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/weights.rs#L1204-L1213) and [runner initialization](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L1061-L1079) prepare arrays in the layout the kernels consume. Rearranging a matrix once at load time can eliminate indexing and unpacking work repeated at every generated position.

The precision of the checkpoint and the precision of an operation are separate facts. The fast CLI configuration uses FP8 input projections and FP8 key/value storage, mixed expert formats and a quantized projection to vocabulary scores. FP8 stores a floating-point code in eight bits. BF16 stores a value in sixteen bits. Several operations accumulate in FP32 even when their inputs occupy fewer bits. Loading the vendor's original file leaves room for differences in conversion, accumulation and rounding inside the runtime.

Three kinds of storage have different lifetimes. **Weights** belong to the loaded engine. **Request state** belongs to a slot and includes the current position and previous activations needed by later tokens. **Scratch space** holds transient results such as a quantized input or the partial outputs from experts. The GPU can replay a recorded sequence of operations called a CUDA graph. The addresses used by the graph persist across rounds even when the values are valid for just one operation. To reuse a scratch buffer safely, the program must know when its last reader finishes.

## 3. Why an RTX 5090 build failed on the Spark

A CUDA **kernel** is a function executed in parallel by many GPU threads. Both devices belong to NVIDIA's Blackwell generation. The project embeds precompiled CUDA modules, called **cubins**, in the executable. A module built for an architecture-specific instruction set must be usable by the actual device. The loader also needs to request the same name the build system used when it embedded the module. The port exposed these two requirements separately.

Our Linux AArch64 machine reported compute capability 12.1, 48 streaming multiprocessors (SMs), 24 MiB of shared L2 cache, 102,400 bytes of shared memory per SM and a maximum of 1,536 resident threads per SM. An SM executes blocks of GPU threads. Threads in a block can cooperate through the block's shared memory, while L2 serves multiple SMs. [NVIDIA specifies](https://docs.nvidia.com/dgx/dgx-spark/hardware.html) 128 GB of unified LPDDR5x on a 256-bit interface rated at 273 GB/s. The CPU and GPU share the memory system. The runner's global free-memory subtraction includes other uses of system memory, so a log line near 114 GiB does not tell us the checkpoint occupies 114 GiB.

We separated the compiler test from the driver's module load test. The first compiled the existing expert translation unit under three target names. The second called `cuModuleLoad` on the resulting images. This small experiment ruled out a need to rewrite the FP4 arithmetic just to start inference.

| Target | Compiler observation | GB10 driver observation |
|---|---|---|
| `sm_120a` | The expert module compiled. | `CUDA_ERROR_NO_BINARY_FOR_GPU` |
| `sm_121` | The assembler rejected the `.e2m1x2` conversion. | No module was produced. |
| `sm_121a` | All translation units compiled. | All 14 modules loaded. |

The [CUDA build script](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/build.rs) generates a lookup header, compiles the sources and constructs tables of embedded images. At runtime [`Sm::from_cc`](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runtime.rs#L59-L94) represents the unrecognized device as `Other(121)`. The original generic formatter produced `sm_121`. We inserted the following match arm before that formatter in `Sm::arch_name` in a disposable checkout.

```rust
Self::Other(121) => "sm_121a".into(),
```

This change preserves the numeric capability for feature tests and gives the [module lookup](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runtime.rs#L1084-L1138) the native name. We also supplied `CUDA_ARCHS=sm_121a` when building. Either change by itself leaves a mismatch. For the separate standalone CUDA probes, explicit `-gencode arch=compute_121a,code=sm_121a` avoided a generic compilation pass observed with this toolchain.

A single-target build ran the model but failed three checks about the contents and ordering of the shipping module tables. A clean build with `sm_120a,sm_86,sm_121a` in that order passed 14 smoke tests, 11 MTP tests and seven runner tests. Those 32 tests establish a useful integration baseline. The five full-model comparisons later in this report ask a different question. The port remains a [reproducible patch](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/00-sm121a.patch) in the research ticket. The production source in the shared checkout is unchanged.

## 4. What happens during a target pass

Most of the target's computation transforms vectors of length 2,304. A **hidden state** is the vector at one position and one point in this computation. Several positions form a matrix, one vector per row. Replacing a single row with several rows enables reuse of a weight matrix across those rows. The kind of layer determines how much reuse is possible.

Inkling's 24 physical layers execute 48 times per pass. A physical layer identifies stored weights. A **visit** identifies one execution with its own inputs and position in the computation. The [configuration code](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/config.rs#L410-L458) maps between these indices. The repeated part of this model consists of twelve layers executed three times.

| Physical layers, inclusive | Times through | Visits | Expert format |
|---|---:|---:|---|
| 0–5 | 1 | 6 | NVFP4 |
| 6–17 | 3 | 36 | NVFP4 |
| 18–19 | 1 | 2 | NVFP4 |
| 20–23 | 1 | 4 | MXFP8 |

Reusing the middle weights produces 44 visits with four-bit experts and four with eight-bit experts. It also explains why indexing everything by physical layer would fail. By the second execution of layer six, the hidden state has passed through twelve further transformations. Any history that depends on those activations must correspond to the correct visit. One way to check a profile is to count executions of one particular operation that occurs once per NVFP4 visit. We will use that property to identify complete passes in a trace.

### Why positions can be checked together

Attention lets the vector at a position depend on earlier positions. The model computes a **query** for the current position and compares it with stored **keys**. Those comparisons determine the weights used to combine the corresponding **values**. The key/value cache, usually shortened to KV cache, saves the work of recomputing earlier keys and values. Each stored record belongs to a particular position and visit. Some visits use a local window of recent positions. Others include much longer history. The model also uses short convolutions, which need a small ordered history of their own inputs.

In causal attention, a row cannot use information from a later row. Suppose the program already knows the last output ID and has guessed three more. It can supply all four together and still ask for the prediction at each row conditioned only on inputs up to that row. Within the block, the allowed attention pattern has a triangular shape. Fetches from the already committed history are implicit in every row below.

```text
                   inputs visible inside this pass
target prediction    anchor    d1    d2    d3
p0                      yes
p1                      yes   yes
p2                      yes   yes   yes
p3                      yes   yes   yes   yes
```

The first prediction tests `d1`. Even though `d1` is present in the same invocation, `p0` must be independent of it. The causal structure explains why the verifier can process all four inputs before it knows which guesses are right. It also gives us an experimental test. On a fixed starting state, a disagreement at `p0` between a one-row invocation and the first row of a wider invocation deserves direct investigation.

### The distinction between dense and routed projections

A dense linear layer applies the same weight matrix to every input row. A **mixture of experts** (MoE) layer first computes scores that select a small subset of its feed-forward networks, called experts. For this checkpoint each position selects eight distinct experts out of 128, with a weight for each contribution. Two positions that select different experts require different matrices, even when both positions are processed by the same kernel.

Each expert has two input projections. One produces a gate and one produces values to modulate. The code calls the combined matrix **W13**. A gated activation combines the two results into an intermediate vector of length 1,152. The output projection, **W2**, maps that vector back to 2,304 components. The runner combines the contributions and continues to the next part of the layer. These matrices dominate several measurements below, so the difference between a position and a position–expert assignment will matter.

## 5. Committing exactly the rows that survived

The target can evaluate four rows concurrently, but the validity of the predictions is ordered. Once a proposal fails, all later predictions in that round have the wrong input prefix. Testing every predicted ID independently and keeping every match would yield a sequence the target never evaluated. The implementation therefore computes the length of the longest matching prefix.

Use this small constructed example throughout the round. The previously returned token is 41, and the drafter suggests 17, 23 and 91. Suppose the target produces 17, 23, 58 and 12.

| Row | Input consumed | Target predicts | Compare with | Decision |
|---:|---:|---:|---:|---|
| 0 | 41 | 17 | 17 | Accept the first proposal. |
| 1 | 17 | 23 | 23 | Accept the second proposal. |
| 2 | 23 | 58 | 91 | Emit the target's correction. |
| 3 | 91 | 12 | — | Discard this result. Its input was wrong. |

The engine returns **17, 23, 58**. The state it keeps is the state after consuming **41, 17, 23**. This one-position difference is fundamental. Token 58 has been predicted and delivered, but its effect on the network has yet to be computed. It becomes the next anchor. If we advanced the history through 91, the next invocation would be conditioned on a token that the user never received. If we inserted 58 into the current history without evaluating it, we would be assigning it the activations computed for another ID.

The **width** is the number of rows checked together. With the ordinary rule that a proposed ID must win outright, the essential logic in [`ink2_spec_accept_advance`](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_mtp.cu#L5425-L5450) is short. This pseudocode uses zero-based rows, an exclusive upper bound for slices, and a width $w$ that includes the anchor.

```python
def decide(inputs, predictions):
    w = len(inputs)
    accepted = 0
    while accepted + 1 < w:
        if predictions[accepted] != inputs[accepted + 1]:
            break
        accepted += 1

    count = accepted + 1
    consumed = inputs[:count]
    emitted = predictions[:count]
    next_anchor = emitted[-1]
    return consumed, emitted, next_anchor
```

With no matches, the engine consumes the anchor and emits its prediction. With all three matches it can use the fourth target prediction as well. The ordinary greedy argument follows by induction. If the state represents the same history and each target row selects the same ID as a sequential target would, each accepted token extends that history correctly. The first correction is also a target prediction on that history. The proof depends on both premises. Floating-point execution at a different matrix shape and incorrect state management are two separate ways those premises could fail.

### One synchronization for the ordinary round

Launching a GPU operation from the CPU and waiting for its result has a cost even if the operation is very short. A CUDA graph records a set of GPU operations and their dependencies so the host can submit that work again. The [runner](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L2852-L2894) places verification, prefix selection, state updates and the next proposal inside a graph. The CPU can wait once for that sequence instead of deciding on the CPU between each pair of stages.

The prefill supplies the first anchor. A separate initial proposal populates candidate IDs and confidence estimates. On later rounds the host chooses how many rows to evaluate and can patch in proposals derived from past tokens. The GPU writes the result and the proposals for the following round into the slot's shared round buffer. A **tap** here is an intermediate target activation retained as input to the drafter. Committing the correct taps matters just as much for the next proposal as committing the short convolution inputs matters for the target.

```mermaid
flowchart TD
    A["Prefill returns anchor 41"] --> B["Initial proposal gives 17, 23, 91"]
    B --> C["Host chooses width 4"]
    C --> D["Target evaluates 41, 17, 23, 91"]
    D --> E["GPU compares predictions and finds 2 matches"]
    E --> F["Keep state for 41, 17, 23"]
    F --> G["Prepare proposal using anchor 58"]
    G --> H["Host synchronizes and reads the round buffer"]
    H --> J["Emit 17, 23, 58 and advance by 3"]
    J --> K["Choose next width or stop"]
```

The GPU preserves the old MTP length and the index of the last committed row for the state-update kernels. The slot's logical positions advance by the emitted count. The host independently advances its view after reading that count. Entries beyond the committed prefix must stay out of subsequent valid history. A short convolution needs an explicit history update since a rolling history cannot be reconstructed just by changing a length. The [host loop](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L3160-L3255) also updates its suffix index and calls the output callback for each ID.

This organization changes the interpretation of timers. In the binary search log `draft=1.8ms` covers the initial proposal for that run. The proposals inside subsequent replayed graphs are included in `verify=1287.3ms`. The verification timer also includes the final plain step. Dividing 1.8 ms by 26 would make the recurring draft computation appear almost free. To measure its recurring cost, inspect graph operations or time otherwise equivalent rounds with a controlled change to proposal generation.

## 6. How LunaRoute reduces the cost of proposing a continuation

The drafter has a difficult performance requirement. A more accurate draft can justify a longer verification pass. An expensive one can also consume all the time saved by verification. The [original Blackwell optimization work](https://github.com/lunaroute/lunatic-local/commit/1a09a7c) addressed several independent costs. The current source shows which decisions survived and which implementation details changed.

### Separate the recurrent computation from known inputs

A recurrent computation produces a new internal state from the old state and the previous token. The next step depends on this result. Inkling's draft projection also uses features that are already available before the recurrent loop. A linear map on concatenated inputs can be partitioned by columns. For a recurrent input $u_s$, a position-dependent feature $h_s$ and a shared feature $f$, the preactivation is

$$
z_s=W_u u_s+W_h h_s+W_f f+b.
$$

The previous token's embedding and the recurrent state form $u_s$. Compute $W_f f$ once per proposal block. Compute all available $W_h h_s$ as a matrix operation. Only $W_u u_s$ and the combination with the other terms and gate functions have to wait for the preceding prediction. This factoring keeps the nonlinear recurrence in its original order. It can change floating-point grouping, so algebra alone cannot certify identical machine results.

For rank 256 and hidden size 2,304, the original concatenation contains $2(256)+2(2304)=5120$ inputs. The three gate projections have 768 outputs. In the factored path just 512 of the 5,120 input components remain in the sequential matrix multiplication. The other 4,608 still require work, now organized as one shared projection and a batch of known rows. The tenfold reduction applies to the sequential input dimension, not the time for the whole drafter.

The [current Rust implementation](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/mtp.rs#L1423-L1502) prepares the context projections, alternates two state buffers, and launches [`ink2_mtp_rnn_fused_step`](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_mtp.cu#L728-L800). That symbol appears 189 times in the 27 profiled speculative graphs, seven per graph. The phase notes describe the original factoring using earlier kernel names. The trace and current launch site give the names to use in a profiler today.

### Restrict the draft vocabulary

A vocabulary projection computes a score for each candidate token. With 201,024 rows and hidden size 2,304, a full matrix contains 463,159,296 weights. If a candidate never appears in a draft, the target can still choose it as a correction. This property permits a tradeoff in the *draft* projection. Reducing its vocabulary reduces work and can also make a particular string harder to propose.

The [shortlist implementation](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/mtp.rs#L95-L118) allocates **28,672 fixed entries and 4,096 dynamic entries**. At capacity, 32,768 rows are about 16.3% of the full matrix. An FP8 code array at those dimensions would occupy 72 MiB, compared with about 442 MiB for the full code array, before scales and other tables. This is a size calculation. The full target still searches the valid vocabulary.

How should the fixed entries be chosen? Token IDs depend on how the tokenizer was built. The [phase report](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/docs/superpowers/specs/2026-12-07-inkling2-sm120-phase5-9-architecture-and-benchmarks.md) describes how a simple preference for low IDs missed many space-prefixed English tokens. In the current [default scoring branch](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/mtp.rs#L196-L227), a token's row norm in `markov_w1` contributes to its score. A large pinning term reserves selected entries. The code adds a default **1.10** for eligible ASCII tokens, with an optional further bias term. The historical account describes multiplication. The distinction changes which rows win, especially when norms differ substantially.

The [dynamic section](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/mtp.rs#L315-L358) remembers observed IDs absent from the fixed list. A circular array chooses which old entry to replace. A GPU gather copies the associated rows into compact tables. A rare identifier in a prompt can become available for subsequent proposals without changing the shipped model. This mechanism gives a concrete reason to test different languages and writing systems before drawing conclusions from English code.

### Extending a good prediction using the existing sequence

The normal neural proposal provides up to seven candidates following the anchor. A code edit often repeats token sequences already present in the prompt or previous output. The runner maintains a [suffix index](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L5640-L5755) over the known history. It looks for earlier occurrences of a short suffix, checks the actual IDs at candidate locations, and considers using their continuation. The code handles four-token matches and certain three-token matches, including a consistency check when two candidates are available.

The resulting verified width can reach 16, although the benchmark summary still prints `bs=8`. The candidate tokens copied from history remain proposals. In the example from section 5, a copied 91 would be rejected in exactly the same way as a neural proposal of 91. Suffix matching can improve efficiency on repetitive text without giving the drafter authority over the final choice.

The project also offers an explicitly different rule. For positive `--spec-margin`, the [vocabulary reduction kernel](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_mtp.cu#L3836-L3863) can evaluate the proposed token's logit and accept it if the gap to the winner is no greater than the margin. For example, a winning score of 8.0 and a proposed score of 7.5 differ by 0.5. A margin of 0.7 can admit the proposal despite its lower score. Every later prediction then uses the chosen alternative as history. All local comparisons in this report used the default zero margin.

## 7. How many proposals are worth checking?

Each extra proposal costs something to verify, even if an earlier mistake makes the result unusable. The correct quantity for the width decision is the expected number of tokens the round will emit divided by the time that whole round takes. A larger batch can be more efficient per evaluated row and still be a poor choice when the continuation is uncertain.

Let $w$ be the number of input rows, including the anchor. Let $p_j$ be the estimated probability that proposal $j$ is correct *given that every earlier proposal was correct*. Define $S_j$ as the probability of reaching and accepting proposal $j$. By conditional probability,

$$
S_j = \prod_{i=1}^{j}p_i,\qquad
E(w) = 1 + \sum_{j=1}^{w-1} S_j.
$$

The one accounts for the target prediction that ends the round. Each further term is the expectation of a zero-or-one variable indicating whether that proposal belongs to the accepted prefix. The product follows from conditioning. It requires no independence assumption. In practice the confidence estimates used for these probabilities are imperfect.

For a numerical example, take illustrative conditional probabilities of 0.8, 0.5 and 0.1. The first proposal survives with probability 0.8, the second with 0.4, and the third with 0.04. For the costs, use the actual first four entries in the release HTTP server's startup array.

| Width | Expected tokens | Estimated round time, ms | Expected tokens/s |
|---:|---:|---:|---:|
| 1 | 1.00 | 22.313 | 44.8 |
| 2 | 1.80 | 27.279 | 66.0 |
| 3 | 2.20 | 31.482 | 69.9 |
| 4 | 2.24 | 33.956 | 66.0 |

Here width three maximizes the rate among these choices. Going from three to four rows adds only 0.04 expected tokens at a cost of 2.47 ms. In this policy, width one still executes the speculative pipeline, including preparation for the next round. Its cost need not equal that of a plain engine opened with `--no-draft`.

The [ordinary selector](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L5757-L5797) evaluates feasible widths through eight, subject to the remaining output budget and context capacity. The suffix extension runs separately. The code below expresses the calculation for the ordinary case using milliseconds and a calibrated conditional probability per proposal.

```python
def choose_width(probabilities, cost_ms, remaining_output, free_context):
    limit = min(len(probabilities) + 1, remaining_output, free_context)
    best, expected, survive = 1, 1.0, 1.0
    best_rate = 1.0 / cost_ms[1]
    for width in range(2, limit + 1):
        survive *= probabilities[width - 2]
        expected += survive
        rate = expected / cost_ms[width]  # keyed by width in this sketch
        if rate > best_rate:
            best, best_rate = width, rate
    return best
```

There are two distinct quantities to calibrate. [`SpecCalibration`](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L5400-L5454) groups draft confidences into bins and updates its estimates from the proposals the verifier reached. In the 41, 17, 23, 91 example, the drafter earns two successes and one failure. If there had been a fourth proposal after 91, it would supply no evidence about how the drafter behaves on the correct continuation. Counting the entire unused suffix as independent errors would bias the next decision.

The **time** estimate comes from [startup measurements](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L1549-L1611). The runner prepares an example proposal, repeats its IDs for the wider positions, captures graphs at widths 1 through 8, 10, 12 and 16, and times two replays per measured width. It interpolates costs between the wider measured values. In the published 5090 experiments width eight took 8.29 ms and width sixteen took 10.16 ms. On our release server, startup estimated 39.70 and 48.17 ms. These pairs describe the cost of checking more rows. They say nothing about whether there are good proposals for those rows.

### Testing the cost estimates against completed requests

The release logs contain the number of times each width ran and the array of costs used to choose widths. That gives us a prediction to test without changing the program. For each request, multiply the count $n_w$ by the startup estimate $C_w$ for every width, then add the products. Compare the result to the runner's accumulated `v_ms` timer. For a concrete example, these were the observed width counts on the code question.

```text
width     1   2   3   4   5   6   7   8   9  10  11  12  13  14  15  16
rounds    1  16   5  12   7   2   8   6   0   0   0   0   0   0   1   3
```

Summing the entries gives 61 rounds. Multiplying each entry by its width and summing gives 310 evaluated rows. Removing one anchor per round leaves 249 proposals. The log reports 98 accepted, so the full answer has $1+61+98=160$ tokens. There is no unaccounted final step. Applying the cost array to those same counts gives **2,090.0 ms**. The three actual verification totals were **2,366.3, 2,362.0 and 2,371.3 ms**.

| Workload | Rounds | Accepted / drafted | Startup sum, ms | Observed `v_ms` | Excess over sum |
|---|---:|---:|---:|---:|---:|
| HTTP code | 61 | 98 / 249 | 2,090.0 | 2,366.3 | 13.22% |
| HTTP prose | 63 | 95 / 210 | 2,057.4 | 2,310.3 | 12.29% |
| HTTP math | 49 | 110 / 237 | 1,775.0 | 1,873.6 | 5.56% |
| CLI binary search | 26 | 100 / 180 | 999.9 | 1,287.3 | 28.74% |

The HTTP rows use the median of three observed totals. The CLI row uses a single run and its own startup array. The prose and CLI timers include a final ordinary step absent from the histograms. Code and math have no such extra step. Those two questions let us isolate the contribution of round count to the visible difference. Average measured time per round was **38.79 ms for code and 38.24 ms for math**. The corresponding progress was **2.61 and 3.24 tokens per round**. Only a small change in time per round was needed to accompany a large change in time per answer.

What can we infer about the width selector? A constant multiplicative error in every $C_w$ would leave the ranking of all widths unchanged. We have evidence that sums differ on particular prompts, but the totals cannot identify the individual errors. Startup synchronizes after two replays, actual generation synchronizes after each ordinary graph, and the selected experts depend on the input. We would need observations at the individual width and request level before attributing the excess to any one of those differences. The [recalculation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/27-report.py) and [observed totals](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/27-results.txt) are preserved in the ticket.

## 8. Counting expert groups instead of multiplying by width

The local cost calculation suggests a question about the target itself. Why would two calls of the same width cost different amounts? In a dense projection the width gives the number of input rows and fixes the matrix dimensions. In an MoE projection it fixes how many choices the router makes. The identities of those choices determine how often the GPU can reuse weights.

A **pair** is one position assigned to one expert. The kernel stores a separate partial result for each pair. A **group** is a set of at most eight pairs belonging to one expert that a matrix instruction can process together. A **descriptor** is the compact record identifying one group. The router determines the pairs first, then the implementation groups them without changing their membership.

### Following two positions through the permutation

For readability use two routes per position in this example. The actual model uses eight. Position A selects experts 3 and 7. Position B selects 7 and 4. Number the four assignments in input order. Expert 7 can now process two distinct positions together.

| Original pair ID | Position | Route index | Expert | One possible grouped index |
|---:|---|---:|---:|---:|
| 0 | A | 0 | 3 | 0 |
| 1 | A | 1 | 7 | 2 |
| 2 | B | 0 | 7 | 3 |
| 3 | B | 1 | 4 | 1 |

The array `dst2src = [0, 3, 1, 2]` maps each grouped index back to the pair ID. Expert 7 starts at grouped index two with count two. Its outputs go into partials 1 and 2. Later the program adds partials 0 and 1 for A, then 2 and 3 for B. Adding consecutive *grouped* results without recovering pair IDs would mix contributions from different positions.

For $M$ actual input rows the number of pairs is $P=8M$. If $c_e$ is the number of those pairs assigned to expert $e$, the number of descriptors is

$$
G=\sum_{e=0}^{127}\left\lceil\frac{c_e}{8}\right\rceil.
$$

For one input row the selected experts are distinct and $G=8$. For eight rows, all eight can select the same set of eight experts, yielding $G=8$ again. If their sets are disjoint, $G=64$. For more than eight rows, a single expert can require two descriptors. That last case motivated our experimental kernel.

### Reading the device representation

The Rust [`Ink2MoeNvfp4Args`](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/params.rs#L219) and [CUDA argument declaration](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_common.cuh#L180) must agree on field order, size and alignment. The arguments contain device addresses. Passing the structure by value neither copies the matrices nor extends the lifetime of the allocations it names.

The preparation kernel [counts assignments and computes prefix sums](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_moe_sm120.cu#L3656-L3722) to determine the offsets of the per-expert ranges. It also counts the number of eight-position groups required by each expert. The descriptor array begins `n_experts + 16` **32-bit words** into the `expert_offsets` workspace. Its first word holds $G$. Each following word encodes an expert, its first grouped index and its count. For the special case of one token it can emit eight singleton records directly.

```text
descriptor word             bits 31..20    bits 19..10    bits 9..0
meaning                         count         start         expert

word   = descriptors[1 + group]
expert = word & 1023
start  = (word >> 10) & 1023
count  = word >> 20

for j from 0 through count - 1:
    pair = dst2src[start + j]
    token = pair // 8
    route = pair % 8
```

In the two-route illustration, expert 7's record is $(2 \ll 20)+(2 \ll 10)+7=2{,}099{,}207$. Its two grouped indices lead to pairs 1 and 2. In that miniature example only, divide by two to recover their positions. The division by eight in the sketch belongs to the real model. The layout relies on the dimensions supported by this path. A new batching regime must recheck the field widths and allocated space.

The [host dispatch](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L4849-L4994) can reserve space for $P$ groups when it captures the graph. It does not yet know $G$ because the router has yet to run. Blocks with a group index beyond the live count can exit on the device. Fetching $G$ on the CPU to submit exactly the right number of blocks would introduce a GPU-to-host dependency inside every affected visit.

## 9. The three CUDA kernels behind a group

The input to a group is a set of positions and one expert's weights. To understand how many bytes must be accessed, first follow the intermediate values. The preparation step has already selected the pairs and packed the input vectors. The next three launches implement the two projections and the conversion between them.

```mermaid
flowchart TD
    A["Selected pairs and packed input rows"] --> B["W13 computes gate and up values"]
    B --> C["Capped SwiGLU and routing weight"]
    C --> D["BF16 intermediate for each pair"]
    D --> E["Find row maximum and quantize in blocks of 16"]
    E --> F["W2 projects back to 2304 components"]
    F --> G["FP32 partials indexed by original pair"]
    G --> H["Combine eight contributions for each position"]
```

**W13.** For hidden dimension $H=2304$ and intermediate dimension $I=1152$, the first projection has $2I$ output rows and $H$ input columns. Gate and up rows alternate. Cooperating threads exchange the two values needed for an activation. SwiGLU applies a smooth gate to one value and multiplies by the other. Inkling's version also caps values and applies the routing multiplier here. A port that multiplies by the route a second time after W2 would change the result even with perfect dot products.

**Intermediate quantization.** For each pair the [quantizer](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_moe_sm120.cu#L1316) needs a magnitude reduction across the 1,152-element row before packing its 72 groups of 16 values. A thread block that computed only part of the row cannot derive the same scale from its own fragment. Fusing this work into W13 requires coordinating the completion of that row across multiple blocks.

**W2.** The [down projection](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_moe_sm120.cu#L4831-L4876) has $H$ rows and $I$ columns. It takes its input from the quantized intermediate indexed by pair, accumulates in FP32 and writes to the original pair's partial output. The eventual combine reads eight such vectors per token. The ordering of scale application, rounding and combination matters when byte equality is part of the test.

### Locating one fragment in memory

NVFP4 stores two four-bit codes per byte and, in the representation measured here, a one-byte E4M3 scale per 16 weights. E4M3 denotes four exponent bits and three explicit fraction bits in addition to the sign bit. There are also outer scaling terms. The following address calculation concerns the code and block-scale arrays within one expert.

A warp is a group of 32 GPU threads. The matrix multiply-accumulate instruction shape `m16n8k64` combines a fragment of 16 output rows and 64 reduction coordinates with inputs for eight positions. The 16 by 64 weight fragment contains 1,024 codes, or 512 code bytes plus 64 scale bytes. In the [repacked layout](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_moe_sm120.cu#L506-L531), every lane can load 16 consecutive code bytes. The entire warp thus requests adjacent segments of the tile.

```text
tile      = (first_output_row // 16) * (K // 64) + k_step
scale_row = 8 * (lane & 1) + (lane // 4)
code_byte_offset  = 512 * tile + 16 * lane
scale_byte_offset =  64 * tile +  4 * scale_row
```

For W2, $K=1152$, so there are 18 reduction steps. At output row 32 and step 3, the tile number is $2(18)+3=39$. Lane 5 has scale row 9. Its code bytes begin at offset 20,048 and its four-byte scale word begins at offset 2,532 in the separate scale array. The code offset advances by 16 from lane to lane. Two lanes can use the same scale word. Reading the address pattern is a more precise way to understand coalescing than counting the number of load instructions in isolation.

The normal W2 block contains four warps, each handling two 16-row fragments, for 128 output rows per block. Covering 2,304 rows takes 18 such blocks per group. W13 has 36 reduction steps because $K=2304$. Both the row count and reduction dimension happen to divide the instruction dimensions evenly. The position count may be less than eight, in which case some arithmetic contributes no useful output.

### Staging data while computing

The staged kernel uses asynchronous copies (`cp.async`) to bring weight fragments into shared memory. Three successive stages allow the warp to consume one fragment while preparing a later one. The code must wait for a copy before using its results and finish using a stage before overwriting it. Removing a wait can introduce input-dependent errors that do not appear when just one tile is active.

The shared arrays in W2 are a useful resource calculation. Four warps, three stages, two fragments per stage and 512 bytes per fragment require 12,288 code bytes. Adding $4\times3\times2\times64=1536$ scale bytes gives **13,824 bytes per block**. Our trace reports that exact value. At 102,400 bytes per SM the shared-memory capacity alone allows at most seven such blocks. Thread limits, registers and allocation granularity can reduce that count further. The compiled W13 and W2 used 90 and 64 registers per thread respectively. Treating them as identical because their shared arrays match would give an unreliable estimate of simultaneous residency.

## 10. How close is the kernel to the available bandwidth?

A first estimate can be made from the model dimensions before running a profiler. Count the weights needed for one group and multiply by their storage cost. There are $2HI$ weights in W13 and $HI$ in W2. Every 16 weights require eight bytes of codes and one byte of scales. The following calculation includes just these two arrays.

| Logical weight payload | Calculation | Bytes |
|---|---|---:|
| W13 | $2 \times 2304 \times 1152 \times 9/16$ | 2,985,984 |
| W2 | $2304 \times 1152 \times 9/16$ | 1,492,992 |
| One group | $3HI \times 9/16$ | 4,478,976 |
| One plain NVFP4 visit | 8 groups | 35,831,808 |
| All plain NVFP4 visits | 44 visits | 1,576,599,552 |

This is the amount of data described by the accesses. It leaves out other layers, activation traffic, routing, outer scales, output writes and cache effects. A cache hit can satisfy a logical load without fetching the same bytes from main memory. This distinction is particularly important for repeated visits and for groups sharing an expert.

We measured the available read rate with a separate kernel reading 339,738,624 bytes per pass. After warm-up, five samples of 16 passes yielded 238.66, 233.23, 236.88, 235.77 and 235.77 GB/s. At the median **235.77 GB/s**, 35,831,808 bytes take **152.0 µs**. The actual three-kernel sequence for eight groups took **170.45 µs**. If it could deliver the same logical payload rate as the read control, the difference across 44 visits would be about **0.81 ms**. That is a useful scale against roughly 20 ms per plain token. It is neither a measured DRAM limit nor a proof that a different layout cannot do better.

The same dimensions explain why a large dense matrix benchmark predicts very little about generation. Count one multiply and one add per weight and active position. Ignoring all other traffic, useful arithmetic per byte is $2/(9/16)=3.56$ operations for one position and 28.44 for eight positions sharing all those weights. At the observed streaming rate these correspond to approximately 0.84 and 6.71 trillion useful operations per second. A warp can still execute the matrix instruction for all eight positions when most results will be discarded. Its executed arithmetic and the useful work of decoding then differ substantially.

### Looking at the actual graph

We used Nsight Systems with CUDA graph node tracing on a separate development build. The host compiler used optimization level one and no debug information. CUDA kernels were built at `-O3` in both the development and release configurations. The [trace analysis](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/11-profile.py) groups kernel events by the host launch correlation ID. A complete target pass has 44 calls to `ink2_nvfp4_w13_m8`. That check separates model execution from loading and other operations. We further selected the final timed passes and used the presence of MTP nodes to identify the speculative graphs.

This traced run produced 127 plain graphs with 674 nodes each. Its 27 speculative graphs had 742 nodes each, including 41 MTP nodes. The traced speculative run accepted 99 of 175 proposals and reported 87.90 tokens/s. The different count from the release run is a direct reason to keep the timing and acceptance data from each run together.

| Selected operations | Plain ms per graph | Speculative ms per graph |
|---|---:|---:|
| NVFP4 W13 | 5.0230 | 19.5309 |
| NVFP4 intermediate conversion | 0.1847 | 0.2048 |
| NVFP4 W2 | 2.5755 | 9.6625 |
| Dense `ink2_rows_gemm_nt128_1` | 6.0256 | 8.0905 |
| MXFP8 W13 and W2 | 1.2615 | 5.2702 |
| Fused MoE preparation | 0.8711 | 1.1630 |
| Split-K attention verification | 0.7862 | 1.2653 |
| **First device start to last device end** | **20.8883** | **51.7046** |

In the attention row, split-K means dividing a long reduction among blocks and then combining their partial results. Each operation row sums the durations of matching kernels and averages over graphs. The last row is an elapsed span. CUDA **programmatic dependent launch** (PDL) permits eligible work from dependent kernels to overlap. For example, a kernel may load immutable weights before waiting for the preceding operation's dynamic output. Summing both kernels' full durations then counts some time twice. W13 and W2 together accounted for **35.43% of summed node duration in plain graphs and 55.63% in speculative graphs**. Neither percentage is a measured fraction of latency that can be removed.

There is an immediate engineering lesson in the table. The dense kernel in the fourth row consumed more time than W13 in plain mode, but W13 rose to well over twice that dense kernel's cost during speculation. A profile of plain one-row generation would have put the two operations in the opposite order. The application mode is part of the definition of a performance problem.

## 11. Two attempts to improve the expert kernels

The profiler identifies where time is spent. It cannot tell us how much of that time is avoidable. We tested two proposals. First, launch more independent blocks for the same weights. Second, reduce the number of times those weights need to be loaded when several positions select one expert. Both proposals keep the model's routing decisions fixed.

### Experiment A. Change block geometry and the load path

With 128 rows per block and eight groups, W2 has $18\times8=144$ useful blocks. Spread evenly over 48 SMs that is only three blocks per SM across the launch. Halving the rows doubles the grid. It might give the scheduler more independent work, but it also changes how much work a warp performs after decoding its group and gathering its inputs.

We varied three binary choices independently, producing eight implementations including the stock control. One change exchanged which grid axis enumerated groups. One used direct register loads with fixed reduction lengths and three-way unrolling. One used the existing 64-row mode. The [benchmark](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/06-bench.cu) rotated the weights among 128 experts and used deterministic codes and uniform finite scales. Six sweeps alternated the order. Each time is the median in microseconds for W13, quantization and W2 together.

| Grid and load choices | 8 pairs, 8 groups | 64 pairs, 16 groups | 64 pairs, 32 groups | 64 pairs, 64 groups |
|---|---:|---:|---:|---:|
| Stock | 170.45 | 334.72 | 648.67 | 1,272.10 |
| Exchange axes | 170.69 | 335.40 | 648.93 | 1,276.10 |
| Direct | 175.04 | 339.45 | 654.70 | 1,280.54 |
| Direct, exchange axes | 172.40 | 337.00 | 650.05 | 1,282.78 |
| 64 rows | 170.95 | 332.98 | 641.68 | 1,266.52 |
| 64 rows, exchange axes | 170.61 | 335.19 | 649.62 | 1,278.17 |
| 64 rows, direct | 172.07 | 334.64 | 649.16 | 1,274.29 |
| 64 rows, direct, exchange axes | 171.95 | 335.95 | 646.11 | 1,269.65 |

The final partial buffers of the first weight bank matched the stock bytes for each shape and variant. The inputs were synthetic. This comparison checks the implementation on those inputs and says little about rounding behavior on the full distribution of model activations.

![Cost of three projection kernels at fixed pair count and varying expert reuse](../scripts/gb10-inkling-groups.png)

The strongest effect is visible across columns. Holding the 64 pairs fixed, the stock kernels took 3.80 times as long for 64 groups as for 16. The best reduction in the 32-group column was 6.99 µs, about 1.08%. The stock logical weight rates increased from 210.22 GB/s at eight groups to 225.34 GB/s at 64. Additional work gave the device more independent blocks, yet total time still rose almost in proportion to the number of groups.

For a whole-model check we switched only the row count in one instrumented executable and ran plain generation in A, B, B, A order. A used stock tiles and B used 64 rows. The measured rates were **50.25, 49.64, 50.54 and 49.81 tokens/s**. In the first pair B lost 0.61. In the second pair B won 0.73. The means, 50.03 and 50.09, differ by much less than either change. Plain decoding exercises the eight-group case, so this check leaves the speculative multi-group question open. It supplies no reason to change the default.

### Experiment B. Load W2 once for two groups

Suppose 12 positions select expert seven. The preparation code produces two adjacent descriptors for this expert, one with eight positions and one with four. Both need the same W2 weights. Could a warp retain the weight fragment, use it for the first eight positions and immediately reuse it for the remaining four?

The [paired W2 prototype](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/16-pair.cu) reuses the production fragment loader and matrix instruction wrapper. A warp owns 16 consecutive output rows. Two accumulator sets retain separate partial sums while the reduction proceeds in the same order for each output. The following sketch omits lane-level addressing but shows which operation is shared.

```text
for each adjacent pair of descriptors naming the same expert:
    clear accumulator[0] and accumulator[1]
    for k_step in 0 through 17:
        weights = load_W2_codes_and_scales(expert, row_tile, k_step)
        for half in 0, 1:
            inputs = gather_mid_fragment(descriptor[half], k_step)
            zero unused positions of inputs
            accumulator[half] += matrix_product(weights, inputs)
    for half in 0, 1:
        apply production rounding and outer scale
        scatter valid results through dst2src to partials
```

The experiment deliberately favors the idea. All positions select the same eight experts. Each comparison rotates through 16 banks of weights. We filled the output buffer with a sentinel before checking every bank for finite results and byte agreement. Each timed sample averaged 64 launches, with six samples per arm in alternating order. The third implementation gives the stock kernel an exactly sized grid using the group count we already know for this synthetic test.

| Positions per expert | Stock W2, µs | Paired W2, µs | Stock with known group count, µs |
|---:|---:|---:|---:|
| 9 | 66.835 | 67.267 | 66.276 |
| 12 | 65.317 | 67.518 | 64.6845 |
| 16 | 59.1515 | 59.343 | 59.1425 |

Every output comparison passed, and the paired kernel failed to improve any median. It changed the loading strategy and tile shape as well as the number of weight loads. The stock implementation might already benefit from L2 reuse between nearby blocks, or the extra accumulators and indexing might offset a real saving. We collected no memory-traffic counters that would distinguish these explanations.

### How often could the idea apply?

We added a diagnostic to a separate disposable build to record the groups that actual generation produced. A single thread per W2 launch counted adjacent descriptors with the same expert ID. Device printing disturbs timing. This run establishes counts only. Its 26 speculative rounds accepted 100 of 175 proposals. One ordinary step completed the output. The run differs from both the 180-proposal release run and the 27-round profiler run.

| Width | NVFP4 visits | Routed pairs | Descriptors | Second descriptor for same expert |
|---:|---:|---:|---:|---:|
| 1 | 44 | 352 | 352 | 0 |
| 2 | 88 | 1,408 | 1,116 | 0 |
| 3 | 44 | 1,056 | 708 | 0 |
| 4 | 44 | 1,408 | 850 | 0 |
| 5 | 88 | 3,520 | 2,066 | 0 |
| 7 | 132 | 7,392 | 3,870 | 0 |
| 8 | 616 | 39,424 | 18,824 | 0 |
| 15 | 44 | 5,280 | 2,074 | 62 |
| 16 | 88 | 11,264 | 4,147 | 162 |
| **Total** | **1,188** | **71,104** | **34,007** | **224** |

The count can be reconstructed from two directions. The verification and terminal passes made $(26+1)\times44=1188$ NVFP4 visits. There were $175+26+1=202$ evaluated positions, so the router produced $202\times44\times8=71{,}104$ pairs. Grouping reduced these to 34,007 logical evaluations, or 2.09 pairs per group on average.

Now consider the cost of generating the same number of tokens one at a time. For 127 transitions there must be $127\times44\times8=44{,}704$ singleton groups. The speculative trace **evaluated 59% more rows but required 23.93% fewer group evaluations** than that plain count. This is how reuse can compensate for a large number of rejected guesses. The ratio describes logical group counts for a fixed output length. The comparisons do not require the same experts to be selected on different continuations, and they do not predict a proportional change in wall time.

Finally, the additional saving available from our specific idea is bounded by $224/34{,}007=0.659\%$ of logical W2 group reads in this trace. All opportunities occur above width eight, as the grouping rule predicts. Even perfect sharing would affect only this small fraction of one projection. A production implementation would also need to handle mixed singleton and paired records and the graph's synchronization protocol. We kept the prototype in the ticket and left the existing three kernels in place.

## 12. What accounts for LunaRoute's published results?

LunaRoute publishes unusually high numbers for this model on a GeForce RTX 5090. There are two questions to ask about those results. How quickly can the runtime produce an ordinary token on that hardware? How many ordinary steps can its speculation strategy avoid on a particular answer? Reading the [published table](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/README.md#L275-L305) in this order separates the performance of the target from the additional benefit of drafting.

| RTX 5090 result reported by LunaRoute | Offline generation, tokens/s | What the row measures |
|---|---:|---|
| llama.cpp plain | 128.82 | Upstream `llama-bench` baseline |
| llama.cpp with DSpark | 173.68 | Their server setup with at most three draft tokens |
| lunatic-local plain | 222.3–226.6 | One new input position per step |
| Siphon | approximately 490 | Separate native engine |
| lunatic-local with DSpark and suffix extension | 571.9–597.2 | Adaptive multi-position verification |

Using the low end of LunaRoute's ranges, $222.3/128.82=1.73$ and $571.9/222.3=2.57$. The combined ratio is 4.44 relative to the first plain figure. These divisions help locate two sources of the reported difference. They do not assign a causal speedup to any single implementation choice. Harnesses, arithmetic, default settings and proposal limits differ. We did not rerun the 5090 experiments. Its 1,792 GB/s rated memory bandwidth is about 6.56 times the Spark's 273 GB/s. Scaling every latency by that factor would ignore cache capacity, parallelism, routing and the number of tokens emitted in a round.

### What the commit history says about optimization

The CUDA backend supplies its own embedded kernels and loads the NVIDIA driver dynamically. Owning the matrix operations gives the project control over the arrangement of weights, special cases for small row counts, fusion of adjacent operations and the placement of synchronization. Using a standard matrix library would reduce the amount of code to maintain. The decision to own these kernels is useful when the changes it enables save time across the whole decode operation. The removal of cuBLAS alone is not a measured explanation of the rates.

The strongest evidence for the project's method is a set of decisions in which similar-looking changes had opposite effects. The following timings are the authors' historical measurements from their [Blackwell phase report](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/docs/superpowers/specs/2026-12-07-inkling2-sm120-phase5-9-architecture-and-benchmarks.md).

| Change on the 5090 | Observed result | Implementation detail that matters |
|---|---|---|
| Give 2,304-wide attention residuals dedicated entry points | 0.33 ms less per round | 288 threads each handle eight BF16 elements. The two specialized kernels used 88 and 96 registers per thread, down from 157 in the combined version. |
| Let the final W13 block quantize the intermediate | 0.34 ms more per round | The extra coordination to detect row completion and the resources needed by W13 outweighed removing a launch. |
| Combine controller operations to read weights once | 0.50 ms more per round | The resulting 170-register kernel allowed only one block per SM in their test. |
| Raise maximum verification width to 24–32 | No reported speed gain, 92–120 MiB more memory | Long enough successful continuations were too uncommon to pay for the extra work. |

In the first case, $288\times8=2304$ exactly. The compiler can allocate registers for that fixed shape independently of a generic branch. On our GB10 trace the two named residual kernels each reported **96** registers, another reason to inspect the compiled program for the actual target. In the second case, the whole row must be available before a scale can be computed. Fewer kernel launches and fewer bytes in source-level expressions are both hypotheses about elapsed time. Each needs a measurement.

Three later changes make the optimization philosophy more explicit.

- [The A6000 work](https://github.com/lunaroute/lunatic-local/commit/1565187) used device SM counts, changed splitting and transfer choices, and restricted a large matrix tile after observing poor use at 32 rows. A shape that fills a chip in prefill can waste much of its work in decode.
- [The RTX 3090 work](https://github.com/lunaroute/lunatic-local/commit/3637920) rearranged a six-bit Q6KP vocabulary matrix into upper and lower bit planes. Its greedy path screens candidates, then rescores survivors with the full representation. The full scores are still needed by other operations. The specific scheme depends on that format. Applying it unchanged to this native FP8 target would have no corresponding bit-plane layout.
- [The staging and synchronization fix](https://github.com/lunaroute/lunatic-local/commit/b59fe64) addressed the lifetime of host buffers during asynchronous copies and paired dependent launches. A performance change that reuses a buffer earlier must establish when every old use completes.

On the Spark this reasoning already affects dispatch. The [runner's side-stream prefetch condition](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L1464-L1471) requires at least 32 MiB of L2 along with the relevant device features. The GB10 reported 24 MiB. The 5090's prefetch optimization therefore stays off here by default. The source contains the mechanism, but a profile of this device should not attribute any measured gain to it.

### Where 1,001.2 tokens per second comes from

The largest number in the README is a selected interval in one response. The user-visible distinction is easier to see by comparing the [streaming workloads](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/README.md#L293-L305) at zero margin with their relaxed counterparts.

| RTX 5090 streamed answer | Zero margin, tokens/s | Positive margin, tokens/s |
|---|---:|---:|
| Creative story, 512 tokens | 252.4 | 341.0–375.2 |
| Technical explanation, 512 tokens | 284.0 | 364.7–384.4 |
| Python LRU cache, 512 tokens | 494.7–498.9 | 539.0–557.5 |
| Rust LRU cache and tests, 1,024 tokens | 568.5 | 700.7 |
| Refactoring, 768 tokens | 798.4 | 890.6 |

The reported **1,001.2 tokens/s** covers the final 512 tokens of the relaxed 1,024-token Rust example, during which the authors report 12.80 tokens per round. Its full-response rate was 700.7. The zero-margin run of that task reached 568.5. Refactoring produced 8.92 tokens per round even at zero margin. A benchmark that selects a highly repetitive section and permits a lower-scoring ID is answering a different question from a full greedy request.

The same distinction between new work and reused work matters when measuring prompt processing. The authors report 16,411 tokens/s cold for a 17.5K prompt and 92,868–220,034 with prefix reuse. A **prefix cache** retains computation for an initial sequence that is identical to part of a later request. A warm request can count many input tokens whose activations already exist. A suffix match, by contrast, proposes future IDs that still need verification. Both exploit repetition, at different stages and with different requirements for reuse.

## 13. Comparisons with other Spark implementations

The closest public comparison we found was [sxuff's Inkling Spark project](https://github.com/sxuff/inkling-2-mini-spark/tree/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2). We used the prompt strings in its [benchmark script](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py) and implemented the same streaming timing convention in our own client. These comparisons share the three questions and 160-token budget. Its vLLM service used 262K capacity, ours 32K. Capacity is the maximum context the server prepared to support. Neither figure describes the length of the three questions.

| Single-stream decode, tokens/s | Code | Prose | Math | Median over requests |
|---|---:|---:|---:|---:|
| Local lunatic-local plain | 48.90 | 48.91 | 49.11 | 48.91 |
| Local lunatic-local DSpark | 67.14 | 68.76 | 84.77 | 68.76 |
| Published vLLM INT8 DSpark | 73.36 | 45.57 | 66.69 | 66.69 |
| Published vLLM DFlash2 | 83.34 | 60.38 | 83.92 | 83.34 |

The project also reports 60.5 tokens/s for stock DSpark. DFlash2 is a different learned drafter. The authors report matching their own stock outputs on nine of nine requests with the DFlash2 configuration. That is an informative check within their setup. It establishes no equality between their answers and ours. The precise prompt supplied to the neural network can depend on the engine's template and tokenizer, and numerical differences can change a greedy continuation. The public rows are the authors' measurements.

There is a useful warning in the ordering of the rows. The local DSpark median trails the published DFlash2 result by 14.58 tokens/s overall. On code the gap is 16.20, while on the other two questions our measured rates were higher. A median over three questions can change substantially when one question changes. To reach 83.34 from 68.76 at the same output count would require **17.5% less time**. At constant time per round it would require **21.2% more progress per round**. These are two ways to quantify the size of the change needed under simplifying assumptions. Neither is a prediction of what a new drafter will deliver.

Other Spark results help define experiments but use different statistics.

- [tonyd2wild's TensorFold port](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark) reports a one-user **mean over eight prompt types** of 68.2 tokens/s with DSpark and 105.5 with DFlash2. Its implementation changes the drafter within a runtime. This is stronger motivation to evaluate draft quality than a comparison across unrelated servers.
- [MiaAI Lab's TensorFold work](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold) reports **72.5 tokens/s** on sampled prose with a modified checkpoint and roughly **69** with the regular checkpoint. Its separate prefill comparison reports 5,818 tokens/s at 4K. Our synthetic 4,096-token development run reached 3,385.77. Our release 512-token prefill was 2,451.43. These are different inputs, lengths or runtime settings.
- A [community CUTLASS study](https://forums.developer.nvidia.com/t/sm121-cutlass-kernel-optimization-results-nvfp4-356-tflops-moe-grouped-gemm-on-dgx-spark/359960) reports **356 TFLOPS** for a large dense NVFP4 multiplication. It helps when considering matrix shapes with extensive reuse. The 3.56 useful operations per byte calculated for one active position explain why that number is unsuitable for estimating the cost of one token.

The best next comparison would keep the target, model file, tokenized inputs, stopping rules, precision and measurement interval fixed while changing just the drafter. The repository's Qwen DFlash support uses different state and model interfaces. An Inkling experiment requires an Inkling-specific proposal implementation, weights and tests of its handoff to this target. No switch in the measured executable performed that comparison.

## 14. The discrepancy at the second token

A speculative decoder at zero margin is often called lossless because the verifier selects the target's token at every accepted position. Section 5 identified the premise behind that claim. The target acting on a block of speculative inputs must give the same decisions on the valid prefix as the ordinary decoder. Our GB10 results give two counterexamples to end-to-end equality. They do not establish which component first disagreed.

The [built-in parity test](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cli/src/bin/perf_inkling.rs#L321-L362) renders five questions, resets the speculative engine for each question and asks for at most 96 tokens. It saves those vectors, drops the engine, opens the plain engine and repeats the questions. For each pair it prints equality and the number of identical leading IDs divided by the plain output length. It can finish successfully as a command even if the vectors differ.

| Question | Common prefix / plain length | First difference, counting from 1 | Accepted / drafted in release |
|---|---:|---:|---:|
| Arithmetic | 34 / 34 | Identical | 27 / 59 |
| Python binary search | 96 / 96 | Identical | 74 / 149 |
| TLS 1.3 explanation | 1 / 77 | 2 | 51 / 142 |
| Rust slice merge | 96 / 96 | Identical | 75 / 132 |
| Storage engines | 26 / 96 | 27 | 44 / 113 |

The Python fixture here differs slightly in wording and length from the 128-token benchmark. Its success cannot supply the missing equality check for that benchmark. The HTTP digest test is also distinct. It compared complete rendered reasoning and answer strings and did not store the IDs needed to localize a mismatch.

The actual final line was `5-prompt plain vs DSpark greedy summary: 3/5 exact`. The development and release runs agreed on which fixtures failed and where. Disabling PDL, using 64-row tiles or switching to fixed verification left the same first disagreements in the development controls. BF16 KV storage produced just one exact fixture. Combining the BF16 flags produced none. Those flags also change other computations and in some cases the reference output. This evidence cannot identify lower precision as either the cause or the cure.

### The next experiment should hold the prefix fixed

Start with the TLS question. Since the first output ID is shared, both engines should be predicting the same next token from the same prompt and anchor. No earlier speculative rounds are required to produce this failure. That makes it a much smaller diagnostic than following an answer for 27 tokens.

The proposed diagnostic below belongs in the actual greedy path. The full-logit helper can choose another projection kernel, which would change the computation under investigation. Preserve the original buffers, add distinct diagnostic storage, and read it after the existing synchronization. In a graph that also prepares the next draft, save the incoming proposal before its buffer is reused.

```text
render the TLS fixture once and save all prompt IDs
prefill the plain and speculative runners from reset
compare the starting positions and first output ID
record the actual verification width and candidate IDs
capture p0 from the verifier before prefix selection
capture the plain prediction for the same anchor
record the emitted IDs, count and next position

if the two target predictions differ:
    compare the first row at each visit on that fixed prefix
    locate the earliest different activation or route
    compare the top scores at the final vocabulary reduction
else:
    compare prefix selection, emission and position updates
```

If a small logit gap reverses the winning ID, the reduction ordering and activation differences leading to it matter. If the two predicted IDs agree but the first emitted ID differs, the buffer offsets and acceptance logic become immediate suspects. A replay of the first row while varying only later candidate IDs is an additional direct test of causal isolation. These are proposed discriminating tests. Our saved totals contain neither the disagreeing IDs nor the intermediate values.

### Which changes are justified now?

The one-line device selection belongs in a small port change with a check that capability 12.1 resolves to its embedded native table. A dedicated Linux AArch64 build would make the device result repeatable alongside the existing package checks. Keep the stock staged NVFP4 sequence and the current router. The smaller tile has no supported end-to-end gain and the extra W2 sharing is too rare in the measured request.

After localizing the output discrepancy, the next performance experiment should record elapsed time for each actual round using the existing synchronization. Record width, accepted count, emitted count and context depth. Compare average time by width with the startup estimates on the same measurement boundary. Then rerun matched requests under the old and candidate policies in alternating order. A log of the old policy alone cannot reveal whether an untested eighth proposal would have passed. Compare exact IDs as well as TTFT, total time and per-request rates.

A successful measurement would show less time for the same committed sequence under the intended rule. This criterion explains the whole investigation. The system can profitably evaluate more rows than plain decode because multiple rows share work. The new W2 kernel offered little further benefit because grouping had already captured almost all the reuse that the new kernel could express. The outstanding question is whether the faster path preserves the sequence we asked it to compute.

### Later

- **Long contexts** require a sweep over actual populated history because these short prompts did not exercise deep attention caches.
- **Concurrent requests** need a new routing census because additional independent positions change the distribution of expert counts.
- **Alternative drafters** need Inkling-specific integration and an audited target before their acceptance and quality can be compared.
- **Prefill tuning** needs separate profiles with realistic prompt lengths because the single-stream decode measurements describe small row counts.

## 15. Reproducing and checking the evidence

The local project is `/home/manuel/code/others/llms/lunatic-local`. The working record is [GB10-001](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/index.md), dated 13 December 2026. We measured version 0.4.5 at Git revision `3b3fc97b35c64f1d2980006cc24f518d61032932` with the native architecture patch. The host ran Linux AArch64, driver 580.178.04, CUDA 13.0.88, Nsight Systems 2025.3.2.474 and Rust 1.100.0. The system was shared, without a clock or power lock. Early development experiments overlapped host compilation. The release rerun followed compilation. Our evidence supports planning a follow-up on this machine, with no claim of a general device-wide distribution.

### Offline recalculation

The fastest independent check uses the saved measurements. From the project root run the following. The first script uses the Python standard library. The second uses Matplotlib, tested at 3.9.2, and regenerates both charts under the ticket's `scripts/` directory.

```bash
cd ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study
python3 scripts/26-audit.py
MPLCONFIGDIR=/tmp/gb10-mpl python3 scripts/27-report.py
```

The audit recomputes medians, checks the equality relationships of the HTTP digests, reconstructs the routing table and checks the summaries of the module and integration tests. The second script also checks the two histogram identities from section 7. Neither reruns the model. The [experiment logbook](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/reference/02-experiment-logbook-and-numerical-results.md) retains E01 through E16, including the individual data points and the build and run order.

### Repeating the device run

Use a fresh scratch directory on a Spark with the same native checkpoint and toolchain. Copy the ticket's script directory contents into that directory, confirm the model, compiler and executable paths in the scripts, and run the commands below inside a persistent terminal session such as tmux. The service scripts use a temporary loopback server on port 18671 and stop it on exit. The benchmark fetches the pinned public prompt file. The locally installed model and its tokenizer are separate prerequisites.

```bash
git clone https://github.com/lunaroute/lunatic-local.git repo
git -C repo checkout --detach 3b3fc97b35c64f1d2980006cc24f518d61032932
bash 00-build.sh
bash 22-release.sh
bash 25-plain-http.sh
bash 21-validate.sh
```

The first script applies the architecture patch once. The release command builds `perf_inkling` and `lunatic-local` with `--locked --release --no-default-features --features cuda` and `CUDA_ARCHS=sm_121a`, then runs the CLI and speculative service tests. The following command supplies the ordinary service control. The final script uses another clean clone for the three-target tests. To repeat only the five fixtures, use `repo/target/release/perf_inkling --model /path/to/Inkling-2-Mini --ctx 32768 --tp 1 --verify-parity` with the local checkpoint path. Inspect the actual summary and all five prefix lengths. Follow E01–E12 in a different scratch tree for the standalone CUDA experiments and instrumented builds. Their edits to the working sources would confound the clean release comparison.

### Sources and reading paths

The implementation links below point to the measured source revision. The measurement links open local ticket files in the project checkout. Both figures are embedded with the report. The benchmark numbers and derivations above can be read independently of the raw files.

| Question | Primary material |
|---|---|
| Which request and template? | [HTTP handler](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/serve/src/http.rs#L1205), [Inkling rendering](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/serve/src/lib.rs#L1400), [local SSE client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/08-stream.py), [upstream benchmark protocol](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py) |
| Which device and model? | [NVIDIA hardware overview](https://docs.nvidia.com/dgx/dgx-spark/hardware.html), [module loads](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/03-results.txt), [checkpoint, tokenizer and binary hashes](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/24-results.txt), [three-target suite](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/21-results.txt) |
| Which path ran? | [Layer execution](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L3846), [round orchestration](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L2963-L3255), [development traces](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/11-results.txt) |
| How does expert arithmetic work? | [Projection launches](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runner.rs#L4849-L4994), [W13](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_moe_sm120.cu#L4581), [W2](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/cu/inkling2_moe_sm120.cu#L4831), [clean sweep followed by diagnostic runs](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/07-results.txt) |
| Did either experimental change help? | [Tile control, precision controls and paired timings](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/20-results.txt), [raw routing records](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/20-routing-records.txt), [census calculation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/20-count.py) |
| What was actually emitted? | [Release CLI, parity and DSpark HTTP observations](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/23-results.txt), [plain HTTP control](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/25-results.txt), [additional parity controls](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/10-results.txt). These preserve counts, common prefix lengths and digests where recorded. |
| Where are the historical and independent comparisons? | [LunaRoute results](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/README.md#L275-L305), [5090 design notes](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/docs/superpowers/specs/2026-12-07-inkling2-sm120-phase5-9-architecture-and-benchmarks.md), [annotated source register for the Spark reports](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/sources/01-spark-sources.md) |
| Where can an implementer continue? | [Intern's implementation guide](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/analysis/01-tuning-lunatic-local-on-dgx-spark.md), [investigation diary](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/reference/01-investigation-diary.md), [experiment files](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/) |
