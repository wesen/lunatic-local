---
Title: From CTK to GPU code for Qwen4 inference
Ticket: DC-024
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_mtp.cu
      Note: Existing programmed sampler
    - Path: repo://crates/cuda/src/mode_graphs.rs
      Note: Graph keys and retirement
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Sampling call sites and graph capture
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Module ownership and launch API
    - Path: repo://crates/inference-programs/src/catalog.rs
      Note: Resident program identity and pinned sessions
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Independent admission checks and sample plan
    - Path: repo://tools/decoding-compiler/inference.mjs
      Note: Typed handler parsing and specialization
ExternalSources: []
Summary: "How to lower a bounded per-logit expression through CTK, compile it with NVRTC and bind it to Qwen4 CUDA execution."
LastUpdated: 2026-12-20T15:44:59.209938405-05:00
WhatFor: "Implement and qualify the first GPU-resident inference program with a reproducible DGX Spark experiment."
WhenToUse: "Start with the worked example and the standalone probe before modifying the engine."
---

# From CTK to GPU code for Qwen4 inference

**DC-024 · Implementation guide · 20 December 2026**

A language model produces one score, called a *logit*, for each possible next token. A greedy decoder selects the eligible token with the highest score. A sampling decoder turns the scores into probabilities and draws a token. Its temperature setting controls how strongly score differences influence the result. In this engine, a temperature of zero requests greedy selection. Suppose an operator wants to halve every score and then limit it to the interval from −2 to 2. A score of 3 becomes 1.5. A score of 10 becomes 2. The operator wants to edit this rule in the inference workbench, publish a mode and try it in chat without rebuilding the server.

Today a program can add a bias to a known token, forbid a token or adjust sampling parameters. It cannot inspect a newly computed score. Those scores exist in GPU memory. Copying all of them to the CPU for a hook would add a transfer and a synchronization point to each draw. The proposed compiler keeps the scores on the GPU and turns the rule into a kernel, a function that the GPU executes in parallel.

This guide specifies the **first GPU backend for the Compiler Toolkit (CTK)** in this engine. CTK represents a program as a set of operations, called an intermediate representation or IR. A lowering translates these operations into a more concrete form. We will lower a score expression to a small list of typed device operations. The server will verify the list, generate CUDA C++, compile it for the installed GPU and retain the resulting function with the execution graphs that use it.

**Engineering status.** The production engine described here is [lunatic-local at 476d622](https://github.com/wesen/lunatic-local/tree/476d622a5e399d61cb0d2d351315c650e4de4f38). Its [CTK submodule](https://github.com/go-go-golems/compiler-toolkit/tree/77ed3c7d9e241c78129c1a7efa9f8ce2c9ae08b4) is pinned at `77ed3c7`. The ticket includes a working, isolated CTK and NVIDIA GB10 experiment. The new source syntax, Rust integration and inference behavior below are proposed work. You can run the experiment before implementing any of them.

## 1. The first program and its contract

A *program* supplies handlers that run at specified inference operations. A *mode* names a composition of programs. A handler receives only the data defined by its hook. This distinction lets a single mode select a speculation policy, collect metrics and change the target probability distribution without exposing model memory to source code.

Here is the proposed addition to the typed `.inference` language.

```text
program BoundScores {
  param factor: f32 = 0.5
  on transform_logit(s) {
    return clamp(s.value * factor, -2.0, 2.0)
  }
}

mode Half {
  use BoundScores(factor = 0.5)
  output text stream
}

mode Quarter {
  use BoundScores(factor = 0.25)
  output text stream
}
```

Call Half **A** and Quarter **B** in the experiments. The model's final projection, called the language model head, produces a rectangular array of 32-bit floating-point (FP32) scores. Each row is one prediction and each column is a token ID. The hook reads one element and writes one replacement to the same address. The operation is pure. No other element, past request, memory address, random number, event queue or state cell is visible. The server selects the memory and launch dimensions.

With Half active, consider a row of four scores and a separate `before_sample` program that biases token 0 by +1 and masks token 2. A mask excludes a token from selection.

```text
token ID                    0      1      2      3
raw score                 -6      1      3      8
multiply by 0.5           -3      0.5    1.5    4
clamp to [-2, 2]          -2      0.5    1.5    2
apply sparse edits        -1      0.5   -inf    2
greedy choice                                    3
```

The final choice is token 3 because its eligible score is highest. If a grammar also forbids token 3, the remaining winner is token 1. Applying the clamp after masking could turn negative infinity back into −2 and make a forbidden token eligible. This observation fixes the order of the two operations. The example is an arithmetic exercise, separate from the measured GPU fixture below.

### Supported inputs

- **Engine.** Start with the native Qwen4 Hugging Face CUDA runner, one GB10, one inference slot, text generation and the existing contiguous FP32 target score buffer. Cover the first draw, ordinary decoding and the target side of DFlash2 verification. DFlash2 is a speculative decoder that proposes multiple tokens and checks them with the target model.
- **Entry.** Use the existing authenticated inference API. An operator can submit a definition through registration or an inline composition. A client can select a permitted published mode. The new hook has one active owner per composed session. It can coexist with the existing `before_sample` transform and observers. Tests that also supply a grammar exercise the kernel directly. The public mode API does not currently combine a decoding profile with a catalog mode.
- **Program.** Accept a nonempty sequence of scalar multiplies and clamps applied to one input. Constants are finite binary32 values after specialization. A multiplier has magnitude at most one, so multiplication of a finite input cannot overflow. Each lower bound is at most its upper bound. Input scores for this contract are finite. Any additional score edits must keep the row within the existing sampler's numerical domain. Existing masks are applied downstream.
- **Cost.** Use the existing 65,536-byte artifact and 256-instruction aggregate limits in `crates/inference-programs/src/lib.rs`. Each multiply or clamp consumes one instruction. One thread processes one element in a single straight-line pass. A mode may already contain up to 16 programs, but only one can supply this pass.

This is a semantic edit. Even a monotone clamp can tie previously distinct scores. It can change the sampled text, the accepted length of a speculative block and the amount of work the model performs. The objective is to run a checked user-defined transformation on the GPU and quantify its cost. Faster generation is a separate empirical question.

## 2. Follow one request in the current engine

### Two host compilation paths

Start in `tools/decoding-compiler/`. There are two existing uses of CTK that are easy to confuse.

1. **Static verification policy.** In `compile.mjs:47–54`, `tk.lower` maps a decision tree to Rust expressions. The generated file is `crates/cuda/src/host/generated.rs`. In `host.rs`, `DflashRound::choose` can select that compiled policy. Its result is a requested verification width. Rust still chooses which GPU work to submit.
2. **Resident programs.** In `inference.mjs`, `parseHandler` reads the typed program and `specialize` binds the selected parameter values. `programs.mjs:169–176` builds a CTK module, checks single static assignment (SSA) and evaluates the module to emit instructions. SSA means a particular intermediate value has one definition. The Rust server receives JSON and independently checks those instructions. `Program::run` uses CPU registers represented as f64 values.

The two paths coexist with a separate build of CUDA kernels. `crates/cuda/build.rs:66–89` invokes `nvcc -cubin` to compile engine-owned CUDA files. A *cubin* is a binary module containing machine code for a particular GPU architecture. Changing today's hook program does not rebuild these files.

### From a mode to a pinned request

Run the current example from the repository root with the compiler submodule initialized and Node dependencies installed in `tools/decoding-compiler`. See `tools/decoding-compiler/PROGRAMS.md` for setup. Node v24.18.0 was used here.

```sh
cd tools/decoding-compiler
node inference.mjs programs/code.inference
node inference.test.mjs
```

Find `CodeSampler` in that output. It sets top-k to 16 and top-p to 0.95. Top-k restricts the number of candidates. Top-p retains a high-probability prefix using a cumulative probability threshold. The JSON prints 0.949999988079071 because the constant is rounded to FP32. Both parameters describe a whole prediction row. The program never receives the scores in that row.

An operator registers this definition and publishes a mode. `Catalog::publish` records exact program revisions. At admission, `Catalog::bind` resolves the caller's selection, checks it against other attached programs, creates per-request instances and returns a `Request` and an `Output`. Instances share immutable instruction arrays while owning separate counters and event queues. A *pin* is the retained reference to the chosen revision. Publishing another version while a job waits in the queue does not change that job's instructions.

```text
authoring machine                  server
-----------------                  ------
.inference source
    | parse, specialize
    v
CTK -> JSON definition  ------->  Registry::compile
                                      | verify
                                      v
                                   program revision
                                      | publish
                                      v
                                  mode revision
                                      | bind at admission
                                      v
                                 Request + Output
                                      | queued job
                                      v
                                  Session::begin
```

Inspect `crates/serve/src/http/inference.rs:129–158,220–227,298–322` and `crates/inference-programs/src/catalog.rs:243–374`. The inference worker obtains the already bound session. The HTTP server owns authorization and streaming. The worker owns the CUDA context, the model and its scratch buffers. A request can be admitted before it is the worker's turn to run it.

### How the existing sampler consumes a program

The programmed path in `crates/cuda/src/qwen4_runner.rs` already materializes those scores as FP32 values. Trace three functions in order.

- `prepare_sample_rows` at lines 2284–2310 asks `Session::sample_plan` for each prospective row. The plan holds temperature, top-p, min-p, top-k, a probability-squaring flag and ordered sparse edits. The runner packs plans into host memory visible to the GPU, prepares optional grammar bitsets and derives seeds from the logical output index. Speculative rows can be discarded.
- `launch_sampled_head` at lines 2328–2361 runs `gemm_f32`, the matrix multiplication producing the scores. It then passes `Ink2VocabRedArgs` by value to a named kernel. `q4_program_sample` selects the programmed version.
- `crates/cuda/cu/inkling2_mtp.cu:5544–5625,5797–5802` implements `sample_rows_f32<true>`. It skips unreachable grammar rows, applies edits and the grammar mask, then ranks and samples. `check_sample_rows` reads the error flags at the existing completion boundary.

The device already performs the expensive ranking. Rewriting the full sampler to get at its inputs would duplicate filtering, tie handling, random draws and grammar behavior. The existing FP32 array is the smallest useful place to insert our function.

### Why begin with scores

DC-010 measured delays before warmed verification graphs on this hardware. Among 244 measured graph intervals its profiler charged about 5.301 ms of delay across 6,361.072 ms of post-first-token work. The largest individual prompt's estimated gain ceiling was 0.099%. See the [recorded reduction](https://github.com/wesen/lunatic-local/blob/476d622a5e399d61cb0d2d351315c650e4de4f38/ttmp/2026/12/19/DC-010--compiling-bounded-continuations-for-the-gpu/scripts/results.txt). That workload gives little reason to move width selection onto the device just to reduce dispatch gaps.

For a single permanent clamp, a handwritten CUDA kernel would be simpler. The research question is whether a changing sequence of checked operations can become resident code while the server keeps running. A per-score expression answers that question and consumes values the host API does not expose. A GPU bytecode interpreter could also express it, but would decode the instruction sequence for each score. This experiment specializes the sequence once and measures what that choice costs.

## 3. Run the experiment before editing the engine

The ticket's `scripts/` directory contains an executable example of the proposed compiler boundary. The first file constructs CTK nodes directly. It does not require the proposed parser. The second is a short Python driver that uses the NVIDIA libraries through `ctypes`, a Python interface to native functions. It stands in for the future Rust emitter and launcher. The only inputs are the fixed examples in the ticket.

From the repository root, enter the ticket directory on the authoring machine. The first Node invocation lists the device operations. The next prints the complete probe for inspection. The final command needs authorized SSH access to the GB10 machine. The remote host needs Python 3.10 or later, `libnvrtc.so.13` and the NVIDIA driver.

```sh
cd ttmp/2026/12/20
cd DC-024--compile-inference-programs-to-cuda-with-ctk
node scripts/01-lower.mjs
node scripts/01-lower.mjs --probe
node scripts/01-lower.mjs --probe | ssh bling 'python3 -'
```

The final command streams the fixed test to a Python process on the Spark. It uses its own CUDA stream and allocation. No model weights, serving credentials or running server are needed. Use only reviewed ticket code with this command. The production system will never take executable text from a client.

### What the experiment actually measured

The device was an NVIDIA GB10 with compute capability 12.1, driver 580.178.04 and NVRTC 13.0. The NVIDIA Runtime Compilation library (NVRTC) compiles CUDA C++ in memory. The probe requested the real GPU architecture `sm_121`, used C++17 and disabled flushing subnormal numbers to zero.

CUDA groups threads into blocks and organizes blocks in a grid. Each thread in this kernel processes one array element. For each launch the driver restored the same pair of rows. Each row held 257 scores. The block dimension of 256 matches the engine's sampled head and gives a concrete boundary test. Two rows of 257 elements require three blocks, with only two valid lanes in the final block. A guard word immediately after the rows detects a write at the first invalid index. This layout tests the tail condition and the second row. It does not establish the optimal block size.

| Launch | Factor | Compile | Load and lookup | Scores matched |
|---|---:|---:|---:|---:|
| A | 0.5 | 60.379 ms | 77 µs | 514 / 514 |
| B | 0.25 | 18.479 ms | 81 µs | 514 / 514 |
| A again | 0.5 | reused | reused | 514 / 514 |

The Python driver's raw output in [03-spark.jsonl](../scripts/03-spark.jsonl) includes one header and three launch records. For an input of 3, A returned 1.5, B returned 0.75 and the repeated A returned 1.5. Each array matched an independent expected calculation byte for byte, including the signed zeros in the fixture. Both cubins were 5,608 bytes and exported `map_logit`. Neither file size nor symbol name identifies the program.

Compile time covers program creation, compilation, extraction and destruction. The next interval covers module load and symbol lookup. Python keyed a process-local dictionary by the exact generated source bytes. The last launch used the existing function. The test did not record GPU execution duration or time to first token. One observation per compilation cannot explain the difference between A and B. A warmed CUDA graph, the live service, model output and concurrent request behavior remain untested by this probe.

## 4. Implement the compiler boundary

### Source language and lowering

The proposed operation is a chain on one scalar. Use the existing `Cursor` in `tools/decoding-compiler/source.mjs`, including its original source locations and signed number parser. Add a branch in `parseHandler` for `transform_logit` and include it in the `transforms` set so that mode composition checks its ownership. Reuse existing `param` declarations, mode binding and `checked` conversion to FP32. The normal scalar handler continues to call `compileHandler`.

The following grammar describes the new expression inside the existing handler syntax. `s` is the actual event binding chosen by the author. `k`, `lo` and `hi` each denote a signed number literal or the name of a bound f32 parameter.

```text
body    := "{" "return" expr [";"] "}"
expr    := atom { "*" k }
atom    := s "." "value"
         | "(" expr ")"
         | "clamp" "(" expr "," lo "," hi ")"
```

Multiplications associate from the left. The expression must contain at least one operation beyond the input read. A factor of 1 is a valid identity fixture. Reuse the parser's deferred builders. They save the expression until the mode supplies all parameter values. Count operations during parsing. Bound nesting as well as output by the existing instruction budget, charging parentheses against parse depth to avoid unbounded recursion. In `specialize`, invoke the new lowerer for this handler after resolving the parameter map. Preserve the existing total budget across a multi-handler definition.

In CTK, a source operation receives previously constructed inputs. A target operation describes what to do to a single accumulator. The structure of the source expression fixes the order. It needs neither the host machine's jump targets nor user-allocated registers.

```text
source expression             lowered instruction sequence

s.value           ---> score  x = input        (implicit)
       |                      |
       v                      v
scale by factor   --------->  mul_bits(0x3f000000)
       |                      |
       v                      v
clip to [-2, 2]   --------->  clamp_bits(0xc0000000,
       |                                0x40000000)
       v                      |
return            --------->  store x          (implicit)
```

The real example is [01-lower.mjs](../scripts/01-lower.mjs). Its `point` and `ops` IRs use the standard control-flow and SSA fragments. `tk.lower` maps a source value, the target builder and already lowered arguments to a target value. `Lowering.run` returns a new module. `module.run` evaluates that module to produce data. These are two different calls. Read `tools/compiler-toolkit/packages/toolkit/src/lower.ts:31–83` and `src/std/passes.ts` inside the same package.

```text
# Pseudocode for one specialized handler
source = build_score_module(body, bound_parameters)
source.apply(tk.std.verifySSA)
device = lower.run(source)
device.apply(tk.std.verifySSA)
ops = device.run("map", [])
return file_for("transform_logit", ops, source_lines)
```

Keep the source location of each operation as an attribute through the mapping. The experimental lowerer omits positions because it constructs fixed nodes. The implementation should preserve them so that a failed bound check can identify the responsible expression. SSA checking establishes definition and use order. It cannot validate a client-supplied JSON file on the server.

### Wire format and independent validation

Use the existing version-1 handler and version-2 bundle envelopes. Add `MulBits(u32)` and `ClampBits(u32, u32)` to the Rust `Op` enum with its existing snake-case serialization. The JSON for the example's first handler would be as follows.

```json
{
  "version": 1,
  "hook": "transform_logit",
  "shadow": false,
  "code": [
    {"line": 4, "op": {"mul_bits": 1056964608}},
    {"line": 4, "op": {
      "clamp_bits": [3221225472, 1073741824]
    }}
  ]
}
```

The integers carry binary32 bit patterns. For example, 1056964608 is `0x3f000000`, which represents 0.5. They are never numeric multipliers in integer arithmetic. A decimal format would be more readable but can erase the sign of zero in JavaScript serialization. Store the bits once and use them in both the emitted literal and the cache key. The existing specialization cache uses `JSON.stringify([...args])` in `inference.mjs`. Key affected f32 bindings by their bits there too, before distinct bindings can be merged.

Treat JSON as untrusted even when the operator used the official compiler. In `crates/inference-programs/src/lib.rs`, keep `Registry::compile`, `decode` and the existing aggregate budget. Extend `crates/inference-programs/schema.json` with the field `value` and report the handler as a semantic edit in `File::contract`. Because the input load is implicit, include `value` explicitly when reporting field reads.

1. In `File::check`, validate the handler version, hook, nonempty bounded length and absence of shadowing or an activation descriptor. Pass this hook's body to a device-operation check before the scalar register analysis.
2. Decode every integer with `f32::from_bits`. Check finiteness, the multiplier bound and ordered clamp bounds. Admit only the two device operations in this hook. Keep these operations out of all ordinary handlers. In particular, no jump, state store, pointer, event, source text or compiler option belongs to the device program.
3. Build one immutable `LogitMap` with ordered validated operations. Expose a read-only view through `Session::logit_map()`. Share the checked representation in `Program::instance`. The scalar dispatcher should never call `Program::run` for this map. Update exhaustive matches that consume `Op` and guard generic observation from dispatching a device handler.
4. Add the hook to `Program::compatible` in `catalog.rs`. Check conflicts at publication and binding just as for the other exclusive transforms. Keep this initial hook in the inference catalog. The process-wide `Registry::attach` path lacks the same per-mode deployment boundary and should decline this handler. Profile samplers continue to require their existing `before_sample` form.

For example, a handcrafted file might supply `2139095040` as a multiplier bit pattern. That decodes to positive infinity. The Rust map check should report `line 4: multiplier must be finite with magnitude at most one`. At the parser, an attempted `emit` in this hook should report `expected return of a logit expression`. The compiler can run on a different machine from the service. Both checks are needed.

### Why keep CUDA generation on the server

Sending the generated CUDA text from Node would shorten the prototype. It would also let the sender choose pointers, loops, headers and launch behavior outside the language. Send only the checked-format operations. Keep the kernel entry name, memory layout, indexing, instructions and compiler options under engine control.

The proposed Rust emitter iterates over the ordered map. It prints validated integers as fixed-width hexadecimal bit patterns inside `__uint_as_float`. It never inserts a source identifier, file path, string, stream event or parameter name into CUDA. Include a generated-line to source-line map for diagnostics. Two fixed statement templates suffice.

```text
# Pseudocode for the complete per-element calculation
x = scores[i]
for operation in checked_operations:      # during codegen
    mul_bits(k)       => emit x = __fmul_rn(x, float(k))
    clamp_bits(l, h)  => emit x = x < l ? l : (x > h ? h : x)
emit scores[i] = x
```

Here `float(k)` means bit reinterpretation, and `l` and `h` stand for reinterpreted floats. The loop runs in the emitter. The resulting function contains straight-line arithmetic. Use explicit round-to-nearest multiplication, retain subnormal values and preserve the input bit pattern on equality in the clamp. Avoid algebraic folding across rounding points. Here is the CUDA code generated for Half inside the bounds-checked wrapper. The snippet uses local names for the two bounds to make the arithmetic visible. [02-spark.py](../scripts/02-spark.py) emits the same literals directly.

```cpp
float x = a.scores[i];
x = __fmul_rn(x, __uint_as_float(0x3f000000u));
float low = __uint_as_float(0xc0000000u);
float high = __uint_as_float(0x40000000u);
x = x < low ? low : (x > high ? high : x);
a.scores[i] = x;
```

This is where the IR first becomes CUDA source. NVRTC translates the source into GPU machine code in the next step.

## 5. Turn the checked map into a CUDA function

### Build dependencies and runtime preparation

Keep the current offline build for all model kernels. In `crates/cuda/Cargo.toml`, add `"cudarc/nvrtc"` to the existing `cuda` feature alongside `"dep:cudarc"`. The workspace already selects dynamic loading, CUDA 13.0 bindings and the driver. Gate the new module in `crates/cuda/src/lib.rs` as the runner is gated. Keep IR validation independent of CUDA so that the compiler and catalog tests can run on a CPU machine.

A local offline Cargo check against the pinned `cudarc 0.19.10` resolved the proposed NVRTC symbols with that feature enabled. The Spark test called the corresponding native functions through Python. Neither check builds the proposed Rust runner. The deployment also needs the matching NVRTC and builtins shared libraries on the worker. Use the dynamic library presence check already illustrated by `runtime::init`, and check the required symbols for the supported installation before invoking the bindings. The dynamically loaded wrappers in this release can panic on missing symbols.

Place the narrow compile function in a new `crates/cuda/src/logit_jit.rs`. Just-in-time compilation (JIT) here means translating generated source when a runner first needs a particular checked map. The worker has already bound the correct CUDA context at that point.

```text
# Proposed worker pseudocode on a cache miss
arch = context.device().compute_capability()
source = emit_cuda(checked_map)
program = create_program(source, "map_logit.cu")
defer destroy_program(program)
compile_program(program, options_for(arch))
n = nvrtcGetCUBINSize(program)
image = copy_exactly_n_bytes_with_nvrtcGetCUBIN(program)
module = Module::from_cubin(context, image)
return module.function("map_logit")
```

Use `cudarc::nvrtc::result` for program creation, compilation, errors, the program log and destruction. Use `cudarc::nvrtc::sys` for the cubin size and copy. Wrap the opaque program in an owner that destroys it on exit. Check the library return values, reject an empty image, use checked allocation and include context about the operation that failed. For a compiler failure, collect the compile log before destruction and keep detailed diagnostics with the operator. A missing runtime at map preparation should say `transform_logit requires NVRTC`. Silently skipping the transformation would change the requested distribution.

The tested options are `-arch=sm_121`, `--std=c++17` and `--ftz=false`. Derive the target from the device. The [NVRTC compilation reference](https://docs.nvidia.com/cuda/nvrtc/index.html#group__compilation) explains why a virtual architecture such as `compute_121` yields no cubin. PTX is a lower-level virtual instruction format that the driver can compile. It would introduce another translation and target-compatibility decision. A real-architecture cubin fits the existing [CUDA module loader](https://docs.nvidia.com/cuda/cuda-driver-api/group__CUDA__MODULE.html) and worked on the intended machine.

### Argument layout and bounds

The application binary interface (ABI) defines how Rust's argument bytes are interpreted by CUDA. The runner already passes a single structure by value to each kernel. Add `LogitMapArgs` in `crates/cuda/src/params.rs` with `#[repr(C)]` and the existing `impl_kargs!` pattern. Mirror it in the fixed CUDA template. On the supported 64-bit target the layout is as follows.

| Byte offset | Rust field | CUDA field | Purpose |
|---:|---|---|---|
| 0 | `scores: DPtr` | `float* scores` | Base of the runner's private FP32 buffer |
| 8 | `rows: u32` | `unsigned rows` | Number of projected prediction rows |
| 12 | `vocab: u32` | `unsigned vocab` | Scores per row and row stride |

The argument occupies 16 bytes. Assert size and offsets on both sides. Rust owns the pointer, the number of rows and the vocabulary size. Check that the active projection is contiguous and that the dimensions fit the ABI. Compute the element and byte counts with checked multiplication. Compare the latter to `self.scratch.logits_f32.len()`, which is in bytes. Validate these dimensions before projection. The allocation at `qwen4_runner.rs:790–795,885` uses `logits_cap` and the local vocabulary size.

```text
# Launch and device indexing
count = checked_multiply(rows, vocab)
grid_x = ceil_div(count, threads)
i = u64(blockIdx.x) * blockDim.x + threadIdx.x
if i >= u64(rows) * vocab: return
apply_generated_expression_to(scores[i])
```

Check the grid conversion against the supported device launch range. Start with the 256-thread configuration exercised by the partial-block fixture. Profile alternatives only if the pass is significant. The thread writes just the element it read, so threads need no shared memory, atomics or barriers. The same in-place pass covers any number of valid rows. It may compute scores in tentative rows that the sampler will ignore.

### Reuse the driver's existing launch path

`runtime.rs:808–899` already implements `Module::from_cubin` and `Module::function`. A `Function` keeps the module alive by sharing its inner owner. `Kernels::launch` at lines 1136–1169, however, accepts a name and looks it up in the build-time kernel table. A newly loaded function is absent from that table.

Extract the part after name resolution into a shared `Kernels::launch_function` that accepts a borrowed `Function`, label, `LaunchConfig` and `KernelArgs`. Use it from both the named-kernel method and the generated map. Keep the context guard, launch checks and parameter packing in one place. Verify the stream, module and runner belong to the same context. The two consumers are the existing named sampler and the generated map. A second raw driver launcher would duplicate unsafe code.

Use ordinary same-stream ordering for this pass. Do not opt into programmatic dependent launch, which would require a separate dependency protocol. The Python probe used `cuLaunchKernel` directly. The runner's shared method uses `cuLaunchKernelEx`. Testing the latter under capture remains a required integration step.

## 6. Integrate with Qwen4 generation

A CUDA stream orders work submitted to the device. A CUDA graph records a fixed set of operations and dependencies for replay. During capture, an operation becomes a graph node. During replay the CPU submits the executable graph without calling each original Rust launch site again. This distinction determines where compilation, binding and counters belong.

### Put the transform at one common call site

Extend `generate_inner` near `qwen4_runner.rs:3021–3056`. Resolve the checked map from the pinned session after binding the CUDA context. Prepare the matching function as part of selecting the execution configuration, before capture or generation. Preserve the existing cleanup for route and activation binding errors. Map setup must take the same cleanup path if either binding has already submitted work.

In `generate_pinned` include the map in the `programmed` predicate. A request with a map alone must still prepare a default `SamplePlan`, including the seed for every row. Today a zero-temperature request can use a fused greedy projection that never materializes a dense score buffer. It must take the programmed branch when a map is active. This can materially increase cost even for an identity map.

```text
                         Qwen4 target
                              |
       +----------------------+-------------------+
       |                      |                   |
 first prompt draw      ordinary decode       DFlash2 verify
 prefill_first          ordinary loop         launch_df2_round
 program_token          program_token         programmed head
       |                      |                   |
       +----------------------+-------------------+
                              |
                   launch_sampled_head
                              |
                     gemm_f32 -> scores
                              |
                    map_logit  [new]
                              |
                   q4_program_sample
                              |
               device acceptance if verifying
                              |
                   existing stream fence
                              |
                 host read, check, deliver
```

Keep the actual insertion inside `launch_sampled_head`. Use the selected function only for the programmed target head. The data pointer passed to the sampler is unchanged.

```text
# Proposed addition to launch_sampled_head
validate_projection(rows, local_vocab, scratch)
lm_head.gemm_f32(hidden, scratch.logits_f32, rows, ...)
if programmed and selected.map exists:
    args = make_args(scratch.logits_f32, rows, local_vocab)
    kernels.launch_function(selected.map, config, args)
launch_existing_sampler(scratch.logits_f32, plans, seeds)
```

Follow the code once for each branch.

- **First token.** `prefill_first` at lines 2596–2622 projects the final prompt state and calls `program_token`. The input for `before_sample` at index zero includes the final prompt token. A one-token generation exercises this path without entering either loop.
- **Ordinary token.** The loop at lines 3396–3424 runs the forward pass, prepares one plan at the emitted position and calls `program_token`. The programmed path is direct. The single-row greedy graph has a different head.
- **Speculative block.** At lines 3258–3282 the runner prepares plans for a proposed block and calls `run_df2_round`. At lines 2640–2672 the graph or direct path executes the programmed head. Each score row belongs to a tentative prefix. Device acceptance decides which outputs can be used. Leave the draft model, acceptance rules, seed derivation and callback limits intact.

For example, a width-four block produces four rows of scores. The target may resolve only the first two rows. Count four evaluated rows, even if a client limit permits only one delivered token. The device map performs no state writes outside the score array, so discarded rows cannot advance a counter or affect a later draw. Keep the existing post-round synchronization and error readback. The new operation adds no CPU read of the score array.

### Code identity, graph reuse and retirement

Today `ModeGraphs` in `crates/cuda/src/mode_graphs.rs` retains the selected configuration and the most recent alternative. A configuration includes routing and activation information. Under that configuration a verification variant includes width, short-context choice, head type and whether confidence was requested. Two different maps can both use `VerifyHead::Program`. If the configuration key stays unchanged, replay for B can silently execute the function captured for A.

Use the existing two-entry policy as the initial code cache. Add an optional exact `MapKey` to `Configuration` and store the function beside that entry's graphs. This deliberately couples compiled-code residency to graph residency. A separate global cache could avoid recompiling the same map after unrelated routing changes, but would introduce another eviction policy and a cross-context ownership problem. Measure misses before adding it.

- **Code identity** includes ordered validated operation tags and operand bits. Within one runner, compiler flags, emitter version, ABI, context and target are fixed. Keep these invariants explicit. An on-disk or cross-runner cache would need them in its key. Exclude line numbers, source names and request IDs.
- **Graph identity** includes this code identity, existing route and activation settings and the existing launch variant. A changed multiplier needs a new configuration. A different observer alone can reuse the code. Plans and seeds have stable addresses and are rewritten under the runner's existing synchronization.
- **Request identity** remains the pinned program and mode revisions. Two revisions can share machine code while maintaining independent event queues and results. A code cache hit grants no permission to invoke another mode.
- **Prompt identity** follows the current model, routing and activation rules. A pointwise map after projection leaves a given input prefix's hidden state unchanged. Newly sampled token IDs become part of future prefixes as usual. Never assume that two different outputs have interchangeable state.

```text
request      chosen entry       other entry      action
Half A       A                  empty            compile A
Quarter B    B                  A                compile B
Half A       A                  B                reuse A
third C      C                  A                evict B
Quarter B    B                  C                evict A
```

The first three rows mirror the experiment's choices. For C use a third multiplier, 0.75. Under otherwise identical settings a score of 1 must produce 0.5, 0.25, 0.5, 0.75 and 0.25 in order. Comparing only the winning ID could miss the bug because all three transforms can preserve the same winner. In `ModeGraphs::select`, compare keys before doing expensive work. On a miss, prepare a function before installing the new entry. Allocate space for that transient candidate and measure peak device memory. Both evictions also compile the incoming map. A hit or a swap must retrieve the stored function. Heads without a map use `None`. The current `ModeGraphs<T>` uses test values for graph executables in CPU builds. Parameterize the entry's optional function owner in the same way so those tests can track lifetimes without importing the CUDA-only `runtime` module.

```text
# Worker pseudocode, outside graph capture
key = configuration(routes, activation, session.logit_map())
if key is selected or previous:
    select_existing(key)
else:
    function = compile_if_present(key.map)
    install_entry(key, function)
generate_with_selected_entry()
```

An executing graph can retain references to a module and to scratch memory. Keep the function owner alive for the full entry lifetime. Enforce retirement only after the worker's existing completion fence for prior work, including error and cancellation cleanup. Destroy graph executables before dropping the entry's function. `Function` in turn retains the module. Test this order with drop-recording stand-ins and then on the device. Do not unload from an HTTP delete handler.

The single-slot worker serializes GPU work. Two HTTP requests can be queued concurrently, each with its own program pin. When the operator publishes B during A, a queued A still selects A on the worker. Unloading an old catalog revision prevents future selection by that reference, subject to the existing mode dependencies. A retained request can still use it. Releasing a catalog entry and evicting a CUDA function are separate actions.

Compiling synchronously at first use is the simplest way to respect that ownership. It also occupies the worker during compilation and can delay the next request. Use the existing warmup endpoint to pay that cost deliberately. Do not hold a catalog lock while compiling or waiting for a GPU event. No background compiler is needed to establish the initial behavior.

## 7. Publish, observe and test a mode

### Existing public interfaces

The GPU backend needs no new network endpoint. The calls below exist today. They will accept `transform_logit` only after the compiler and admission changes. Use the client in `tools/decoding-compiler/infer.py` and the access model in `tools/decoding-compiler/INFERENCE.md`. The server is opt-in and bound to loopback for this study. Keep operator credentials outside deployment documents and test output.

- `POST /v1/programs` registers a definition through `Client.register`. With this change, registration will validate the device IR. Successful registration alone does not mean that a runner has compiled the map.
- `POST /v1/modes` publishes a composition through `Client.publish`. `Client.install(document)` performs the two operations sequentially and returns mode references. Use its exact revision when testing changes.
- `POST /v1/modes/{ref}/warmup` runs an actual invocation for an operator. Consume the stream from `Client.warmup`. It prepares only the code and graph shapes entered by that request.
- `POST /v1/infer` is `Client.infer`. It accepts an authorized mode or an operator program composition. The response is a sequence of server-sent events. `inference.start` identifies the binding, text arrives through `text.delta` and program events and results use their existing records.
- `GET /v1/invocations/{id}` retrieves a retained summary for the caller. `DELETE /v1/modes/{ref}` and `DELETE /v1/programs/{ref}` remove exact catalog revisions. Remove dependent modes before their programs.

Here is a use of the existing SDK once the new source compiler and runner are installed. Assume `owner` is an authorized operator client, `document` is the compiled Half and Quarter example, and `request` contains the test input, fixed seed, generation budget and sampling controls.

```python
pins = owner.install(document)
for name in ("Half", "Quarter", "Half"):
    for event in owner.warmup(pins[name], **request):
        if event["type"] == "inference.complete":
            print(name, event.get("execution"))

for event in owner.infer(mode=pins["Half"], **request):
    if event["type"] == "text.delta":
        print(event["text"], end="")
```

The SDK raises on `inference.error` or an interrupted stream. A server may have sent `inference.start` before the worker discovers an unavailable compiler. A successful stream reaches `inference.complete`. Follow `InvocationStream::run` in `crates/serve/src/http/inference.rs:380–453` for the difference between the terminal records.

### Test an edit from the workbench

In `tools/decoding-compiler/workbench/server/catalog.ts:51–78`, `publish` calls the same `compile` function, installs changed definitions and then publishes exact mode bindings. In `server/turn.ts:96–122` the chat loop checks the revision on every `inference.start`, including follow-up calls after a tool runs. Keep those checks. Use `src/run.ts` to trace the completion record into the stored chat turn.

For an interactive acceptance test, open the proposed file in a separate watched programs directory. Start a turn with Half, edit its factor and publish while the turn is active. The existing turn should finish on its original reference. Select the new revision on the next turn. Inspect both calls in **Metrics → Results** and compare the references and GPU execution data. Changing a model reply alone does not demonstrate that a new function ran.

### Proposed operator telemetry

Extend `ModeStats` in `mode_graphs.rs`. The existing worker copies its output to `execution` for operators in `crates/serve/src/lib.rs:3034–3045`. This keeps the metrics available to the workbench through the existing completion record.

Report a per-request `logit_map` object when a map is active. Include the program revision, reuse or compilation decision, compile time and load time in microseconds, cubin byte length, executed head count and projected rows. An invocation that hits an existing entry should report reuse and zero work for compilation. Reset these fields at each bind. Keep them separate from cumulative graph counters such as `captures`, `replays` and `evictions`.

Count actual successful launches at the common completion boundaries. Count one row after a successful `program_token` and the resolved width after a successfully executed programmed verification graph or direct round. Counting inside the capture callback would count graph construction and miss all subsequent replays. Do not export raw logits. A row count identifies computation, while usage identifies delivered output tokens. Keep both.

### Implementation sequence and acceptance tests

Each checkpoint below should leave a reviewable result. Run the current host checks first to distinguish a regression from a missing dependency. From the repository root, with the pinned Node dependencies and Cargo cache present, these commands passed 9, 3 and 3 tests respectively at the inspected revision. They check the current compiler, catalog and graph policy. The new device tests described below still need to be written.

```sh
node tools/decoding-compiler/inference.test.mjs
cargo test --offline --locked -p inference-programs --lib catalog::tests
cargo test --offline --locked -p cuda --lib mode_graphs::tests
```

**Checkpoint 1 — Establish the artifact contract.** Add the source example and its expected JSON to `tools/decoding-compiler/inference.test.mjs`. Implement the syntax and lowering, the Rust checks and composition rules together. Keep `programs/code.inference` unchanged. Use the same emitted file in a Rust admission test so both sides agree on enum encoding.

- Exercise nested clamps, repeated multiplication, literal and parameter bindings, signed zero, parameter specialization and equal bindings. Include an ordinary observer in a version-2 bundle.
- Submit malformed operations directly to Rust without going through Node. Test an unknown operation, a host `edit` inserted into a device handler, reversed bounds, nonfinite constants, excess instructions, shadowing and two competing map owners.
- Bind a mode, publish its replacement, remove the old public references in dependency order and verify that the retained request still exposes the original map. Check an inline composition against the same rules.

**Checkpoint 2 — Execute an isolated map in Rust.** Port the minimal emitter to `logit_jit.rs` and the shared launch change to `runtime.rs`. Use the patterns in `crates/cuda/tests/qwen4_kernels.rs`. The Python script is a disposable probe, never a service dependency. First run the same A, B, A experiment through the Rust wrapper. Compare every word on the CPU using a test-only f32 expression in source order. Use exact bits because the map contains only explicitly rounded multiplication and ordered comparisons. Include subnormal inputs, interval endpoints and signed zeros.

Test one row, each supported verification width and lengths immediately below, equal to and above a launch boundary. Check both adjacent guards in the Rust fixture. Verify failure reporting for absent NVRTC and a deliberately failed internal test compilation. Keep generated text under test control. Confirm the ordinary CUDA build still works with no logit map and that CPU-only tests do not require NVRTC.

**Checkpoint 3 — Exercise the real sampling head.** Extend the program predicate and bind the function before capture. On identical synthetic score arrays, compare the generated map plus the existing programmed sampler against the same sampler given independently transformed rows. Use identical seeds, indexes, sparse edits, grammars and filter controls. The baseline supplies already transformed scores only in the test harness. Do not ship a second production evaluator.

Test the first-token case, ordinary decoding, direct verification and warmed replay with the same dimensions and inputs. Cover a restricted grammar, a masked high score, empty support, a partial accepted block, cancellation after a delivery and a context-limited tail. Compare chosen IDs, accepted counts, positions, usage, row counts and subsequent prompt reuse. Inspect the one-row branch at zero temperature first if a map appears to do nothing.

**Checkpoint 4 — Prove reuse and measure cost.** Start with the existing `mode_graphs` tests and introduce two distinct function identities with the same launch dimensions. Run A, B, A, C, B and verify both the arithmetic and the retirement sequence. Switch only an observer and check for reuse. Repeat with a queued old revision, a client disconnect and an unloaded catalog entry. Check exact pins in the stream as well as the worker's execution record. A correct answer to one prompt is insufficient evidence that the right function ran.

On a separate test runner, compare the following conditions on matched inputs.

| Condition | What the comparison isolates |
|---|---|
| Original greedy path | Cost before enabling a programmed head |
| Programmed head with unchanged settings | Projection and sampler path change |
| Same programmed head plus multiply by 1 | Minimum overhead of introducing the generated head |
| Half or Quarter | Actual transformation and resulting behavior |

For the programmed control, use an existing `before_sample` handler that writes back an unchanged parameter. Keep that control in both mapped runs. A multiply by one can be optimized away by the CUDA compiler. Check that the generated kernel really reads and writes the buffer before attributing any difference to memory traffic. Use a nontrivial fixed-input transform to measure the pass when the identity is eliminated.

Lock model and draft versions, prompt IDs, cached-prefix state, temperature, seed, requested output, verification widths and graph policy for matched comparisons. Report cold compile, load, graph capture and upload separately from warm execution. Measure kernel intervals with CUDA events on the worker stream and observe queue time, time to first token, delivered tokens per second and inter-token gaps at the client. A new full-buffer pass logically reads and writes `8 × rows × vocab` bytes for FP32 scores. Hardware caches and compiler optimization determine actual traffic.

Alternate run order and collect repeated paired observations. Report the number of pairs, spread, mismatches and incomplete requests. If the cost of compiling and loading is `C` and a warmed alternative saves `D` per invocation for the same work, amortization requires at least `ceil(C / D)` uses for positive `D`. With no measured saving the capability can still be useful. Do not claim a speedup. If the generated text changes, use fixed score fixtures for the cost comparison and report the changed generation separately.

The [DC-013 qualification report](https://github.com/wesen/lunatic-local/blob/476d622a5e399d61cb0d2d351315c650e4de4f38/ttmp/2026/12/19/DC-013--round-contracts-and-differential-state-verification/scripts/qualification.md) records failures when comparing fresh prefill or two-slot runs with the uninterrupted path. Restrict exact checks to equal arithmetic inputs and equal execution shapes. Investigate the first divergent score or token before attributing an end-to-end difference to the map. A report that demonstrates correct execution and quantifies added latency is a valid outcome.

## 8. What to hand to the next developer

The implementation is ready for review when an operator can publish Half and Quarter, warm them on the GB10, observe the expected A, B, A reuse and obtain exactly the expected scores in the independent fixtures. Reviewers should be able to distinguish compilation, graph capture and replay from the receipt alone. Include the generated CUDA for a public fixture, the matching JSON, hardware and compiler versions, direct and captured comparisons, lifetime tests and paired timing results. Retain the existing unmodified behavior for modes without the hook.

The most useful failure to diagnose first is an A, B, A sequence that always produces A's scores. Compare the source parameter bits, admitted map and selected function in that order. If direct launches work and graph replay fails, inspect the configuration key and graph owner. If the first draw alone is wrong, inspect `prefill_first` and the `programmed` predicate. If a masked token reappears, inspect kernel order before changing the sampler.

### Later

- **Generated filtering and sampling** need a reduction contract, tie rules and seed equivalence across threads. The existing sampler supplies these today.
- **Device verification decisions** need an exposed scheduling cost and a defined rollback and cancellation protocol. DC-010 measured too little delay for its original policy.
- **GPU instrumentation and activation hooks** need separate read permissions, aggregation limits and loss reporting. A pure score map has no output channel.
- **Fusing the map with the sampler** can remove a memory pass if measurements justify changing the shared CUDA implementation.
- **More GPU targets, tensor parallelism and multi-slot operation** need their own buffer ownership and parity tests. The probe covered one GB10.
- **Asynchronous compilation and a persistent binary cache** need a measured cold-start or eviction problem and explicit cross-process compatibility rules.
