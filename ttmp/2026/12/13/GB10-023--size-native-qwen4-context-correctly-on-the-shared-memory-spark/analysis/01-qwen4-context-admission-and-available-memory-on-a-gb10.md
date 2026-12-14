---
Title: Qwen4 context admission and available memory on a GB10
Ticket: GB10-023
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Native Qwen4 slot admission
    - Path: repo://crates/cuda/src/runner.rs
      Note: Inkling multi-slot budget
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Scoped memory estimate
ExternalSources: []
Summary: Trace why two identical servers report different context capacities, then test the smallest reliable remedy.
LastUpdated: 2026-12-13T22:58:12.009310379-05:00
WhatFor: ""
WhenToUse: ""
---

# Choosing a context length on the shared memory of DGX Spark

> [!summary]
> A native Qwen4 server requested 32,768 positions and once advertised only 2,048. Restarting it restored the full length. On the tested integrated GB10, CUDA free memory tracked Linux free pages exactly, even when tens of gigabytes of additional memory were available. The worker now uses a separate estimate for context allocation on eligible Spark hosts. The raw CUDA telemetry remains available to the caller.

A model can load successfully and still lack room for a particular request. The engine chooses a context length after reading the weights and before allocating state for each active sequence. The server then publishes the selected length through `GET /v1/models`. A deployment check that reads only the command line will miss any difference.

This investigation concerns native Qwen4 and the multi-slot Inkling allocator on Linux, on an integrated device reporting compute capability 12.1. The alternate estimate requires a visible cgroup v2 hierarchy with no finite memory maximum along the visible path. Each model still applies its own space reserve, limits and allocations. The distinction between a budget and a successful allocation matters throughout this investigation.

## What failed in the service

The first launch used a single Qwen4 target, native DFlash2, one slot and a requested context of 32,768 positions. The [first service trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/05-df2.txt) contains a `max_model_len` of 2,048 and two empty answers to document questions. A [second launch](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/05-long2.txt) with the same requested size advertised 32,768 and returned the expected digits. The initial run lacked a contemporaneous memory reading. Its recorded context is known. Its exact free-memory count cannot be recovered retrospectively.

An experiment therefore needs to answer two narrower questions. Which number does the driver return at the decision point on this host? Can a controlled value at that point produce the reported 2,048 without changing the machine's global memory state?

## Free pages and available capacity

GB10 shares physical memory across processors. Linux uses part of the same memory to cache recently read files. Reading a large checkpoint can reduce the number of currently free pages even when the system can reclaim file pages for later work. [NVIDIA's explanation of DGX Spark memory reporting](https://nvidia.custhelp.com/app/answers/detail/a_id/5728/kw/device%20settings) documents the behavior of CUDA's free-memory measurement on this platform. The [Linux proc filesystem documentation](https://www.kernel.org/doc/html/latest/filesystems/proc.html) describes `MemAvailable` as an estimate that takes reclaimability into account.

We inserted a temporary observation immediately after weight loading. Reading counters earlier in the process would include capacity consumed by the target itself. The host reported `CU_DEVICE_ATTRIBUTE_INTEGRATED = 1`. The raw free count from the CUDA driver equaled `MemFree` after conversion from KiB to bytes in all three observations.

| Loading mode | CUDA free bytes | Linux available bytes | Admitted context |
|---|---:|---:|---:|
| Target only | 4,135,100,416 | 64,131,706,880 | 32,768 |
| Target and draft | 7,165,739,008 | 65,481,936,896 | 32,768 |
| Target and draft after restart | 7,965,192,192 | 64,896,479,232 | 32,768 |

All three had adequate capacity under the original rule. Alternating reads of the Qwen3.6 and Flint weights also failed to reproduce the smaller context. The [original runs](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/scripts/03-before.txt) and [revised runs](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/scripts/04-after.txt) are useful negative controls. None requires clearing the operating system's file cache or removing the engine's sidecars.

## The admission calculation

At revision `db46631` the measured Qwen4 shape used a scratch reserve of 1,500,000,000 bytes, an estimated fixed allocation of 64,700,416 bytes per slot, and 10,660 bytes per token per slot. The fixed term includes recurrent, convolution and token-history storage. The growing term includes attention keys, values, their quantization scales and compressed indexer storage. These quantities depend on model dimensions, data types and the worker's storage layout.

Let $B$ denote the selected available bytes after weight loading, $R$ the reserve, $S$ the slot count, $F$ the fixed bytes per slot and $K$ the estimated bytes per token. In the branch with adequate fixed space the preexisting estimate for the context is

$$
L_{\mathrm{fit}} = 64\left\lfloor \frac{B-R-SF}{64SK}\right\rfloor.
$$

The worker applies its existing lower bound, requested limit and architectural limit. When the available space after the reserve cannot cover all fixed allocations, this revision instead selects a fallback estimate of 2,048. For a single slot and a request divisible by 64, the amount needed to admit the full 32,768 is

$$
1{,}500{,}000{,}000 + 64{,}700{,}416 + 32{,}768 \times 10{,}660
= 1{,}914{,}007{,}296\ \mathrm{bytes}.
$$

This calculation explains why an apparently small difference around the reserve matters. It also explains the importance of versioning the example. A later change in `4c71f2f` accounts for the actual size of the raw indexer buffer and the presence array. For the same shape and a 4,096-token chunk the fixed estimate becomes 85,771,780 bytes and the corresponding threshold becomes 1,935,078,660 bytes. The [capacity checker](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/scripts/09-verify.py) computes both.

## Where the estimate belongs

The simplest approach would change the meaning of the shared `Context::mem_info` call. That would also change diagnostics and memory reporting for callers that need the actual driver reading. A separate `Context::memory_for_slots` operation instead supplies the quantity that these two allocators need. Both use the same runtime device and cgroup inspection. Reusing the host-memory reader already needed by the model's file-backed embedding tables avoids another parser.

```mermaid
flowchart TD
  A["Read CUDA free and total bytes"] --> B{"Integrated SM 12.1?"}
  B -->|No| F["Use raw CUDA free bytes"]
  B -->|Yes| C{"Visible cgroup v2 maxima unbounded?"}
  C -->|No or unknown| F
  C -->|Yes| D{"Linux available estimate present?"}
  D -->|No| F
  D -->|Yes| E["Use the lesser of available and device total"]
  E --> G["Apply the model's slot calculation"]
  F --> G
  G --> H["Allocate and publish admitted context"]
```

The [cgroup v2 memory controller](https://docs.kernel.org/admin-guide/cgroup-v2.html) imposes a maximum that may be smaller than host-wide available memory. An unlimited leaf can still sit beneath a limited parent. The runtime examines the visible path beginning at `/sys/fs/cgroup`, reading the hierarchy identified by `/proc/self/cgroup`. A container namespace can hide ancestors. The tested machine had unlimited values at the three observed levels. This evidence covers the visible hierarchy and does not establish availability under every possible container configuration.

```text
free, total = driver_memory_info()
if device is an integrated GB10 with an unbounded visible hierarchy
    if Linux reports available memory
        return min(available, total)
return free
```

The relevant code is in `crates/cuda/src/runtime.rs`, `available_host_memory`, `unbounded_host_memory` and `Context::memory_for_slots`. The Qwen4 calculation resides in `crates/cuda/src/qwen4_runner.rs`. Inkling uses the same estimate in `crates/cuda/src/runner.rs` but reserves 1,152 MiB and divides space across the configured slots and an additional working slot. It charges local attention and convolution storage separately from global tokens. A common estimate can therefore serve distinct model layouts.

## A controlled low reading

The [test build](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/scripts/05-limited.sh) supplies exactly the original scratch reserve as the free input to the calculation. The actual free count is logged independently. A third variant exercises the branch taken when a parent limit is detected. Only the diagnostic binaries change. The test does not allocate filler tensors or modify host limits.

| Variant | Supplied free B | Selected B | Admitted positions |
|---|---:|---:|---:|
| Original estimator | 1,500,000,000 | 1,500,000,000 | 2,048 |
| Eligible integrated device | 1,500,000,000 | 57,428,086,784 | 32,768 |
| Simulated restricted path | 1,500,000,000 | 1,500,000,000 | 2,048 |

All three executed a 512-token prefill. The [raw control output](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/scripts/06-controls.txt) demonstrates a mechanism sufficient to produce the original symptom. Keeping the restricted result visible is important. Replacing every free-memory reading with a host-wide estimate would have failed this test.

## Validating a deployment

Check the actual server response before interpreting throughput. The [cross-run audit](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/scripts/09-verify.txt) found three independent Qwen4 starts advertising 32,768. Each completed 19 responses including both document answers. The two-slot plain Inkling service advertised 8,192 and returned eight responses. Its 6,956-token follow-up recovered 6,144 cached positions and answered correctly in 441.633 ms. The same server returned different serial and parallel text on two short prompts. This discrepancy belongs to the separate worker investigation.

The server-side allocation and its reported capacity give stronger evidence of practical fit than a single system-wide utilization figure. Keep those data together with driver readings, checkpoint hashes, slot count, context and actual prompt lengths. The [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark/reference/02-experiment-log-and-numerical-results.md) supplies those observations and the order needed to reproduce them.

## Later

- Repeat the controlled admission test for a finite container budget on a dedicated host. The restricted case here simulates the branch.
- Recheck both fixed and token-dependent costs when a model changes its state layout. The indexer correction already changed the numerical threshold in this example.
- Investigate serial and parallel output equality separately. Successful allocation leaves the worker's numerical dispatch and request history to be checked.
