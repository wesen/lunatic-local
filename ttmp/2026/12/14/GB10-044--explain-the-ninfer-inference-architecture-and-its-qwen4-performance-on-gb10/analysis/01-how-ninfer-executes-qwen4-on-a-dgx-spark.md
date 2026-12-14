---
Title: How NInfer executes Qwen4 on a DGX Spark
Ticket: GB10-044
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: GB10 target and projection dispatch
    - Path: repo://ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/routes.bin.gz
      Note: Independent recorded route sequences
    - Path: repo://ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/00-pin.sh
      Note: Read-only upstream source pin
    - Path: repo://ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/01-budget.py
      Note: Recompute published budgets
    - Path: repo://ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/02-routes.py
      Note: Test cost features against actual local expert IDs
    - Path: repo://ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/03-check.py
      Note: Check all source links against the pinned implementation
ExternalSources: []
Summary: An implementation-level account of the NInfer Qwen4 DFlash2 path on a single Spark, including measured effects and open performance questions.
LastUpdated: 2026-12-14T13:32:34.099750678-05:00
WhatFor: ""
WhenToUse: ""
---

# How NInfer runs Qwen4 on one DGX Spark

> [!summary]
> NInfer served 75 mixed Qwen4-35B-A3B requests on a single DGX Spark at **143.46 decode tokens per second** with one active client. Its 199,278 decode steps delivered an average of **3.633 tokens** apiece. Mean execution time was **25.28 ms**. The architecture explains how the engine can advance several positions at that cost. The drafter searches a compact copy of the entire vocabulary, the verifier groups routed work by expert, and the runtime commits only the valid part of a speculative step. To decide which techniques matter for lunatic-local we can inspect the actual dispatch conditions, test assumptions against recorded routes and measure the effect of changes independently.

## 1. Start with one measured run

Consider an application that submits one chat request, waits for its complete response, then submits the next. On the [published single-Spark corpus](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L253-L266), the clock ran from worker release through the last of 75 complete responses. The test counted 723,902 output intervals in 5,046.15 seconds. It included long reasoning sequences and ordinary text generation. The same engine also reported **1,672.1 tokens/s** on structured generation with 32 simultaneous requests. Those numbers answer different questions about the cost of serving text.

An input prompt of $P$ tokens first goes through **prefill**. The model evaluates the prompt and selects the first output token. The **decode** phase then uses previously generated tokens to predict more output. A request returning $N$ tokens contributes $N-1$ decode intervals. With one active request at a time, let $R$ be the number of steps the engine actually executes and $D$ the number of intervals delivered across requests. Define $Y=D/R$, the mean number of intervals advanced per step. The following identity uses client wall time $T$.

$$
\text{throughput}=\frac{D}{T}=\frac{D/R}{T/R}.
$$

Using the published table gives $Y=723902/199278=3.63262$ and $T/R=25.32216$ ms. Dividing those two values gives **143.4563 tokens/s**. The separately reported mean device execution step is 25.28 ms. Multiplying by the step count accounts for approximately 5,037.75 seconds, within 8.40 seconds of the complete run. Rounding that mean to the nearest 0.01 ms already contributes about one second of uncertainty to this subtraction. The remaining time includes boundaries outside the reported step timer. We cannot assign the entire difference to HTTP, prefill or any single subsystem.

This decomposition gives an engineering test. A change that speeds up the GPU by 5% can still slow down the application if it reduces $Y$ far enough. A more expensive draft can be profitable if it saves enough target evaluations. Both effects appear in the source.

![Decode progress and step latency by workload](../scripts/ninfer-decode.png)

The figure uses the [per-request phase statistics](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L219-L229). Two instructive rows are AIME #1 and #15. Mean step times differ by 0.01 ms. The engine advances 6.19 tokens per step on the first and 3.63 on the second. The corresponding mean rates are 238.0 and 139.7 tokens/s. A story takes only 21.93 ms per step, yet advances only 1.80 tokens. The reported rate drops to 82.0. Each column is an average of per-request observations. Taking the ratio of the means can give a slightly different result.

### Benchmark conditions and source identity

This analysis follows the single-GPU **text** path in [Qwen4-35B-A3B with DFlash2](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L24-L62). The machine is one GB10 with shared CPU and GPU memory. The authors distributed separate test suites across two identical systems, with each measurement running on one system. The Spark build selects AArch64 and `sm_121a` in [NinferPlatform.cmake](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/cmake/NinferPlatform.cmake#L11-L28). It used driver 615.71.09 and CUDA 13.4. The source is [commit c64a4600f](https://github.com/Neroued/ninfer/tree/c64a4600f9603ab41c2455845907d754b33c495b). The report was published at `218171ca0`. I compared the Git objects for both releases and verified the same source tree, `4af6cc8c…`. The [pinned source record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/00-pin.txt) includes the history of the relevant components.

The [sampling profile](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/docs/performance/methodology.md#L1-L40) uses temperature 0.6, top-k 20, top-p 0.95, zero min-p, presence penalty 1 and zero frequency penalty. The service accepts nonstreamed requests through the loopback OpenAI chat endpoint. The corpus has three AIME problems with thinking enabled and a 65,536-token cap. Twelve more prompts cover code, stories, translation and structured output with thinking disabled and a 4,096-token cap. Each runs with five seeds. Prefix reuse and vision were disabled, and startup and warmup excluded. The logical context limit for this test was 131,072 tokens. These details matter for comparing the results with a streaming median, a raw kernel benchmark or a greedy verification test.

## 2. What the server owns

A complete inference engine has to maintain several kinds of state concurrently. A client owns a conversation, while a GPU kernel operates on arrays indexed by row and position. Between those two representations, the runtime must know which request owns each row, which portion of its context is valid and which resources are still in use. NInfer assigns these responsibilities to a frontend, an engine controller, a model session and a device program.

```mermaid
flowchart TD
    H[OpenAI HTTP handler] --> G[GenerationService prepares prompt]
    G --> E[Engine admits and schedules sequences]
    E --> S[Qwen4 Session reserves context and frame]
    S --> W[Execution ticket with fixed membership]
    W --> P[RankProgram binds data and graphs]
    P --> K[CUDA proposal and target operations]
    K --> D[Pending results per sequence]
    D --> C[Session commits selected prefixes]
    C --> O[Output session publishes responses]
    C -->|Next input| E
    K --> R[Completion and retirement events]
    R -->|Reusable resources| S
```

The [chat handler](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/serve/openai_chat_http.cpp#L25-L67) translates the request into internal generation options. [GenerationService::prepare](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/serve/generation_service.cpp#L378-L462) prepares the prompt, acquires the resources associated with the request and submits it to the engine. A text-generation caller can observe tokens or cancel a request without obtaining a pointer to the model's key and value storage. The [ownership model](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/docs/maintainer/engine-architecture.md#L7-L40) assigns scheduling and changes to shared execution state to the engine controller.

For each compute submission the runtime [freezes the mapping from execution rows to requests](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/runtime/engine/engine_execution.inl#L336-L361). Suppose request A is in row zero and finishes early. A later batch may assign row zero to B. A late completion still belongs to the original ticket for A. Publishing that completion against a newly read row table could deliver tokens to B or apply A's state update to B. Stable membership allows the system to pipeline scheduling and GPU work without requiring row indices to serve as permanent request identities.

The [Qwen4 session](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/session/execution.cpp#L178-L266) checks that a decode sequence has an input at its current position, that an execution permit covers the work, and that a compute frame is available. A **frame** holds the buffers and metadata for an operation while it is outstanding. The session determines the capacity available for speculative growth, chooses the physical route and submits a unit of work. The [commit routine](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/session/commit.cpp#L186-L298) later applies the particular prefix selected for each sequence. Output processing can shorten a result at a requested stop, a terminal token or the generation limit.

### Context capacity and scheduling

The [context manager](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/docs/maintainer/context-management.md#L1-L39) distinguishes two types of storage.

- **KV history** contains keys and values indexed by sequence position. It grows as a request advances. A sliding window bounds only the history of the component that uses that window.
- **State** contains the recurrent matrices, short convolutions and partial blocks associated with a particular execution position. Advancing that position changes the contents. Retaining another version allows an earlier computation to be recovered.

The **logical limit** tells the client how long one sequence can become. The **physical context pool** pays for the histories and state of the active requests. In the mixed-corpus runs NInfer budgeted approximately 80 GiB for that pool. In the public report the estimated token capacity differs across modes and batch sizes. Estimating capacity simply by dividing the entire machine's memory by KV bytes per token would omit model weights, workspaces and fixed state.

Under [the scheduling policy](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/docs/maintainer/engine-architecture.md#L75-L115), a resident sequence needs enough space to advance a required token. Additional proposed positions can use immediately available capacity. The system can admit a shorter verification when speculative capacity is scarce. Packed text prefill allocates portions of a finite token budget to different prompts, respecting their lengths and available context. Packing helps when several prompts are ready together. The published single-request corpus has no simultaneous independent prompts to pack.

The [reported suites](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L63-L66) had zero preemptions and no snapshot or replay restores. The machinery for reclaiming state is important for a general server. The published 143.46 tokens/s offers no evidence that restoring evicted requests made this particular run faster.

## 3. The resident Qwen4 model

The optimized Spark configuration uses a 31.86 GiB serialized artifact containing the target, auxiliary components and embeddings. The [published device accounting](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L24-L36) gives 31.11 GiB of resident weights with DFlash2 and the optimized head, including device-resident per-layer embeddings. The draft uses parts of the target and additional weights. The vision encoder and the alternative multi-token prediction module are left unloaded for this text path. The file size, resident allocations and amount of data fetched during a step are three different quantities.

The [conversion recipe](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/docs/maintainer/qwen4_exp-model.md#L34-L50) chooses the representation by the function of each tensor. The [loader](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/load.cpp#L72-L125) materializes the required weights and resolves their placement before the first request.

| Component | Stored representation | Consequence for execution |
|---|---|---|
| Routed experts | NVFP4 weights with block scales and activation calibration | Group assignments by expert and select an activation path for the actual load |
| Main projections, embedding, shared expert and target output head | Row-scaled FP8 | Decrease the weight payload of dense operations |
| Router, recurrent controls, normalization and convolution terms | BF16 or FP32 as specified by the recipe | Preserve the selected precision at these operations |
| Per-layer embedding table | NF4 in pages with scales by group | Fetch selected rows from a roughly 10.7 GiB table |
| DFlash2 body | Mixed Q8 and BF16 | Compute draft features for a masked block |
| Separate proposal head | Q4 with one FP16 scale per 64 entries | Search the full physical vocabulary at lower weight cost than an FP8 copy |

On the GB10 the CPU and GPU share the same physical LPDDR5X memory. The [device placement of the embedding table](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/program/ple_driver.cpp#L73-L145) still affects execution. GPU kernels can compute the row indices, gather and decode the selected rows, and incorporate them into the target without a request to a host-side provider on every step. The alternative host-backed path used on the 5090 has different scheduling requirements. Even on unified memory, eliminating a host synchronization can matter.

### One layer of the target

The checkpoint uses forty main layers. Its hidden dimension is 2,048. [Four residual streams](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/docs/maintainer/qwen4_exp-model.md#L9-L31) hold the features associated with one position. A learned mixing operation, identified as HC in the code, combines streams for the next sublayer and computes how its output will be injected back into them. The four streams enlarge the feature dimension. They do not multiply the sequence length by four.

```mermaid
flowchart TD
    R[Four residual streams per token] --> P[Selected per-layer embeddings]
    P --> A[Attention stream mixer]
    A --> L{Layer kind}
    L --> G[Gated DeltaNet recurrence]
    L --> Q[Indexed grouped-query attention]
    G --> C[Combine with residual streams]
    Q --> C
    C --> M[Feed-forward stream mixer]
    M --> T[Route to eight experts]
    M --> U[Shared expert]
    T --> B[Weighted reduction and stream update]
    U --> B
    B --> N[Next layer or final mixer and target head]
```

In [TextRun](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/execution/text.cpp#L78-L216) a position receives the appropriate per-layer embedding contribution, proceeds through attention and the feed-forward network, then feeds the next layer or the final mixer. Two kinds of attention impose different state-management requirements.

**Gated DeltaNet (GDN)** updates a recurrent state from projected queries, keys, values and learned control terms. In the [verification branch](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/execution/gdn.cpp#L57-L105) the implementation combines input projection, convolution and control computation, records information needed to reconstruct the recurrence, and combines the normalized gated output with its projection. Saving an update record matters because the verification kernel may process more positions than the caller ultimately accepts.

**Indexed sparse attention (QSA)** maintains the actual keys and values along with a second representation used to select relevant parts of the history. The indexer pools keys for groups of four tokens. It ranks complete groups for a query. The [sparse attention readout](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/execution/qsa.cpp#L17-L140) uses the full keys and values in the selected groups and the visible portion of the incomplete tail. The indexing score determines membership. It is separate from the attention score that determines the value weights. When the accumulated length is 2,051, the first 2,048 entries fill 512 groups and the next three form a partial group. A verifier must expose only positions visible to each causal query.

The distinction between pooled history and the current partial group creates a useful correctness test for every engine. Compare the state after a sequence of ordinary steps with the state after verifying a block that crosses a group boundary and accepting only part of it. Equal generated IDs on one request can conceal an incorrect stored index. [[PROJECT REPORT - GB10-027 - Why Qwen4 verification must stop at the attention boundary|Our Qwen4 verification study]] documents a related boundary in lunatic-local.

## 4. How seven draft tokens are produced

Ordinary autoregressive generation evaluates a large network once per token. A **draft** model predicts a sequence of possible continuations. A **target** model evaluates them together, using a causal mask that prevents each position from seeing its successors. DFlash2 makes two distinct decompositions of this work. The expensive transformations of the proposed positions execute in parallel. A small conditional selector preserves a dependence between consecutive proposed tokens.

The last token returned to the user has yet to serve as an input to the target. Call it the **anchor**. A DFlash2 invocation starts with that anchor and seven mask positions. At selected target layers the engine has already recorded features derived from the mean of the four residual streams at the input to the attention mixer. The [five-layer draft network](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/execution/dflash.cpp#L115-L239) consumes the block and its stored context. Its [checkpoint parameters](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/docs/maintainer/qwen4_exp-model.md#L117-L122) specify a convolution of width two, a causal sliding window of 2,048 and a selector of rank 256. The draft shares the target's token embedding. Keeping the draft history current is part of every successful commit.

```mermaid
flowchart TD
    A[Anchor plus seven masks] --> F[Five draft layers]
    H[Accepted target features in sliding history] --> F
    F --> N[Normalize the seven hidden vectors]
    N --> V[Q4 projection and top 16 per position]
    N --> S[Rank 256 selector features]
    V --> J[Conditional path through the candidates]
    S --> J
    J --> D[Proposed IDs and probabilities]
    A -->|Anchor| T[One causal target verification]
    D -->|IDs up to the granted depth| T
    T --> P[Target distributions]
    P --> R[First failure or bonus]
    D --> R
    R --> C[Commit valid state and return emitted tokens]
    C --> H
```

### The sliding window at batch one

A **thread block**, also called a CTA in this code, is a cooperative group of CUDA threads scheduled together. A **warp** is a group of 32 lanes within the block. There are only two key/value heads in the draft, shared among sixteen query heads. Assigning one block to each key/value head would expose very little parallel work. NInfer divides the history for each head into independently computable portions. Each portion produces part of a softmax numerator and denominator. A second operation rescales each part relative to a common maximum and combines them.

For a local maximum $m_i$, denominator $l_i$, unnormalized weighted sum $v_i$ and maximum $m=\max_i m_i$, the output for one query is

$$
o=\frac{\sum_i \exp(m_i-m)v_i}{\sum_i \exp(m_i-m)l_i}.
$$

This computation also has to apply the window and causal mask using logical positions when the circular buffer wraps. The [Spark-specific planner](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/softmax_attention/sliding_window/plan.cpp#L67-L111) selects a key tile of 32 and a target of 48 blocks for the eight-token case. With batch one, it requests 24 splits per key/value head and one reduction warp. These values are choices for a particular implementation and geometry. They illustrate what to vary in a local benchmark. In [[PROJECT REPORT - GB10-029 - Parallel causal attention for the Qwen4 DFlash2 draft on DGX Spark|our separate attention experiment]], increasing parallelism and sharing work across queries reduced a full-window measurement from 686.714 to 48.453 microseconds. That result measures our draft attention operation alone.

### Projection and selection across the vocabulary

The projection in `DFlashRun::finish` produces candidates for each of the seven positions. The target uses its own FP8 weights. The optimized proposal path uses a separate, quantized copy over the entire vocabulary. Each of 248,320 physical rows contains 2,048 four-bit weights and 32 FP16 scale factors. The [row constants and workspace code](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/linear/topk/workspace.h#L13-L94) distinguish 248,077 valid rows from the padded storage. A row consumes $2048/2+32\times2=1088$ bytes. One logical read of all rows therefore transfers 270,172,160 bytes. At the 235.77 GB/s measured in [our Spark bandwidth experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/reference/02-experiment-logbook-and-numerical-results.md), streaming that payload once would take about **1.146 ms**. This calculation omits dequantization, reductions, scheduling and cache effects. It is a scale estimate for the operation.

Follow the [dispatch](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/linear/topk/dispatch.cpp#L10-L73) into the [specialization for 248,320 × 2,048](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/linear/topk/q4/shapes/n248320_k2048/sliced.cu#L11-L34). Seven columns fit the eight-column variant. The [grouped CUDA kernel](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/linear/topk/q4/kernel/sliced.cuh#L55-L98) assigns 128 vocabulary rows to a 256-thread block. Each of its eight warps owns sixteen complete rows. A tile of 256 weights from one row occupies 128 bytes of codes. The implementation stages tiles, converts codes, applies scales and performs matrix products for several hidden vectors using the same weight data. Finishing a complete row within a warp avoids a reduction across warps along the hidden dimension.

Once scores are available, the [local sort](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/linear/topk/q4/kernel/sliced.cuh#L228-L259) retains sixteen keys per column from each group of 128 rows. Consider any token discarded here. At least sixteen tokens within the same group already precede it under the kernel's ordering. It cannot enter the global first sixteen. The [merge](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/linear/topk/linear_topk.cpp#L25-L55) can therefore work on these smaller sets without changing the result of top-k for the chosen weights. For seven columns the first partial array occupies $1940\times16\times7\times8=1,738,240$ bytes. Writing the entire score matrix as FP32 would require 6,952,960 bytes. These quantities describe intermediate arrays. The weights account for a much larger transfer. Weight reuse across columns and reduced temporary storage are separate benefits.

The resulting sixteen candidates at position $j$ have unary scores $u_j(t)$. For a proposed predecessor $s$, let $a_s,b_t$ be the learned predecessor and successor code vectors, and let $h_j$ be the projected selector feature. The [conditional edge computation](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/sampling/candidate_path/launch.cu#L232-L295) has the form

$$
e_j(s,t)=u_j(t)+\sum_{r=1}^{256} a_{s,r}\,h_{j,r}\,b_{t,r}.
$$

At positive temperature the [path sampler](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/sampling/candidate_path/launch.cu#L161-L230) normalizes these scores across the candidates and draws one ID. The selected ID determines the predecessor at the next position. At zero temperature it selects the largest score. The draft retains the candidate IDs and their probabilities, including the probabilities of the alternatives it did not select. The verifier needs this information to correct a rejected sample.

## 5. Preserving the target distribution

For one position and one shared prefix, call the target distribution $p$ and the proposal distribution $q$. In this benchmark $p$ incorporates the requested temperature, penalties and truncation. The draft restricts $q$ to its sixteen candidates, with probability zero everywhere else. The [Qwen4 program](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/program/dflash.cpp#L61-L148) passes the verifier the proposals, candidate tables, distributions and authorized lengths. The [sparse acceptance kernel](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/sampling/decision.cu#L260-L350) assigns a warp to each target column. The following pseudocode describes the result for one live sequence, omitting output limits and special tokens.

```text
accepted = []
for j in the proposed prefix allowed for this row
    d = draft[j]
    if greedy
        if d differs from argmax(p[j])
            return accepted followed by argmax(p[j])
    else if uniform(accept, position+j) * q[j,d] >= p[j,d]
        residual = normalize(max(0, p[j] - q[j]))
        return accepted followed by sample(residual, correction)
    append d to accepted
return accepted followed by a target token at the next position
```

The acceptance probability conditional on proposing $x$ is $\min(1,p(x)/q(x))$. The probability of emitting $x$ by acceptance is therefore $\min(p(x),q(x))$. The probability of a rejection equals the sum of the positive entries of $p-q$, since both distributions have unit mass. Sampling from the normalized positive residual contributes exactly $\max(0,p(x)-q(x))$ to the marginal probability of $x$. Adding these terms gives $p(x)$. The same argument applies again conditional on the accepted prefix. In floating-point arithmetic the implementation checks for a nonpositive computed residual mass and uses the target distribution in that case.

For example, take $p=(0.6,0.3,0.1)$ and $q=(0.5,0.5,0)$. Acceptance contributes $(0.5,0.3,0)$. On the remaining 20% of trials the correction distribution is $(0.5,0,0.5)$. This gives the third token its full probability despite its absence from the proposal support. The expected agreement under independent draws would be only $0.6\times0.5+0.3\times0.5=0.45$. A deterministic proposal of the most likely token would match a target draw with probability 0.6. The overlap rule accepts with probability 0.8. The [rational-arithmetic check](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/01-budget.py) verifies these values.

### Returning tokens and committing inputs

Assume the target verifies input positions $[a,d_1,d_2,d_3,\dots]$. It accepts $d_1,d_2$, then rejects $d_3$ and draws correction $z$. The client receives $[d_1,d_2,z]$. The valid **inputs** are $[a,d_1,d_2]$. Token $z$ will be the anchor for the next invocation. Advancing the recurrent state over $d_3$ would contaminate the next step even if the text streamed so far were perfect. The [commit path](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/program/commit.cpp#L163-L214) applies the retained prefix and updates the draft history using target features from that prefix. The other target columns have no authority to advance the sequence.

Two useful correctness properties follow. First, under identical target arithmetic and greedy decoding the accepted sequence should follow the target's argmax. Second, for sampling the proof establishes the conditional distribution of output tokens. NInfer separates random draws by position and purpose for proposal, acceptance, correction and bonus. A target-only run can consume a different random variate at the same position. Requiring identical output IDs for a fixed seed is a stronger reproducibility requirement. That requirement matters for our existing lunatic-local regression tests and affects which proposal algorithms can be substituted.

## 6. Choosing how much of the proposal to verify

The expected benefit of adding a fourth proposal depends on whether the first three survive. Denote the conditional probability of accepting proposal $j$, given acceptance of all earlier proposals, by $a_j$. If the engine tests $k$ proposals and can emit one correction or bonus, its expected advance is

$$
Y(k)=1+\sum_{j=1}^{k}\prod_{i=1}^{j}a_i.
$$

For example, if each $a_i=0.7$, three proposals provide an expected 2.533 tokens. Seven provide about 3.141. The wider operation can cost up to $3.141/2.533\approx1.24$ times as much before the narrower one wins. This is a hypothetical decision using constant conditional probabilities. Measured acceptance typically varies with position and recent output.

The [per-sequence state](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/speculative/controller.cpp#L468-L553) keeps decaying counts of attempts and successes at each position. When the first two proposals succeed and the third fails, the fourth through seventh supply no evidence about conditional acceptance. Their predecessors were never verified successfully. Recording four more failures would bias future estimates against longer blocks. After an ordinary step, the target's leading probability can instead provide evidence that generation has become more predictable.

The [expected-yield routine](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/speculative/controller.cpp#L55-L90) accumulates the survival products. For a batch the controller predicts progress across live rows and divides by the estimated time of their shared execution. It considers the physical graph width, each row's capacity and the number of active columns. The [row reduction search](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/speculative/controller.cpp#L290-L348) tries smaller extents, subject to maintaining the chosen physical route, and keeps reductions that improve the objective. This makes two forms of waste distinguishable. A row can have extra capacity that it will probably never use. A batch can also have a wide physical shape whose additional columns still cost time after one row has shortened.

### Estimating the denominator

The [latency model](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/speculative/cost_model.cpp#L144-L200) uses timing observations to fit a regularized nonnegative linear model. The [features](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/speculative/cost_model.cpp#L80-L125) include physical rows, extra target columns, active tokens, proposal work, an approximation to distinct experts and a context term. Scaling by measured times lets a relative error on a short operation influence the fit. Regularization limits coefficient growth when several features vary together. The fitted coefficients describe predicted timing. They cannot identify the time spent inside a particular kernel without a trace.

At retirement, [the online update](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/speculative/cost_model.cpp#L216-L240) divides the measured time by its base estimate. A ratio is bounded to the interval $[0.35,3]$. The old weighted sums and counts receive weight 0.85 before the new sample enters. A prior of three observations at a unit ratio moderates the correction, and the final multiplier is bounded to $[0.5,2]$. Those constants belong to this version of the implementation. They would require new calibration on a different kernel set.

One qualification is essential for interpreting DFlash2 results. In the [graph route constructor](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/speculative/round_plan.cpp#L10-L42) a shortened DFlash2 target graph still allocates $K$ proposal-head columns. An ordinary width-one route can bypass the proposal. A smaller nontrivial target width cannot be credited with a proportional saving on the full masked draft. The [maintainer discussion of same-step narrowing](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/docs/maintainer/speculative-decoding.md#L31-L58) describes another case, Qwen3.5 MoE with a split proposal such as CPU expert offload. That case has a distinct boundary at which fresh proposal information can influence the same round. The existence of a general confidence function does not establish that the resident Qwen4 Spark run took that path.

### Capturing the GPU work

A CUDA graph stores a set of launches and dependencies for replay. Reusing a graph reduces the CPU work needed to submit repeated small kernels. In the [resident Qwen4 graph path](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/program/graphs.cpp#L182-L255), the GPU can consume the draft token IDs for per-layer lookup without waiting for a host provider. A graph can encompass a succession of distinct kernels. Each still incurs its own device work and memory traffic.

The context length is a moving input. The [QSA readout](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/program/graphs.cpp#L21-L70) has launch settings appropriate to different context ranges. The [graph patch code](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/graph/patch_site.cpp#L10-L74) records kernel sites whose parameters may change. Once a request crosses into another range, the runtime can update the relevant operations. This allows grids and workspace use to follow the visible workload while preserving the rest of a captured computation. A useful engineering check is to keep a prompt fixed, raise the configured context limit and measure how many thread blocks execute in each index operation.

## 7. What happens to the eight experts per token

Qwen4-35B-A3B has 256 routed experts per main layer. For the [Spark specialization](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/h2048_i512_e256_k8.h#L12-L79), each expert receives a 2,048-element hidden vector and uses an intermediate dimension of 512. For an input $x$, a routed SwiGLU expert computes a gate projection, an up projection, an elementwise nonlinear product and a down projection. With $\alpha_e$ the selected router weights, the contribution is

$$
\sum_{e\in S(x)}\alpha_e W_{d,e}
  \left[\operatorname{SiLU}(W_{g,e}x)\odot(W_{u,e}x)\right],
\qquad |S(x)|=8.
$$

The shared expert contributes separately. A block of eight input positions has 64 routed assignments per layer. Two tokens may choose the same expert. A kernel that processes them together can use that expert's weights for both inputs. Grouping also incurs costs for counting, packing, reading the assignment map and reducing results back into token order.

The [outer dispatch](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/h2048_i512_e256_k8.cu#L501-L548) has a direct one-token path. Up to 64 input positions, the [grouping path](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/h2048_i512_e256_k8.cu#L419-L499) can count assignments with one 256-thread block. A prefix sum over the counts gives each expert a contiguous interval. A second scan allocates work units for the intervals. Each assignment stores enough information to apply the correct coefficient to the correct destination. Larger batches use separate count, scan and pack operations.

The matmul dispatch depends on the **number of assignments to one expert**. For short blocks, an expert with one or two assignments uses the vector kernels. Groups of three through eight are eligible for a compensated sixteen-bit activation path with eight columns. Larger groups have another tile shape. The implementation can schedule kernels for several ranges and let the device-side metadata identify the useful jobs. This is why timing one dense GEMM with 64 columns tells us little about this layer.

### Why four-bit arithmetic is an incomplete explanation

The code distinguishes the precision of stored weights from the precision of activations. For this shape, the allocator requires **at least 16 input positions** and eligible policies before reserving the four-bit activation path. Under the adaptive policy, the [load-range reduction](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/grouping.cuh#L107-L142) and [selection flag](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/h2048_i512_e256_k8.cu#L19-L37) also examine the maximum number of assignments to an expert. Large workloads can exploit [tiled four-bit contractions](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/moe/kernels/cuda/block_scaled/nvfp4/dgx_spark/h2048_i512_e256_k8.cu#L375-L418) with asynchronous data movement. Those kernels have important uses during prefill and batched processing.

With one active request and $K=7$, the target has at most eight input positions. The first gate already excludes the four-bit activation path. The expert weights remain NVFP4. For this particular measurement, the BF16 activation path, vector operations on short groups and reuse across assignments are more directly relevant. Attribution of the published 143.46 tokens/s to peak four-bit tensor throughput would require a path that the cited dispatch cannot take at this shape.

### Testing a cost feature on real expert IDs

Suppose a token selects eight distinct experts uniformly and each token's set is independent of the others. An expert is unused by one token with probability $248/256$. After $m$ tokens the expected number of experts used at least once is

$$
U(m)=256\left[1-(248/256)^m\right].
$$

NInfer includes [this saturation feature](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/common/speculative/cost_model.cpp#L13-L17) in its prediction model. We can test its interpretation as a count by replaying the actual expert IDs from [[PROJECT REPORT - GB10-028 - Measuring the cost of verified Qwen4 tokens on DGX Spark|our local Qwen4 traces]]. The [replay program](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/02-routes.py) checks that every token has eight distinct expert IDs and computes the union separately for each layer and round.

| Input positions | Rounds | Layer measurements | Uniform model | Observed mean | Layers with maximum load ≥ 16 |
|---:|---:|---:|---:|---:|---:|
| 4 | 244 | 9,760 | 30.53 | 19.46 | 0 |
| 8 | 106 | 4,240 | 57.42 | 34.52 | 0 |
| 12 | 1 | 40 | 81.10 | 46.65 | 0 |
| 16 | 215 | 8,600 | 101.96 | 57.07 | 80 |

![Distinct experts under independent routing and measured local reuse](../scripts/ninfer-routes.png)

The eight-position traces average 64 assignments over 34.52 distinct experts. Many groups are still small. In 47 structured rounds on the dense attention path, 59.12% of assignments belonged to groups with one or two members. The corresponding fraction in seventeen code rounds was 48.02%. Both data sets have the same dimensions. The distribution of useful work among vector and tiled paths differs.

The [observations](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/02-routes.txt) come from lunatic-local, include deliberate repeats and reflect the prompts that selected each width. Width twelve has just one round. The larger widths are useful controls outside the NInfer single-request measurement. Even at width sixteen, only 80 of 8,600 layer observations had a maximum of at least sixteen. These results support profiling actual group sizes before tuning a projection kernel. They test a statistical assumption on another engine's workload. A fitted prediction model can learn a coefficient for a biased count and still predict time accurately.

## 8. Reading the performance tables

The reported speeds use three time intervals. A **decode phase** starts after the first token. A **wave** measures an entire group of submitted requests through its last completed response. In the [authors’ definition](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L68-L75), “Steady throughput selects complete one-second intervals whose actual batch equals C”. Here $C$ denotes requested concurrency. The last choice excludes intervals in which the server is still filling or draining a batch. For a client waiting on a whole job, the wave is the more relevant measure.

| Spark workload | Concurrent requests | Steady decode, tokens/s | Whole wave, intervals/s | Whole wave divided by clients | Mean full-batch step, ms |
|---|---:|---:|---:|---:|---:|
| JSONL | 1 | 251.3 | 250.34 | 250.34 | 28.19 |
| JSONL | 8 | 771.3 | 681.24 | 85.15 | 69.48 |
| JSONL | 32 | 1,672.1 | 1,559.91 | 48.75 | 133.75 |
| C++ copy-edit | 1 | 168.2 | 162.20 | 162.20 | 28.47 |
| C++ copy-edit | 8 | 553.3 | 509.17 | 63.65 | 69.28 |
| C++ copy-edit | 32 | 1,096.7 | 955.08 | 29.85 | 141.15 |

The [published concurrency sweep](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L109-L130) exposes a particularly clear comparison. At one client the JSONL and C++ step times differ by 0.28 ms. Their observed acceptance rates are 86.9% and 55.3%. Dividing the number of intervals by the step counts gives 7.08 and 4.78. A substantial difference in delivered progress explains the different throughputs at nearly equal step times.

Dividing the aggregate rate by the number of clients measures average work per client over the common wall interval. It cannot recover individual inter-token delay or a latency percentile. For the [mixed corpus](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L253-L266), raising concurrency from one to eight increased aggregate throughput by 2.40 times and reduced elapsed time by a factor of 2.21. At eight clients the mean batch was 6.01 and the stochastic outputs contained 8.3% more intervals. Different lengths change both the numerator and the time that the service spends below the requested concurrency.

### How much faster is speculation on the same system?

The [long-context retrieval experiment](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L171-L194) includes an ordinary target control called MTP0. The authors inserted a known piece of information into a longer text and asked the model to retrieve it. Each context length had five seeds with thinking disabled and a 128-token output budget. The table shows reported means, sample standard deviations where indicated, and ratios of means.

| Prompt tokens | DFlash2 first token, s | MTP0 decode, tokens/s | DFlash2 decode, tokens/s | Ratio | DFlash2 tokens per round |
|---:|---:|---:|---:|---:|---:|
| 7,691 | 1.03 | 68.7 | 92.0 ± 6.0 | 1.34 | 2.35 |
| 64,523 | 8.32 | 64.9 | 156.6 ± 88.2 | 2.41 | 4.71 |
| 130,059 | 17.22 | 61.5 | 180.2 ± 84.6 | 2.93 | 5.27 |
| 260,107 | 37.14 | 55.5 | 91.1 ± 6.8 | 1.64 | 2.70 |

The 130,059-token case has a 28.4 ms speculative step and a 16.3 ms ordinary step. The wider operation costs 1.74 times as much and advances several times as far. Yet the large dispersion makes the 2.93 ratio difficult to generalize. The authors report that some seeds copied a 17-token answer verbatim while others produced a longer explanation. The opportunity to predict the next token changed with response style. An application that needs one short fact after reading 260,107 tokens must also account for the 37.14 seconds spent reaching the first token.

## 9. What explains the gap to lunatic-local?

The most defensible explanation combines the cost per verified step with the fraction of the proposed sequence that survives it. We can quantify the overall gap and several local mechanisms. The public measurements do not provide a factorial ablation of NInfer's components. They cannot identify how many tokens per second belong to the scheduler, the head or a particular expert kernel in isolation.

| One-client, complete wall clock | lunatic-local | NInfer published | Interpretation |
|---|---:|---:|---|
| 75 mixed requests | 109.54 | 143.46 | A 30.96% increase in local rate would match this run |
| JSONL, 8,192 output tokens | 323.90 | 250.34 | The local periodic proposal leads by 29.39% on this request |

Our [[PROJECT REPORT - GB10-022 - Why Qwen4 wins a structured benchmark and trails a mixed workload on DGX Spark|complete mixed-workload run]] generated 776,302 intervals in 7,086.894 seconds. At NInfer's published rate, the same number would take about 5,411.42 seconds. The saving needed is **1,675.48 seconds** at fixed output length. This equals a 23.64% reduction in time. The required percentage increase in rate is larger because the denominators differ. Reweighting our local rates by the published mean lengths produced 109.01 intervals/s. Changing just the fraction of work assigned to math, code, prose and the other categories explains very little here.

Both engines evaluated the same prompt set and the same total of 15,715 prompt tokens. They use different model artifacts, proposal strategies, samplers, driver versions and CUDA releases. Our device had driver 580.178.04 and CUDA 13.0. The comparison is between two systems on the same hardware class. A local repeat of the reference binary and artifact is needed to reduce the machine and software differences.

Two math items consumed 71.7% of our elapsed time. On AIME #15 our five capped requests delivered 107.98 intervals/s over complete requests. NInfer reports 139.7 ± 5.7 tokens/s inside decode. Every completion in this row reached 65,536 tokens. This makes it a useful test for sustained step cost as the context grows. Neither speed nor reaching the budget establishes that the answer was correct.

### Three engineering tests with local evidence

**Candidate coverage.** The simplest way to increase coverage is to use the existing target projection on every draft position. The [short development-build experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/reference/02-experiment-log-and-numerical-results.md) tested fifteen 512-token requests with fixed inputs and exact output comparisons. A fully initialized 40,960-row head required 2,861 verification rounds and delivered 97.27 completion tokens/s. Enlarging the candidate set to 61,440 rows and feeding back emitted IDs reduced the count to 2,589 and increased the rate to 106.67. The full FP8 vocabulary required only 2,435 rounds but cost 30.39 ms per round, compared with 27.02 ms for the enlarged subset. It achieved 100.93 completion tokens/s. These are short-run completion rates including the initial token. They support testing NInfer's combination of lower precision and broader coverage against our best subset, with the same target and the same prompts.

**Conditional acceptance.** The simplest local comparison keeps the target's existing seeded draws and changes how it predicts them. The [recorded-proposal study](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-034--couple-qwen4-draft-proposals-to-the-target-sampler-on-gb10/reference/02-experiment-log-and-numerical-results.md) tested candidate policies using the known prefix through the first rejection. One variant combining a presence penalty with a shared random draw lost 728 previously matched tokens and repaired 225 first rejections. The later counterfactual trajectory is unknown. This is a conservative comparison on recorded prefixes. Testing a different sampling rule would also require a distributional test and a deliberate decision about seed reproducibility.

**Width and cost.** A fixed width is easy to implement. The [width study](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-041--use-current-draft-confidence-to-select-qwen4-verification-width-on-gb10/reference/02-experiment-log-and-numerical-results.md) used an alternative estimate based on the expected extra progress beyond a short block. On two held-out partitions it predicted gains of 3.90% and 3.93% over a history-only choice. Creating new round boundaries changes what the next proposal sees. Only an end-to-end run can establish whether the gain survives collection of the confidence data and graph dispatch. The [[PROJECT REPORT - GB10-030 - Predicting repeated records during Qwen4 decoding on a single DGX Spark|repeated-record experiment]] already provides one positive control. Preserving the same output IDs and reducing the number of rounds from 939 to 637 improved whole-request throughput from 225.94 to 323.90 on the JSONL request. The mechanism depends on recurring fields, so its measured gain cannot be extrapolated to mathematical reasoning.

### Source history and reproduction

The development sequence makes the division of work unusually clear. The [fused target operations](https://github.com/Neroued/ninfer/commit/b6d18d4727ff70a45a8ad96571b6c2e36587ea39) entered before the Spark changes. Separate commits added [Spark draft operators](https://github.com/Neroued/ninfer/commit/9c4557a9411c80765736501f34441bff32bb5493), [the exact expert shape](https://github.com/Neroued/ninfer/commit/14a12935cf714ed19f4baf3b424fddd2388725a8) and [device embedding placement](https://github.com/Neroued/ninfer/commit/cfd123cfd1464d57867d06bf784a52886558c526). Source inspection identifies the conditions in which the work can help. The benchmark and local reproductions measure how much progress the complete implementation delivers.

The [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/reference/02-experiment-log-and-numerical-results.md) gives commands, dates and artifact identities. To repeat the calculations, use the [revision extractor](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/00-pin.sh) against a clone containing both revisions, then run [the timing and sampling calculation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/01-budget.py) and [the route comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/02-routes.py). The latter reads the recorded local IDs from GB10-028. The [source index](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/03-sources.json) lists the paths and ranges used to follow the implementation. The [plot generator](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/04-figure.py) regenerates both figures.

### Later

- Run the pinned NInfer executable and artifact on our Spark to isolate the differences introduced by the local driver, available context memory and compiler.
- Compare the full Q4 draft projection and the enlarged native subset while holding the target fixed. Measure proposal coverage, round time and the delivered sequence together.
- Profile late verification in AIME #15 and charge every kernel to its observed round width. This identifies work with enough total cost to affect the mixed result.
- Validate answer quality independently. Under stochastic decoding, a different sampled continuation alone cannot settle that question.
