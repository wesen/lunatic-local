---
Title: Tuning lunatic-local on DGX Spark
Ticket: GB10-001
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: Measurement boundaries
    - Path: repo://crates/cuda/cu/inkling2_moe_sm120.cu
      Note: Descriptor builder and staged NVFP4 path
    - Path: repo://crates/cuda/src/runner.rs
      Note: Graph lifecycle and MoE dispatch
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Module selection
    - Path: repo://ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/16-pair.cu
      Note: Paired proof of concept
ExternalSources: []
Summary: "Native module selection, per-token data flow, measured grouped NVFP4 performance and an implementation plan for greedy parity."
LastUpdated: 2026-12-13T18:26:48.283015374-05:00
WhatFor: ""
WhenToUse: ""
---

# How to tune lunatic-local on DGX Spark

**An intern's implementation guide · GB10-001 · 13 December 2026**

## 1. Start with the result

The Spark runs this engine with a one-line change to CUDA module selection. The first engineering task is to test that support and reproduce the greedy output difference documented below. Keep the current three-launch expert implementation as the performance baseline. We tried eight versions of that computation. Doubling the number of blocks barely changed full-model speed.

If you have one afternoon, reproduce the port, run the five parity fixtures and isolate where the TLS answer diverges on its second token. If you have a week, measure how many different experts each verification round needs. That tells you how much work a better draft or a new matrix kernel can save.

### Results to remember

| Test on bling.local | Observed result |
|---|---:|
| Release plain, binary search, 128 tokens | 48.74 tok/s |
| Release DSpark, same prompt and length | 99.27 tok/s |
| Release HTTP plain / DSpark, median | 48.91 / 68.76 tok/s |
| Dev prefill, 512 / 4096 input tokens | 2,460 / 3,386 tok/s |
| Default DSpark vs plain, exact sequences | 3 of 5 |
| Sustained synthetic read control | 235.77 GB/s median |

These are measurements of one machine. The two decode tests time different things. The command-line benchmark asks for a specific program. HTTP measures streamed code, prose and mathematics. DSpark drafts several tokens at once, so easy continuations can make the first test much faster. The release HTTP test repeated each case three times. The rendered response hashes differed between plain and DSpark for all three prompts. Treat the rates as measurements of two different continuations. The parity test directly contradicts a blanket claim of exact greedy equivalence on this setup.

**Domain.** The measured engine is `lunatic-local` 0.4.5, revision `3b3fc97`, with the ticket's architecture patch. The target is one integrated NVIDIA GB10, one slot, native Inkling-2-Mini safetensors plus its optional `mtp.safetensors`, text prompts, greedy generation, 32,768 tokens of capacity and a 4,096-row CLI prefill chunk. The fast CLI path used FP8 dense input projections, FP8 KV, native mixed-precision experts and a quantized vocabulary projection. The service used its own single-slot defaults at the same context capacity. The model and drafter were present on the machine. The release results use Rust 1.100.0 with Cargo’s release profile. The original baseline, Nsight traces and controls used its dev profile at optimization level 1 with debug information off. Both used CUDA kernels compiled at `-O3`. See [the logbook](../reference/02-experiment-logbook-and-numerical-results.md) for all measurements and [the source notes](../sources/01-spark-sources.md) for published comparisons.

The proposed kernel is narrower. It consumes repacked NVFP4 W2 weights and the existing quantized intermediate for one expert selected by 9 through 16 positions in a single verification round. Its experimental launcher uses a synthetic arrangement described in section 7. Ordinary decode, prefill, MXFP8, other models, multi-slot requests and tensor parallelism retain their existing paths.

## 2. What the engine does

A model maps a sequence of token IDs to scores for the next ID. The tokenizer converts strings into those IDs. The neural network transforms each input into a vector called the hidden state. Its last matrix, the language model head, gives each possible next token a score or logit. Greedy decoding chooses the largest score. Sending that token back as the next input extends the sequence.

**Prefill** processes all rows of a prompt together. Many rows can share the same weight reads. **Decode** starts with the answer's first token and extends it. For a single user, the model often has only one new row to process. It still needs to fetch the weights for that row. A kernel that performs well on a large matrix multiplication can spend most of single-row decode waiting for memory.

**Speculative decoding** tries to recover that sharing. A smaller network proposes several IDs. The target checks the proposed chain in one causal pass. If proposal three is wrong, the results for later proposed positions cannot be committed. Useful throughput depends on how many positions survive and how long the whole attempt takes.

### Trace one request

```text
client
  | POST /v1/chat/completions
  v
HTTP parser -> chat template -> tokenizer
                                   |
                         prompt IDs, stop policy
                                   v
                       CudaEngine::InklingTp1
                        /                  \
              prefill prompt           generate
                    |                      |
            first prediction       plain or DSpark
                    |                      |
                    +------ token IDs -----+
                                |
                      decode text, stream SSE
```

The command-line harness joins at the tokenizer and engine level. It removes transport overhead and makes a good first debugging tool. The server is the right place to check first-token latency and pauses between visible chunks.

| File under `crates/` | What to trace at the pinned revision |
|---|---|
| `cli/src/main.rs` | CLI flags, `info` at 93, server setup |
| `serve/src/http.rs` | Route at 202, `chat_completions` at 1205, SSE output around 1361 |
| `serve/src/lib.rs` | CUDA engine creation around 480 and 580, Inkling template around 1407 |
| `cli/src/bin/perf_inkling.rs` | `run_cuda`, parity at 321, prefill and generation around 365–440 |
| `cuda/src/engine.rs` | `open_auto` at 861 and `generate_stream` at 1682 |
| `cuda/src/runner.rs` | `InklingCuda`, graph capture at 1526, generation at 2963 and `run_layer_gpu` at 3846 |

### Public and internal interfaces

Use `GET /v1/models` to check readiness and the model ID. For the measured service the ID was `Inkling-2-Mini`. Here is a short request for `POST /v1/chat/completions`. The benchmark uses longer prompts, low reasoning effort and 160 tokens.

```json
{
  "model": "default",
  "messages": [
    {"role": "user", "content": "What is 17 times 24?"}
  ],
  "temperature": 0,
  "reasoning_effort": "none",
  "max_tokens": 64,
  "stream": true,
  "stream_options": {"include_usage": true}
}
```

The client reads `data:` records until `[DONE]`. A role record can be empty. Start the decode clock on the first nonempty content or reasoning delta and stop on the last one. Count tokens with `usage.completion_tokens`. A delta is a transport unit and may contain several tokens. With N generated tokens there are N minus one intervals after the first token.

The corresponding Rust calls are shown with argument names. Consult `engine.rs` for lifetimes and concrete types.

```rust
let mut engine = CudaEngine::open_auto(
    model_path, draft_path, ctx_len, chunk,
    opts, n_slots, tp_size, devices_spec,
)?;
let (ids, stats) = engine.generate_stream(
    &prompt_ids, max_new, None, &mut sink,
)?;
```

The prompt is a slice of `u32`. The optional sampling argument is `Option<(&CudaSampleCfg, u64)>`. The callback takes a token and returns whether to continue. The return value contains `Vec<u32>` and `CudaSpecStats`. A fixture can compare IDs before detokenization. This catches differences that a rendered response might hide.

### Two loading paths

The native loader reads the Hugging Face configuration, tensor index and safetensors. It validates shapes and arranges long-lived weights for device access. The active path here packs expert codes and scales once at load time. See `weights.rs:90,1204–1213,1363–1366` and `runner.rs:1061–1079`. A BF16 unembedding can be used to construct the MTP head before the fast target replaces it with an FP8 matrix.

The separate GGUF path uses a persistent `.qsc` sidecar, with codes and parameters separated by format. The CLI checks freshness before reuse. Read `perf_inkling.rs:60–78` and `cuda/src/qsc_cuda.rs`. Do not delete that cache between runs. Optimizing the Q4_K dot product in `qsc_gemv.cu` would leave the measured native NVFP4 path unchanged.

## 3. Make the hardware visible to the program

Our device probe reported 48 streaming multiprocessors (SMs), 1,536 resident threads per SM as a hardware limit, 24 MiB L2, 102,400 bytes of shared memory per SM and 101,376 bytes of opt-in shared memory per block. The CPU and GPU share system memory. [NVIDIA's hardware guide](https://docs.nvidia.com/dgx/dgx-spark/hardware.html) lists 128 GB of LPDDR5x and 273 GB/s peak. The driver's global free-memory value varies with the whole system. `runner.rs:1661` subtracts free from total. The roughly 110 GiB displayed by the harness cannot be attributed to this model.

A CUDA **block** or CTA is a group of threads scheduled on one SM. Threads execute instructions in 32-lane warps. A register is private to a lane. Shared memory is local to a block. L2 is shared across SMs. Feeding the tensor cores requires enough independent loads to cover latency. Registers and shared memory both limit how many blocks can be resident simultaneously.

### From source file to running kernel

```text
build.rs                          running binary
  |                                   |
  | generate qsc_tables.cuh           | device CC = (12,1)
  | nvcc -cubin -arch=sm_121a         | Sm::from_cc
  v                                   v
14 ELF images                    Other(121)
  |                                   | arch_name()
  v                                   v
include_bytes! -> CUBIN_TABLES <- "sm_121a"
                       |
             Kernels::load_auto
                       |
           module -> function -> launch
```

The default build produces `sm_120a` for RTX 5090 and `sm_86` for Ampere. Two problems prevent a flag-only port. The driver rejected the 120a MoE cubin with `CUDA_ERROR_NO_BINARY_FOR_GPU`. The build script accepts an explicit list, but the original loader formats the unknown capability as `sm_121`. With that generic target ptxas rejected the E2M1 FP4 conversion. The native `sm_121a` tag both assembled the necessary instructions and loaded all 14 modules.

In `crates/cuda/src/runtime.rs` inspect `Sm::from_cc`, `cc_num` and `arch_name` around lines 59–94. The measured edit inserts this match arm just before the generic formatter.

```rust
Self::Other(121) => "sm_121a".into(),
```

The numeric capability stays 121. Feature checks remain intact. The loader at lines 1084–1138 can then use its exact table match. An explicit enum variant is also reasonable when adding a production dispatch predicate. The single arm was sufficient to test the port. Do not silently choose 120a on 121. For packaging, build a native Linux AArch64 artifact in addition to the existing x86 Linux artifact and exercise it on the real device. No new math library is necessary.

**Toolchain detail.** The repository compiles a cubin per source. For a standalone executable this CUDA 13.0.88 installation also attempted generic code with `-arch=sm_121a`. The benchmark therefore uses `-gencode arch=compute_121a,code=sm_121a`. Keep the two commands distinct when reproducing the results.

## 4. Inside one target pass

Inkling reuses the middle of the network. A layer owns weights. A visit is one execution of a layer. Reusing the same parameters does not mean two visits have the same hidden state. Conflating these indices can reuse an attention cache from the wrong pass.

```text
24 physical layers, 48 visits

 layers 0..5    -> 6 visits
 layers 6..17   -> 12 visits x 3 passes
 layers 18..23  -> 6 visits

 expert weights
 0..19   NVFP4 -> 6 + 36 + 2 = 44 visits
 20..23  MXFP8 ->                4 visits
```

Verify the arithmetic in `cuda/src/config.rs:410–448`. The profiler independently counts 44 calls to NVFP4 W13 in each selected target graph. This is a useful check that you timed a whole forward pass.

At a visit, the runner mixes residuals, prepares projections for attention, updates the causal attention state, executes a routed feed-forward network and combines its contributions. Inkling also uses short convolutions and loop controllers. Attention consumes query, key and value projections. The key/value cache lets future tokens attend to already processed positions. Some layers use a sliding window and others retain global context. Short convolutions have a separate rolling history. Both forms of history matter when a speculative prefix is rejected.

- **Weights** live for the engine lifetime. In this path the hidden dimension H is 2,304, the expert intermediate dimension I is 1,152 and the router chooses eight of 128 experts per token.
- **SingleSlot** in `runner.rs:365` owns request-specific positions, recurrent state, graph handles and the communication buffer for a round.
- **Scratch** in `runner.rs:640` holds temporary activations, packed intermediates and partial outputs. Treat every existing alias as a lifetime constraint.
- **Graph replay** submits a captured sequence at stable device addresses. Write dynamic positions and IDs into the buffers the graph reads. Changing a local Rust variable after capture does not rewrite captured arguments.

### The speculative state machine

```text
CPU                         GPU
prompt IDs ---------------> prefill
anchor <------------------- first target prediction
                             propose from target taps
confidence <--------------- draft IDs + confidence
choose width
launch graph -------------> verify candidate rows
                             accept longest matching prefix
                             commit ShortConv and MTP taps
                             propose next candidates
synchronize <-------------- emitted IDs + next proposal
advance positions
notify streaming client
```

The first prediction already came from prefill. For a width of four, the target takes the anchor and three proposals as inputs. Suppose its first two predictions agree with proposals one and two, and its third disagrees. The round emits the two matching proposals and the target's third prediction. That last ID becomes the next anchor. The fourth row was conditioned on a wrong token and cannot influence the accepted continuation.

Read `runner.rs:2804–2894` for the verification and commit kernels, then `2997–3255` for the host loop. The first proposal has a separate timer. Later proposals execute inside the pipelined graph. The printed draft timing alone understates total drafting cost. The GPU commits device state, the CPU advances logical positions, and both must agree on the emitted length.

```text
expected[1] = 1
survival = 1
for each calibrated probability p[j]:
    survival *= p[j]
    expected[j+2] = expected[j+1] + survival
choose feasible w maximizing
    expected[w] / measured_round_ms[w]
```

This is the ordinary width choice in `pick_calibrated_verify_width`. Warm-up times graph replays at widths 1 through 8, 10, 12 and 16, interpolating gaps. A suffix lookup can extend a good continuation beyond the ordinary seven proposals. See `runner.rs:1579–1610,3085–3110,5757–5797`. `mtp.rs:97–118,546–621` builds a smaller draft vocabulary. Any change to the draft affects acceptance as well as time. Keep the target head separate when evaluating such a change.


## 5. Read a routed expert kernel

### The unit of work is an expert group

A mixture of experts layer uses a small router to choose feed-forward networks for each token. If two positions choose the same expert, both can use the same matrix tile. Reordering the computation by expert makes that possible. The output still has to land in the original token and routing slot.

Imagine two positions that choose experts 3 and 7, then 7 and 4. This illustration uses two routes for readability. The measured network uses eight.

```text
input order     route slot      grouped order
token A -> 3        0           expert 3 -> [0]
        -> 7        1           expert 4 -> [3]
token B -> 7        2           expert 7 -> [1,2]
        -> 4        3
                                  |
                       dst2src = [0,3,1,2]
                                  |
                write partials[original slot]
                                  |
                combine per token in slot order
```

The router has already chosen IDs and scores before the projection kernels run. `ink2_moe_prep_fused` builds the index and quantizes inputs. In `inkling2_moe_sm120.cu:3656–3722` it uses a count and prefix scan to assign expert ranges. For one input row it emits eight one-position groups directly. Otherwise it partitions each expert's range into chunks of at most eight. That eight is the token dimension of the matrix instruction.

Use P for routed pairs and G for descriptors. With M input rows, P equals 8M. If expert e has c[e] assignments, G equals the sum over experts of ceil(c[e]/8). In particular, G can vary while P remains fixed. A 64-pair round with only 16 expert groups is quite different from one with 64.

### The launch contract

Read the Rust `#[repr(C)]` declaration `Ink2MoeNvfp4Args` in `cuda/src/params.rs:219` next to the device struct in `cuda/cu/inkling2_common.cuh:180`. Rust passes a structure of device addresses and scalar parameters by value. A device address is meaningful in its CUDA context. The memory behind it must outlive the graph that dereferences it.

| Field or pointer | Meaning in the measured path |
|---|---|
| `tokens, hidden, inter` | M, H = 2304, I = 1152 as 32-bit integers |
| `top_k, n_experts` | 8 routes, 128 possible experts |
| `dst2src` | int32 mapping grouped positions to pair IDs |
| `expert_offsets` | int32 workspace including packed group descriptors |
| `weights` | float routing weights indexed by original pair |
| `w13, w2` | byte pointers to two packed FP4 codes per byte |
| `w13_scale, w2_scale` | one E4M3 scale byte per 16 weights |
| `x_q, x_scale, x_amax` | quantized inputs and scale metadata per token |
| `mid_bf16` | BF16 intermediate of shape [P, I] |
| `mid_q, mid_scale, mid_amax` | requantized intermediate per pair |
| `partials` | FP32 array [P, H] before combination |
| `_pad` | mode bits, including repacked weights (1) and 64-row tiles (8) |

The Rust field comment shows the prefix array length. The fast path also uses extra space reserved in `runner.rs:828` as `(n_exp + 1024) * 4` bytes. The descriptor area starts `n_experts + 16` **int32 elements** into `expert_offsets`. Word zero is G. Word 1 + b is an unsigned packed record. One off-by-one here can send a valid expert the wrong input without producing an invalid address.

```text
31         20 19         10 9           0
+------------+-------------+-------------+
| count      | start       | expert ID   |
+------------+-------------+-------------+

eid   = word & 1023
start = (word >> 10) & 1023
count = word >> 20

for j in 0 .. count exclusive:
    pair  = dst2src[start+j]
    token = pair / 8          # integer division
    rank  = pair % 8
```

### The data path

```text
input BF16 -> router / scale / pack
                   |
         W13 (gate and up)
                   |  capped SwiGLU, router weight
                   v
           intermediate BF16
                   |  abs max, scale and pack
                   v
               W2 (down)
                   |
        per-pair FP32 partials
                   |
        combine + short convolution
```

W13 has 2I output rows and H input columns. Gate and up values use alternating rows. A warp shuffle exchanges partner values before the capped activation. The Inkling branch incorporates the routing multiplier here. W2 has H rows and I columns. Reapplying the router weight at W2 would change the answer. The shared Qwen branch has different semantics, so preserve the model-specific flags.

The intermediate quantizer needs the maximum magnitude across the entire expert output for one pair. Its special case for I = 1152 uses 72 blocks of 16 values. Removing this kernel requires a real reduction across all contributors. Simply folding the quantization into each W13 tile yields a different scale.

### Work out the address of a weight

The repacker stores a 16 by 64 weight tile as 512 code bytes and 64 scale bytes. A warp has 32 lanes. Each lane reads a 16-byte `uint4` of codes. The scale tile contains 16 four-byte words. The relevant repacked indexing from `ink2_load_nvfp4_w_mma` is shown below. Offsets are relative to one expert.

```text
tile = (first_output_row / 16) * (K / 64) + k_step
lane = thread_index % 32
g    = lane / 4
t    = lane % 4
sf   = 8 * (lane & 1) + g

codes  = load_uint4(code_base + tile*512 + lane*16)
scales = load_u32(scale_base + tile*64 + sf*4)
```

`K` is H for W13 and I for W2. Thus we take 36 or 18 K steps. The instruction `m16n8k64` forms 16 output rows for up to eight token positions at each step. It accumulates into FP32 registers. The production W2 inner loop stages two 16-row fragments per warp through a three-stage shared-memory ring. While the warp consumes step k it can issue copies for k+2. The barriers protect consumers from early reuse of the ring.

A 128-thread block has four warps. At 32 rows per warp it covers 128 rows, hence 18 groups of rows for H = 2304. The smaller variant covers 64 rows and launches 36 groups. The normal grid reserves P columns because the CPU doesn't know G when capturing a graph. Blocks where the descriptor index exceeds the live count return early. Reading G back to launch an exact grid introduces a synchronization into every layer.

**Review points.** Use `runner.rs:4849–4994` for the dispatch, `inkling2_moe_sm120.cu:506–531` for repacked loads, `:1316` for quantization, `:4581` for W13 and `:4831` for W2. The default fast mode uses three launches. The persistent queue and last-block quantization options in the file are separate experiments. The trace confirms which symbols actually ran.

## 6. Decide what is worth optimizing

### A budget in bytes

Every 16 NVFP4 weights require eight bytes of codes and one scale byte. The two expert matrices contain 3HI weights. The calculation below counts the main payload, excluding metadata such as the outer scale, inputs, routing, output and cache traffic.

```text
W13 = 2 * 1152 * 2304 * 9/16 = 2,985,984 B
W2  =     2304 * 1152 * 9/16 = 1,492,992 B
one group                        4,478,976 B
eight groups                    35,831,808 B
44 visits                    1,576,599,552 B
```

At the measured streaming rate of 235.77 GB/s, reading those eight groups once would take about 152 microseconds per layer. The three production kernels took 170.45 microseconds in the isolated experiment. Even making them as fast as the read control leaves only about 18.5 microseconds per visit, or 0.81 ms across 44 visits. This comparison is a planning estimate. The control is a separate workload, cache hits can change the cost, and profiler counters were not used to count physical DRAM bytes.

A large dense GEMM benchmark answers a different question. Even ignoring activation traffic, one row needs two arithmetic operations per 9/16 byte of weights, about 3.56 operations per byte. Sharing those weights across eight useful positions raises that number to 28.44. At the streaming rate these correspond to roughly 0.84 and 6.71 trillion useful arithmetic operations per second. Padded matrix lanes can execute instructions without producing useful outputs. A reported peak of hundreds of TFLOPS does not predict this decode latency.

### What Nsight Systems measured

We grouped device kernels by the host call that launched their CUDA graph. A graph qualifies as a target pass when it has 44 NVFP4 W13 kernels. The final 127 plain graphs follow the first token produced by prefill. The separate traced speculative run reported 27 pipeline rounds. We selected those with draft nodes and excluded the final plain step. Warm-up and packing kernels would otherwise distort the result.

| Kernel or family | Plain ms/graph | DSpark ms/graph |
|---|---:|---:|
| NVFP4 W13 | 5.023 | 19.531 |
| NVFP4 W2 | 2.576 | 9.663 |
| `ink2_rows_gemm_nt128_1` | 6.026 | 8.091 |
| MXFP8 W13 and W2 | 1.262 | 5.270 |
| Fused MoE prep | 0.871 | 1.163 |
| Split-K attention | 0.786 | 1.265 |
| First kernel start to final end | 20.888 | 51.705 |

The two NVFP4 projections account for **35.43%** of summed kernel duration in plain graphs and **55.63%** in pipeline graphs. Programmatic dependent launch (PDL) allows eligible kernels to overlap. The sum of node durations can exceed elapsed time. The last row is a span, not a sum. Instrumentation changed timing and width selection, so do not divide the unprofiled token count by the profiled time.

One technical surprise matters for future experiments. The source heading mentions roughly 64 registers and 9.2 KiB of shared memory. The measured W13 node used 90 registers per thread and 13,824 bytes of static shared memory. W2 used 64 registers and the same 13,824 bytes. The two shared arrays account for 12,288 code bytes and 1,536 scale bytes. The shared-memory limit alone permits at most seven such blocks per SM. Measure the compiled kernel before making an occupancy argument.

### Eight variants and a whole-model check

Each table cell is the median time in microseconds for W13, intermediate quantization and W2. We used deterministic synthetic codes and uniform, finite scales. The first row is one new token. The other rows hold eight tokens and 64 routed pairs fixed while changing expert sharing.

| Groups | Stock | Reorder blocks | Direct loads | 64 rows |
|---:|---:|---:|---:|---:|
| 8 | 170.45 | 170.69 | 175.04 | 170.95 |
| 16 | 334.72 | 335.40 | 339.45 | 332.98 |
| 32 | 648.67 | 648.93 | 654.70 | 641.68 |
| 64 | 1272.10 | 1276.10 | 1280.54 | 1266.52 |

Variant ID bits in `07-results.txt` select grid exchange (1), direct register loads with constant K and three-way unrolling (2), and the existing 64-row mode (4). The file includes all combinations. The test rotates through 128 experts and alternates the sweep order. The equality check covers the final FP32 partials on the first bank of each shape. The inputs are deliberately synthetic, so it is important to do the next test.

In one instrumented runner binary we toggled only the tile mode. A means stock, B means 64 rows. A-B-B-A gave **50.25, 49.64, 50.54, 49.81 tok/s** for plain tg128. Means were 50.03 and 50.09. The 0.06 difference is smaller than the variation within either pair. This was a screening experiment, not evidence for enabling the option. The isolated 32-group improvement also does not establish a speculative speedup.

The useful result is the fourfold range between 16 and 64 groups for the same number of routed pairs. It tells us where to look next. It does **not** license changing the router to select fewer or different experts. Doing that changes the model.


## 7. A new kernel, and why we kept it in the lab

We tried to reduce the number of W2 weight reads. With 12 positions selecting the same expert, the existing builder emits an eight-position descriptor followed by a four-position descriptor. Both use the same matrix. Could one warp load a fragment once and consume it twice?

```text
            one expert, one K step
                  W2 tile
                     |
            load one fragment
               /           \
  positions 0..7         positions 8..11
     MMA into d0          MMA into d1
         |                     |
   scatter by pid        scatter by pid
```

The runnable prototype is [16-pair.cu](../scripts/16-pair.cu). The code uses the existing `ink2_load_nvfp4_w_mma` and `ink2_mma_nvfp4_m16n8k64` helpers. The only new idea is retaining the A fragment across two B fragments. Each half keeps its own accumulators. Grouping does not change the order of K contributions to any output.

```text
one warp owns 16 consecutive output rows
decode the two descriptors for one expert
for k_step in 0 .. 18 exclusive:
    load packed W2 fragment and scale
    for half in [first, second]:
        gather activation and scale via dst2src
        supply zero for inactive positions
        MMA into this half's accumulator
for each valid pair, in both halves:
    reproduce stock rounding and outer scale
    scatter into partials[pair, row]
```

Every test position used the same eight experts. We compared all output bytes, for all 16 rotating banks, against the production kernel. With 16 positions the medians were **59.1515 µs stock and 59.343 µs paired**. At 9 and 12 positions the new kernel was also slower. The stress experiment changes tile geometry and staging as well as reuse. One plausible reason for the tie is that the existing neighboring blocks can share weight lines in L2. We have no counter measurement proving that.

We then measured whether the opportunity existed in the model. [18-routing.py](../scripts/18-routing.py) inserts a diagnostic in a disposable clone. One thread per W2 launch counts consecutive records with the same expert ID. On one binary-search generation we observed **71,104 pairs, 34,007 descriptors and 224 second descriptors**. At most 0.659% of those logical W2 scans were redundant by this definition. The potential saving is even smaller as a fraction of total decode time. This bound applies to this trace. A heavily batched server would need a fresh census.

**Decision.** Leave the prototype in the ticket. Its test launcher assumes adjacent pairs for every expert. A real implementation must work on mixed singleton and paired groups. In that design, the first descriptor would own both when the next ID matches, and a descriptor whose previous ID matches would exit. The existing grid and descriptor order can serve that case for at most 16 positions. All participating lanes must execute the matrix instruction, including those holding zero inputs. Preserve the production PDL wait before reading dynamic descriptors, completion protocol and short-convolution handoff. The standalone experiment uses ordinary ordered launches and makes no graph-safety claim.

## 8. What to copy from prior work

### Lessons from this repository

- [1a09a7c](https://github.com/lunaroute/lunatic-local/commit/1a09a7c) moved work into captured graphs, factored recurrent draft computation and restricted the draft vocabulary. The project eliminated cuBLAS from this path. The engineering unit became a full verify, commit and draft round.
- [3637920](https://github.com/lunaroute/lunatic-local/commit/3637920) shows a second strategy, moving fewer bytes. The Q6KP vocabulary path screens candidates using high bits and exactly rescores survivors. That idea depends on the format and the validity of the bound. It is not directly applicable to the FP8 head measured here.
- [b59fe64](https://github.com/lunaroute/lunatic-local/commit/b59fe64) fixed staging lifetimes and dependent-launch pairing. Treat synchronization and scratch lifetimes as part of a kernel's contract.
- The file `docs/superpowers/specs/2026-12-07-inkling2-sm120-phase5-9-architecture-and-benchmarks.md` records rejected optimizations. On a 5090, folding intermediate quantization into the last W13 block made a round slower by 0.34 ms. The lesson for this machine is to compare the entire chain after a fusion.

### Published Spark speeds

The closest comparison uses [sxuff's three prompts and timing definition](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py). Our client reads the same prompt data, requests low reasoning effort and records all nine 160-token streams. We used 32K capacity instead of the project's 262K service. The engines have different chat templates, numerical paths and potentially different continuations. The public rates below are reported by their authors. We ran only lunatic-local on bling.local.

| System and drafter | Single-stream tok/s | Workload |
|---|---:|---|
| lunatic-local release + DSpark | 68.76 | Matched prompt set, median |
| [vLLM stock DSpark](https://github.com/sxuff/inkling-2-mini-spark) | 60.5 | Same protocol |
| [vLLM INT8 DSpark](https://github.com/sxuff/inkling-2-mini-spark) | 66.69 | Same protocol |
| [vLLM DFlash2](https://github.com/sxuff/inkling-2-mini-spark) | 83.34 | Same protocol |
| [TensorFold DSpark / DFlash2](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark) | 68.2 / 105.5 | Mean over eight prompt types |
| [MiaAI TensorFold DFlash2](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold) | 72.5 | Sampled prose, modified checkpoint |

The 99.27 tok/s release CLI result belongs to the short binary-search fixture. Comparing it directly to an eight-category mean would be misleading. On the closer comparison, the difference between our 68.76 and 83.34 is 14.58 tok/s. Reaching 83.34 at the same output count would require approximately 17.5% less elapsed time. If the round cost stayed constant, useful output per round would instead have to grow by about 21.2%. These are alternative budgets, not a forecast.

What can we learn from the other projects?

1. [sxuff's kernel lab](https://github.com/sxuff/inkling-2-mini-spark) reports reducing a 201024 × 2304 **draft** projection for seven or eight rows from 3,613 to 1,780 µs with INT8. Our default draft already uses FP8 and a shortlist of 28,672 fixed plus 4,096 dynamic entries. Timing the entire unshortlisted BF16 matrix would exaggerate our available savings.
2. [TensorFold's implementation](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold) calibrates verification widths and uses a hot vocabulary for DFlash2. It reports 5,818 tok/s at 4K prefill in its four-arm comparison. Our 3,385.77 synthetic pp4096 measurement uses a different harness. This identifies prefill as an independent research topic.
3. A [community CUTLASS study on NVIDIA's developer forum](https://forums.developer.nvidia.com/t/sm121-cutlass-kernel-optimization-results-nvfp4-356-tflops-moe-grouped-gemm-on-dgx-spark/359960) reports 356 TFLOPS for dense NVFP4, with much smaller grouped results. Use its tile and shared-memory accounting when investigating prefill. Our short-row traffic calculation explains why that dense number is a poor target here.

## 9. Implementation order for the next engineer

### First change — make the port testable

Use [00-build.sh](../scripts/00-build.sh) and its companion patch in an isolated checkout. Review the exact table selection in `runtime.rs`. For a product patch, add a unit check that `Sm::from_cc((12,1))` reports 121, returns `sm_121a` and selects a nonempty table when embedded. Keep the current two targets for existing packages. An explicit native build is simpler than making every user compile every architecture.

The smoke suite asserts that the first target is 120a and that an 86 table exists. A single-target build therefore has three packaging failures. For integration, [21-validate.sh](../scripts/21-validate.sh) supplies `sm_120a,sm_86,sm_121a` in that order. All 32 selected tests passed on the Spark. A future single-target CI job should test the common exported symbols against its actual table and keep the default packaging assertions in the default build job.

### Second change — locate the first numerical disagreement

The first shared token of the TLS fixture is a useful boundary. The second prediction is made before a long chain of speculative rollbacks can accumulate. First establish equal prompt token IDs and first prediction. Then distinguish target-row arithmetic from committing the wrong ID. Start in the real `--verify-parity` path. Its success exit currently means it ran the comparison, even with differences.

```text
render identical fixture and save its token IDs
reset and prefill each runner
assert equal anchor and position
at the first divergent step:
    record width, anchor and proposed token IDs
    record target argmax IDs before acceptance
    record emitted count, accepted IDs and positions
    replay the shared prefix using plain decode
    compare the prediction for the same input row
```

Use the actual greedy path first. `step_logits` at `runner.rs:2603` is useful for inspecting a margin, but full-logit mode can choose a different projection kernel. If target predictions differ, compare the first position at the input and output of each `run_layer_gpu` visit, then narrow to attention, routing, intermediate quantization or the head. If predictions agree, inspect `ink2_spec_accept_advance` at `inkling2_mtp.cu:5425`, the ShortConv commit and the host offset arithmetic. Capture a small failing fixture before changing the code. Separate diagnostic buffers from graph-owned scratch and read them after a stream synchronization.

**Acceptance.** For a change advertised as exact, require equal IDs, equal committed sequence length and equal continuation after partial rejection and reset on every affected fixture. Preserve the failing baseline as evidence. A close average logit or a passing toy model cannot certify this property. Test the repository's truncation, invalid token, near-capacity, ring-wrap, graph reuse and early-stop cases. For new CUDA memory accesses, run Compute Sanitizer memcheck and racecheck on the reduced reproducer. Those sanitizer runs are future work.

### Third change — spend fewer milliseconds per accepted token

The next optimization experiment should start in `SpecCalibration` and `pick_calibrated_verify_width`. The existing policy gets width costs from startup inputs; the actual expert mix changes with the prompt. On release the code case needed 61 rounds for 159 streamed intervals, versus 49 for math. An equally fast kernel can deliver very different user-visible rates.

Reuse the existing width cost array. Collect elapsed time from the already synchronized graph run and the number actually emitted, by width and prompt category. Start with an offline comparison between startup costs and the observed mean for that width. For unseen widths retain the existing estimates. A trace cannot reveal acceptance for proposals that were never checked, so validate each candidate policy by rerunning the same prompts. Keep the diagnostic routing probe out of the timed path. Do not add a per-layer device readback.

```text
for each completed round:
    time_by_width[w] += graph_elapsed
    calls[w] += 1
    emitted_by_width[w] += emitted

for each observed w:
    measured_cost[w] = time_by_width[w] / calls[w]
    realized_rate[w] = emitted_by_width[w] / time_by_width[w]
```

The realized rate diagnoses bad choices. It should not directly replace the conditional confidence model since easy rounds tend to get wider proposals. Compare A-B-B-A on matched inputs. Report medians, individual samples, TTFT, accepted and drafted IDs, actual emitted count, context depth and output identity. If ordering reverses the result or output changes, withhold a speedup claim. A new drafter is a larger alternative. Only evaluate it once the target's own behavior can be audited. The existing Qwen4 DFlash2 path uses different model state and cannot be switched on for Inkling with a flag.

### Later

- **Long-context attention** needs a separate depth sweep because this work measured short inputs.
- **Multi-slot serving** needs a fresh routing census and latency distribution under real concurrency.
- **Prefill and other models** use different kernel families and need independent profiles.
- **Packaging and release automation** belong in a product patch once the parity decision is explicit.

### Quick reproduction

Follow E01 in the logbook to prepare the scratch directory. From that directory in tmux, on a clean checkout, run the following commands in order. The first applies the patch. The release script can take substantially longer than the dev build.

```bash
bash 00-build.sh
bash 22-release.sh
bash 25-plain-http.sh
bash 21-validate.sh
```

Use the logbook’s separate CUDA source setup before `bash 07-bench.sh` and `bash 17-pair.sh`. The second script includes the repository’s existing device helpers. For the chronological chain of experimental edits, follow E08–E12 in a separate scratch checkout. They intentionally modify the clone.

### First-day checklist

- [ ] Read the [experiment logbook](../reference/02-experiment-logbook-and-numerical-results.md) and verify the model hashes before comparing runs.
- [ ] Reproduce E02 and E03, then E07. Save the first mismatch even when the harness exits zero.
- [ ] Explain why eight routed pairs cost 35,831,808 payload bytes in an NVFP4 layer.
- [ ] Run E05 and identify the exact code that maps a descriptor to a token.
- [ ] Before proposing a new kernel, name which bytes or launches it eliminates and check how often that condition occurs.
