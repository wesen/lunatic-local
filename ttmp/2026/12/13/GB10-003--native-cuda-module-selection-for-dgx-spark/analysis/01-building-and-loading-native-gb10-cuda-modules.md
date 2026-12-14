---
Title: Building and loading native GB10 CUDA modules
Ticket: GB10-003
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/build.rs
      Note: Cubin compilation defaults
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Compute capability mapping
    - Path: repo://crates/cuda/tests/kernels_smoke.rs
      Note: Device and ELF tests
ExternalSources: []
Summary: Select the correct native CUDA image on Linux AArch64 and verify device loading, build coverage and full-model behavior.
LastUpdated: 2026-12-13T19:36:07.584961394-05:00
WhatFor: ""
WhenToUse: ""
---

# How lunatic-local selects a CUDA binary on DGX Spark

An NVIDIA GB10 reported compute capability 12.1. Our compiler produced a complete set of CUDA binaries for the device. The inference engine could still fail before executing the first instruction of the model. The compiler stored the binaries under `sm_121a`. The loader asked for `sm_121`. The difference is one character with a specific meaning in NVIDIA's instruction set.

This chapter follows the same model as [[PROJECT REPORT - GB10-001 - How lunatic-local runs Inkling on DGX Spark|the original Inkling investigation]]. The program is LunaRoute's `lunatic-local` at version 0.4.5. The machine is an AArch64 DGX Spark. We want to compile the source on this machine, run a native Inkling-2-Mini checkpoint and know which GPU code performed the work. The change in local commit `327d51a` affects the build and the runtime. The CUDA kernel sources are unchanged.

> [!summary] Results on one Spark
> - A clean source build selected `sm_121a` without a manual architecture setting. The release build took 16 minutes 9.556 seconds on this machine.
> - Thirty-four tests passed on the native build. A package containing three architectures passed all 15 CUDA smoke tests with GB10 listed third.
> - The 128-token binary-search question exceeded 100 tokens per second with the bundled drafter on the first run. Only three of the five separate greedy fixtures matched the ordinary decoder. This last result determined the next experiment.

## 1. The three identities of a CUDA program

Consider `cargo build --release --no-default-features --features cuda`. The output contains executable instructions for two processors. A host CPU runs Rust code for loading the model, formatting prompts, allocating memory and issuing launches. A GPU executes the programs that compute projections, update attention history and select tokens. Compiling a Rust binary that starts on the host does not establish that any of the embedded GPU programs will run.

Three different identifiers appear in the build. They answer different questions.

| Identifier | Value on the Spark | Meaning |
|---|---|---|
| Host program target | `aarch64-unknown-linux-gnu` | Instruction set and operating system of the executable |
| Device compute capability | `(12, 1)` | Architecture reported by the CUDA driver |
| CUDA real architecture | `sm_121a` | GPU instruction set selected when producing this collection of kernels |

The CUDA toolkit version is another independent quantity. Our toolkit was 13.0.88. Its compiler accepts distinct architecture targets for generic, family-specific and architecture-specific Blackwell code. NVIDIA lists the GB10 at [compute capability 12.1](https://developer.nvidia.com/cuda/gpus). CUDA 13's [NVCC target list](https://docs.nvidia.com/cuda/archive/13.0.2/cuda-compiler-driver-nvcc/index.html) includes `sm_121` and `sm_121a`. The [CUDA programming guide](https://docs.nvidia.com/cuda/archive/12.9.1/cuda-c-programming-guide/index.html#ptx-compatibility) describes the restricted compatibility of code that uses architecture-specific features.

A **cubin** contains already assembled GPU machine code. This project builds one cubin for each CUDA compilation unit and requested architecture. It embeds the contents as byte arrays. The loader does not compile an alternative version of a missing operation at request time. For example, on a machine where the only installed compiler is on the build host, the deployment still needs a compatible CUDA driver and a compatible embedded image.

## 2. Separating three failure locations

The original measurement used an actual mixture-of-experts kernel. A mixture-of-experts layer selects a few feed-forward networks to apply to each position. Most visits in Inkling use four-bit weights. E2M1 is a four-bit floating-point encoding with a sign, two exponent bits and one explicit mantissa bit. A program that adds two numbers would not exercise the conversion instructions this kernel needs.

| Trial | Last successful stage | Decisive observation |
|---|---|---|
| Compile the expert code for `sm_121` | CUDA source processing | `ptxas` rejected an E2M1 conversion |
| Compile for `sm_120a` and offer it to the Spark driver | Assembly | `CUDA_ERROR_NO_BINARY_FOR_GPU` |
| Compile for `sm_121a` and use a direct driver probe | Module loading | 14 of 14 modules loaded |
| Request the new table through the old dispatcher | Device query | The old unknown-device case constructed `sm_121` |

The [original probe and its numerical results](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-001--gb10-decode-kernel-study/scripts/03-results.txt) separate an assembler restriction from a driver restriction. The last row follows from the original Rust mapping in [runtime.rs](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/cuda/src/runtime.rs). It is possible to bypass a faulty runtime lookup temporarily by using a probe with a hard-coded path. The application still needs a correct mapping.

The simplest proposal was to build with `CUDA_ARCHS=sm_121a` and change nothing else. This supplies the missing binary, but leaves the lookup inconsistent. A second proposal was to point the loader at the 5090's `sm_120a` image. The direct driver experiment ruled it out. A third was to compile all three architectures on every machine. That would multiply work on machines that can use only one of them. We kept the existing override mechanism for intentional multi-target packages.

## 3. Build the table

The `cuda` crate has a build script, a Rust program that Cargo runs before compiling the library. Its `main` function first turns the quantization tables from `crates/quant/src/ggml_tables.rs` into a C++ header. With the CUDA feature enabled, it collects and sorts the `.cu` files. `compile_all_archs` forms one job per source and architecture. The compiler receives `-cubin -O3 -std=c++17`, the chosen `-arch` and include directories for the source and generated headers. A clean, single-architecture build has 14 such jobs. Three architectures produce 42.

`render_table` writes Rust source into the build output directory. Each entry pairs the source stem with `include_bytes!` for the matching cubin. `crates/cuda/src/lib.rs` includes the generated `cubins.rs` at compile time. The executable therefore contains both the lookup names and their payloads.

```mermaid
flowchart TD
    A["Cargo target and CUDA overrides"] --> B["resolve_target_archs"]
    C["14 CUDA source files"] --> D["compile_all_archs"]
    E["Generated quantization header"] --> D
    B --> D
    D --> F["One cubin per source and architecture"]
    F --> G["cubins.rs with include_bytes! entries"]
    G --> H["Rust binary containing CUBIN_TABLES"]
```

The choice of default needs care. A build script is compiled for the machine that executes it. `cfg!(target_arch = "aarch64")` in that script would test the build host. The [Cargo build script reference](https://doc.rust-lang.org/cargo/reference/build-scripts.html#inputs-to-the-build-script) describes how to obtain the target configuration. `resolve_target_archs` uses `CARGO_CFG_TARGET_ARCH` and `CARGO_CFG_TARGET_OS`. The smoke test is compiled for the application target and can use ordinary `cfg!`.

The following are the relevant build choices. In each case the developer has already requested the CUDA feature.

| Inputs | Selected package |
|---|---|
| Linux AArch64 defaults | `sm_121a` |
| x86-64 defaults | `sm_120a,sm_86` |
| `CUDA_SM=sm_86` alone | `sm_86` |
| AArch64 default plus `CUDA_EXTRA_ARCH=sm_120a` | `sm_121a,sm_120a` |
| `CUDA_ARCHS=sm_120a,sm_86,sm_121a` | The explicit list in that order |

This policy assumes that a default Linux AArch64 CUDA build targets Spark. A CPU architecture cannot identify a GPU. An AArch64 installation with another GPU should select its list explicitly. The project has not shipped an AArch64 release archive as part of this change.

## 4. Select and load the device program

`Device::compute_capability` queries the driver. `Sm::from_cc` now maps `(12, 1)` to `Sm::Sm121a`. The numeric method `cc_num()` returns 121. Other code uses that number to reason about features such as hardware FP8 operations. The name method `arch_name()` returns the exact string `sm_121a`. A numerical comparison of instruction features and a binary lookup have different requirements.

```text
device = Device::get(0)
architecture = Sm::from_cc(device.compute_capability())
name = architecture.arch_name()
table = cubins_for_arch(name)
for (stem, image) in table:
    symbols = kernel_names_from_elf(image)
    module = Module::from_cubin(context, image)
    for symbol in symbols:
        functions[symbol] = module.function(symbol)
```

`Kernels::load_auto` implements this sequence. ELF is the object file format used for these cubins. A host test can inspect its sections and find compiled kernel names before it has a usable GPU. The device test proceeds further. It creates a context, asks the CUDA driver to load modules, looks up functions and launches operations on actual tensors. A symbol list by itself cannot establish that the device accepts the instruction set.

There is a useful detail in the three-image control. `BUILD_SM` identifies the primary entry. `EXTRA_SM` identifies the second. The Spark's image occupied neither position in this experiment. `cubins_for_arch` searches the full `CUBIN_TABLES` array first. The test exercised a case that code using only the first two convenience constants would fail.

## 5. What the tests established

The build used the local Spark, driver 580.178.04, CUDA 13.0.88 and rustc 1.100.0. The release profile and development test profile are distinct. The tests used development optimizations at level 1 with debug information disabled. NVCC still compiled the CUDA units at level 3. An existing warning about a mutable variable in the server did not prevent compilation.

| Configuration | Test target | Count passed | Harness seconds |
|---|---|---:|---:|
| Native | `kernels_smoke` | 15 | 1.93 |
| Native | `mtp_spec` | 11 | 5.53 |
| Native | `runner_parity` | 7 | 11.60 |
| Native | `perf_inkling` | 1 | 0.45 |
| Explicit three-image list | `kernels_smoke` | 15 | 1.93 |

The first group covers module structure and device execution. The second exercises speculative drafting, rejection and graph replay. The third compares small model results and state. The CLI test checks that the ordinary comparison runner inherits the same precision settings as the speculative runner. The three-image build took 47.37 seconds to reach the test harness using a separate development cache. Comparing this figure to the full release build would conflate profiles, targets and cache contents.

The matrix test verifies the selected architecture list, including the default pair when compiled on a desktop without overrides. In the original tests the constants themselves were compared to `sm_120a` even on a Spark-only build. That tests one packaging choice unconditionally. The revised code first checks the requested package, then walks every image to verify the compiled symbols. On this device we actually launched only GB10 code. For the Ampere and desktop Blackwell images, our evidence is compilation and ELF inspection.

One of the passing tests is named `fast_default_profile_speculative_bs8_is_bit_exact_with_plain_m1`. Why then do we still need to compare a real checkpoint? The toy configuration has four query heads and two key/value heads. Two query heads share one key/value head. The real network uses 24 and eight respectively, giving a ratio of three. The three-query specialization in `run_layer_gpu` remains untested by the two-query fixture. Reading a test requires reading its inputs as well as its assertion.

## 6. Hold the model fixed and time the application

We used the native safetensors checkpoint with one GPU and a 32,768-token capacity. An invocation of `perf_inkling --iters 128` renders a question about Python binary search. The result contains 39 prompt tokens. The harness warms the model with 24 generated tokens, resets it, then times 128 output tokens. It subtracts the internal prefill time from elapsed time to report decode rate. The server protocol in the earlier study used a different denominator.

| Control | Plain decode | DSpark decode | DSpark with prefill | Synthetic prefill at 512 | Exact greedy prompts |
|---|---:|---:|---:|---:|---:|
| Earlier temporary build | 48.74 | 99.27 | 90.40 | 2,451.43 | 3/5 |
| Native release, first run | 49.24 | 102.22 | 92.94 | 2,414.22 | 3/5 |
| Same native binary, repeat | 48.97 | 103.07 | 93.81 | 2,502.57 | 3/5 |

All throughput entries are tokens per second. The reported prefill column comes from `--pp 512` on synthetic IDs. The other three rate columns come from the short prompt. The initial control shared the machine with compilation. During the later correctness phase a separate test also used the GPU. We repeated the control with the other GPU tests finished. CPU builds were still in progress. This is a functional and timing check of the port. With two observations and a controller that measures costs at startup, the few percent difference from the original research build cannot establish acceleration.

We can account for the repeat in detail. There were 26 speculative rounds and 100 successful proposals among 172 checked guesses. A round advances by its accepted prefix and one target prediction. Those rounds account for $100+26=126$ tokens. The initial prediction and a final ordinary step account for the other two. The reported 4.85 tokens per round is $126/26$ rounded to two decimals. A rate of 103.07 with 128 output tokens implies about 1,242 ms after subtracting prefill. The verifier timer was 1,239.8 ms. In this code the pipelined verifier also commits state and prepares the next draft, so assigning only the separate 1.7 ms timer to the entire drafting workload would undercount it.

The parity fixtures ask about arithmetic, Python, TLS, Rust and storage. The first run and its repeat agreed with the ordinary decoder on arithmetic, Python and Rust. On TLS the first output matched and the second differed. On storage 26 matched before disagreement. Both decoders completed successfully. We had learned enough to choose the next experiment, which was to compare the same prefix through the two target execution paths before either could modify the accepted state.

## 7. Reproduce the port

The following command sequence targets a native source checkout at local commit `327d51a`. It assumes the CUDA 13 compiler supports `sm_121a` and the driver can access a GB10. The working directory is the checkout. The tests use the device even though parts of the smoke suite can run without one.

```bash
cargo build --locked --release --no-default-features --features cuda \
  --bin perf_inkling --bin lunatic-local

cargo test --locked -p cuda --features cuda \
  --test kernels_smoke --test mtp_spec --test runner_parity \
  -- --test-threads=1

CUDA_ARCHS=sm_120a,sm_86,sm_121a CARGO_TARGET_DIR=target/triple \
  cargo test --locked -p cuda --features cuda --test kernels_smoke \
  -- --test-threads=1 --nocapture

model=/home/manuel/data/inkling/models/Inkling-2-Mini
target/release/perf_inkling --model "$model" --ctx 32768 --tp 1 --no-draft --iters 128
target/release/perf_inkling --model "$model" --ctx 32768 --tp 1 --iters 128
target/release/perf_inkling --model "$model" --ctx 32768 --tp 1 --verify-parity
```

The exact profiles and instrumentation used for the table are in the [ticket's scripts directory](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-003--native-cuda-module-selection-for-dgx-spark/scripts/). `01-native.txt` contains the build tools, source digests, generated primary architecture and hashes for both executables. `02-native.txt` and `02-triple.txt` record the tests, including the active device. `03-control.txt` and `03-repeat.txt` include warm-up cost vectors and width histograms as well as rates. The release benchmark SHA-256 starts with `4eeabff602da8440`.

For a code review, start with [the build script](file:///home/manuel/code/others/llms/lunatic-local/crates/cuda/build.rs), follow `CUBIN_TABLES` to [the loader](file:///home/manuel/code/others/llms/lunatic-local/crates/cuda/src/runtime.rs), then read [the CUDA smoke suite](file:///home/manuel/code/others/llms/lunatic-local/crates/cuda/tests/kernels_smoke.rs). The runtime dispatch is independent of the width decisions in [the Inkling runner](file:///home/manuel/code/others/llms/lunatic-local/crates/cuda/src/runner.rs). Rebuilding a correct executable allowed those decisions and their numerical effects to be measured separately.

## Later

- Cross-compilation and a published Linux AArch64 archive need an actual distribution build and release checks.
- Running the desktop images needs the corresponding hardware. The Spark can validate their compiled symbols.
- GB10-004 follows the disagreement through a native model visit, then through a complete sequence of accepted and rejected rows.
