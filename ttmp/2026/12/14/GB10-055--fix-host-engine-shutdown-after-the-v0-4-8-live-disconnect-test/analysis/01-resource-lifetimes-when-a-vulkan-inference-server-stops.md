---
Title: Resource lifetimes when a Vulkan inference server stops
Ticket: GB10-055
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/lib.rs
      Note: Vulkan backend lifetime order
    - Path: repo://crates/serve/tests/pure.rs
      Note: Upstream live disconnect regression
    - Path: repo://crates/vk/src/device.rs
      Note: Device and pool teardown
    - Path: repo://crates/vk/src/pipe.rs
      Note: RecordedCmd and buffer destructors
ExternalSources: []
Summary: A new default-feature regression finishes its HTTP request and then exits on signal 11. Trace the application resource lifetime and verify a minimal repair.
LastUpdated: 2026-12-14T17:45:31.439015916-05:00
WhatFor: ""
WhenToUse: ""
---

# Why a Vulkan inference server crashed after a successful HTTP response

> [!summary]
> A live Qwen4 test returned a valid response, then terminated with signal 11. The unmodified v0.4.8 release reproduced the failure. The Vulkan device had already destroyed its command pool when the model attempted to free a recorded command buffer. Changing the declaration order of five existing fields fixed the fault. The same test then ran to completion, followed by a successful run of all 22 server tests.

A serving test has two observable conclusions. At the application boundary the client receives an answer and checks its contents. At the process boundary the server releases the model, execution resources and memory mappings. The first event can succeed even when the second fails. This distinction mattered while integrating the DGX Spark work with `lunatic-local` v0.4.8. A CUDA-only build and the portable host tests both exclude code that the default Linux build executes when a Vulkan device is available.

This investigation concerns the Linux x86_64 host used to validate the branch. The exercised backend was Vulkan. The fix changes no CUDA operation, precision, scheduling choice or token probability. Its relevance to the Spark release is that all users build the same serving crate. A review of changes to that crate must include its default feature set.

## The request that exposed the failure

Upstream added a regression for a client that disconnects during server-sent events, abbreviated SSE. The test [driver](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/scripts/01-test.sh) calls `issue27_live_http_qwen4_messages_and_tcp_disconnect_cancels_generation` in `crates/serve/tests/pure.rs`. The historical filename can be misleading. This particular test starts an actual listener and exercises the inference engine.

The fixture writes a small Qwen4 checkpoint in GGUF format. The sidecar builder transforms its quantized tensors into the layout the engine will load. The test opens the model, starts `serve::http::serve_with_opts` on a temporary loopback port and uses TCP clients to issue actual HTTP requests. Its key checks occur in this order.

1. Anthropic Messages requests select enabled and disabled thinking. The returned content blocks must distinguish the model's reasoning from its visible response.
2. An OpenAI-compatible client starts a long streaming request. After reading the initial events it closes the connection while generation still has work available.
3. A new request asks for three tokens. The test checks its response and usage count. Upstream also requires this request to finish within a second.
4. The test aborts the serving task and lets the remaining owners of the engine go out of scope.

The completion of step three is useful evidence. A disconnected client whose job continues occupying the worker can delay the next request. The test's bound is a regression assertion on this small fixture. It is not a service latency objective for real models.

```mermaid
sequenceDiagram
    participant C as HTTP clients
    participant S as Serving task
    participant E as Shared engine
    participant D as Vulkan device
    C->>S: Request streaming generation
    S->>E: Enqueue generation
    E->>D: Submit model commands
    S-->>C: Initial events
    C--xS: Close socket
    S->>E: Cancel pending work
    C->>S: Request three tokens
    S->>E: Run new request
    E-->>S: Return generated tokens
    S-->>C: Write response and usage
    S->>S: End serving task
    S->>E: Release last owner
    E->>D: Release graph resources and device
```

The initial integrated run printed a successful follow-up time of 85.49 ms. Cargo subsequently reported `SIGSEGV`. A failure before the follow-up would have led us to inspect cancellation and worker admission. The actual stack led to a different part of the implementation.

## What owns a recorded command

A Vulkan command buffer contains operations the application has recorded for GPU execution. Reusing the recording can save CPU work on repeated inference steps. The command buffer belongs to a command pool, and the pool belongs to a logical device. Each explicit release has to take place while the objects required by that operation remain valid.

The project implements the following ownership relationships.

| Definition | Responsibility at shutdown |
|---|---|
| `serve::Engine` and `serve::Backend::Vulkan` in `crates/serve/src/lib.rs` | Keep the graph, optional vision model, logical device and backing files in one owner. |
| `ModelGraph::Qwen4` and `model::qwen4_gpu::Qwen4Gpu` | Own execution resources including the reusable single-token and output-head recordings. |
| `vk::pipe::RecordedCmd::drop` in `crates/vk/src/pipe.rs:25` | Invoke `free_command_buffers` with the command pool and handle. |
| `vk::pipe::Buf::drop` in the same module | Unmap host-visible memory where applicable and release the buffer and allocation. |
| `vk::device::Gpu::drop` in `crates/vk/src/device.rs:422` | Wait for device work, clear pipeline resources, destroy the command pool and device, then destroy the instance. |

A child structure can contain an `ash::Device` value that gives access to the Vulkan functions. That value supplies the handle and dispatch information needed for a call. The parent `Gpu` still controls the lifetime of the underlying device. The wrappers' destructors therefore impose a dependency on an object owned by another field.

The Vulkan reference specifies that [destroying a command pool](https://docs.vulkan.org/refpages/latest/refpages/source/vkDestroyCommandPool.html) also frees its command buffers. An explicit [command-buffer release](https://docs.vulkan.org/refpages/latest/refpages/source/vkFreeCommandBuffers.html) requires the appropriate live pool and device. The [device destruction rules](https://docs.vulkan.org/refpages/latest/refpages/source/vkDestroyDevice.html) require releasable child objects to have been disposed of. Calling `device_wait_idle` alone cannot satisfy these lifetime requirements.

## Why the field declaration decides the order

The original `Vulkan` variant declared the model mapping, sidecar mapping, GPU, graph and vision slot in that order. Rust's [destructor rules](https://doc.rust-lang.org/reference/destructors.html#r-destructors.operation) give the fields of an active enum variant their declaration order for destruction. A common source of errors here is applying the separate rule for local variables leaving a scope.

Before changing the engine I compiled a [small enum](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/scripts/00-order.rs) with Rust 1.90.0. It constructed the fields in the reverse of their declaration order. Each field printed its label from `Drop`. The [observed output](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/scripts/00-order.txt) followed the declaration. Changing only the spelling of the initializer would have left the bug in place.

```mermaid
flowchart LR
    subgraph A["Original field order"]
      direction TB
      A1["Release file mappings"] --> A2["Destroy pool and device"]
      A2 --> A3["Graph releases a recording"]
      A3 --> A4["Invalid device operation"]
    end
    subgraph B["Corrected field order"]
      direction TB
      B1["Release graph and vision model"] --> B2["Destroy command pool and device"]
      B2 --> B3["Release file mappings"]
    end
```

The repair in `43ed07d` changes the existing variant and aligns the constructor with it.

```rust
Vulkan {
    graph: ModelGraph,
    vision: Option<Mutex<VisionSlot>>,
    gpu: vk::Gpu,
    sc: sidecar::Sidecar,
    g: gguf::Gguf,
}
```

The graph and vision wrappers can now release device resources while the device is alive. Keeping the mapped files through device destruction also accommodates buffers imported from those mappings. The failed test directly demonstrated the command-buffer dependency. It did not separately demonstrate a failure involving the vision path or an imported mapping.

A custom `Drop` implementation with explicit ownership transfers would have required additional state to ensure automatic destruction could not free the same resource again. The existing enum already owns the resources as one group. Ordering the declarations expresses the necessary constraint directly. We left the test and all cancellation conditions intact.

## Proving the cause on an independent checkout

I rebuilt the upstream source at `9ce565e` in an isolated directory, using the same compiler and model-producing test. This removes the entire local CUDA and HTTP change set from the comparison. The clean build exhibited the same sequence. Its follow-up took 90.48 ms and the process then received signal 11. The [integrated stack](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/scripts/00-stack.txt) placed `Device::free_command_buffers` inside the drop sequence of `RecordedCmd`, `Qwen4Gpu`, `ModelGraph` and `Backend`.

To observe object lifetimes directly, I set source breakpoints at `pipe.rs:28` and `device.rs:425`. One counted attempts to free recorded commands. The other printed the count on entry to device shutdown. The [Rust test fixture](https://github.com/lunaroute/lunatic-local/blob/9ce565ee775e8e487afc2bd94ff631d555b9a2e9/crates/serve/tests/pure.rs) first creates a temporary GPU to check availability. Both traces therefore begin with a legitimate device destruction at count zero. The useful comparison starts after the follow-up response.

| Run | Events after the HTTP follow-up | Process result |
|---|---|---|
| Clean upstream under GDB | Device drop at count 0, attempted release 1 | Signal 11 |
| Corrected build under GDB | Release 1, release 2, device drop at count 2 | Normal exit |
| Corrected focused test | One live server test executed | 1 passed |
| Complete server target | The live test and the rest of the API checks executed | 22 passed, 0 failed, 0 ignored |

The [paired trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/scripts/02-trace.txt) makes it possible to distinguish an attempted release from a completed one. A breakpoint fires before the instruction finishes. In the first run a signal immediately follows the first attempt. In the fixed run the program reaches the second release, the device destructor and normal exit. The test can skip when a device is unavailable. The recorded HTTP interaction and both release events demonstrate that the corrected case actually ran here.

## Reproducing the investigation

Use a Linux host with a working Vulkan implementation. This procedure ran on Ubuntu x86_64 using Rust 1.90.0. The repository's CI shader compiler matters. The distribution's older compiler accepted a minimal compute shader but rejected `GL_EXT_integer_dot_product` in an actual project shader. The [build procedure](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts/02-default.sh) checks the compiler package against the CI digest and extracts it into the ticket without a system installation.

```bash
d=ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/scripts
bash ttmp/2026/12/14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts/02-default.sh model
bash "$d/01-test.sh" upstream
```

The upstream command is expected to reproduce the process failure on this host. Run the repaired cases separately from a checkout containing the change.

```bash
bash "$d/01-test.sh" fixed
bash "$d/01-test.sh" suite
bash "$d/02-both.sh"
```

The debugger script names Cargo's executable hash from this build. If it differs locally, use the filename printed by Cargo for the corresponding test executable. The [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/reference/02-experiment-log-and-numerical-results.md) preserves exact timings, program hashes, commands and exit codes. The [full suite log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/scripts/01-suite.txt) identifies every test.

## Implications for the Spark review

The direct cause was an existing ownership dependency exposed by a new upstream test. The smallest reviewable change is the field reordering with its accompanying comment. It can be considered independently of any GPU optimization. Retaining this failure and its control also explains why a CUDA-only qualification run would have given an incomplete answer about the repository's build health.

### Later

- Exercise shutdown with a loaded vision projector when a matching multimodal release is qualified. This test created a text-only model.
- Run the same lifecycle check on other supported drivers. The trace identifies the order of this implementation's calls and cannot predict how every driver reports an invalid release.
