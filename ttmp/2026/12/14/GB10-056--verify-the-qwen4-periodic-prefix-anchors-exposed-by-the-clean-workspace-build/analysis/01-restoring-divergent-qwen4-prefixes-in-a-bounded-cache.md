---
Title: Restoring divergent Qwen4 prefixes in a bounded cache
Ticket: GB10-056
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/model/src/qwen4_gpu.rs
      Note: Checkpoint cadence and restore criteria
    - Path: repo://crates/model/src/qwen4_prefill.rs
      Note: Prefill capacity
    - Path: repo://crates/model/tests/qwen4_q4km.rs
      Note: Four-slot branching oracle
    - Path: repo://crates/vk/src/device.rs
      Note: Device information counts and dispatch limit
    - Path: repo://crates/vk/tests/probe.rs
      Note: Driver limits regression
ExternalSources: []
Summary: Explain a missed periodic checkpoint on Vulkan during the v0.4.8 qualification.
LastUpdated: 2026-12-14T18:08:30.839373928-05:00
WhatFor: ""
WhenToUse: ""
---

# Restoring a shared Qwen4 prompt on devices without cooperative matrix prefill

> [!summary]
> On an Intel Iris Xe, the second of two Qwen4 requests shared 75 input tokens with the first. The engine processed all 110 tokens of the second prompt again. It had cached the complete first prompt but had never saved the shorter state needed at the branch. Moving the checkpoint schedule to the model fixed the miss. The engine now restores 64 tokens, evaluates 46 and produces the same eight output tokens as an independent cold run.

## A useful cache entry depends on where two sequences diverge

A server often receives requests that start with the same system message and tool definitions. The first user message can then differ. Reusing state at the last shared input token would minimize repeated work, but saving a complete copy of the model's changing state after every token would consume substantial memory. The Qwen4 implementation stores selected intermediate states, called *anchors*, and chooses the longest eligible one for a new request.

This report follows a regression uncovered during the v0.4.8 qualification of the DGX Spark work. The failing backend was Vulkan on a development machine. It is part of the default host test suite. CUDA inference on the Spark uses a different runner. This distinction limits both the performance claims and the code we need to change.

Consider two arrays of input token IDs, $A$ and $B$, of lengths 140 and 110. Their longest common prefix has length 75. At a position $p$, the engine has consumed tokens with indices zero through $p-1$. A saved state at 140 contains the effects of 65 tokens that do not belong to the shared prefix. Shortening its token array cannot remove those effects from a recurrent layer. The state at 64 is usable because every one of the 64 consumed tokens is identical.

```mermaid
flowchart LR
  R["Empty state"] --> C["Saved at 64"]
  C --> D["Shared through 75"]
  D --> A["A at 128"] --> P["A at 140 with logits"]
  P --> T["Turn state at 147"]
  D --> B["B at 110"]
  C -. "Restore 64 and evaluate 46" .-> B
```

One implementation detail matters when interpreting this diagram. In autoregressive generation the most recently emitted token may still be waiting to be processed. The trace recorded a state at 147 following eight visible output tokens on a 140-token input. Inferring that a checkpoint exists at 148 from the response length alone would be incorrect.

## What a Qwen4 checkpoint must contain

Open [the Qwen4 GPU implementation](https://github.com/wesen/lunatic-local/blob/b9400908278560c352a0470f38b26450b6fc4c0e/crates/model/src/qwen4_gpu.rs) and read `PrefixSlot`, `save_periodic_prefill_anchor` and `restore_prefix_or_reset` together. The model combines attention with layers whose current state depends on all preceding positions. A restore has to align four kinds of data at a single position.

- **Token identity and attention history.** A prefix slot records the consumed IDs and its association with an attention bank. When a bank is reused, old associations cannot establish that the keys and values still belong to the saved tokens. Restore checks the bank's contents.
- **Recurrent state.** The gated delta network has both recurrent and convolution state. Per-layer embeddings also have convolution state. The save procedure copies these buffers from the live slot. A state computed on either continuation after the fork would change later logits.
- **Sparse attention indexing.** The indexer keeps a circular buffer. A save includes the part of the current four-position group needed to resume it. The implementation derives the base from the consumed length and the 4,096-entry ring.
- **Prediction state.** Multi-token prediction (MTP) needs the corresponding hidden state and a consistent prediction-head history. DFlash 2 has separate cached state. The slot records which optional data is usable. A prompt that ends exactly at a checkpoint also needs a prediction and logits, because there is no remaining prompt token to evaluate.

The code makes a distinction between creating a periodic snapshot of the currently active sequence and assigning it to a bank that will survive a switch to another sequence. `AnchorBank::PendingLive` identifies a snapshot whose live history has yet to be bound. The existing checkpoint code handles that transition. The implementation change here concerns the time at which the save operation is requested.

## How to distinguish a missed save from an eviction

The original assertion reported a zero-length hit. Several mechanisms could produce that value. A state could have been evicted. Its prediction-head history might be ineligible. The token arrays could disagree. The implementation might never have attempted to save it. A trace at lookup alone leaves these explanations unresolved.

The experiment first ran the same test on the unmodified upstream revision `9ce565ee`. The test driver compared the bytes of 292 files from the Cargo workspace against the archive. The test failed in exactly the same way as the integrated build. That result separated the failure from the Spark optimizations.

The second run recorded the configured chunk size, which prefill implementation was present, every successful periodic save and the available lengths before each restore. For this test the engine had four attention banks and twelve prefix slots.

| Observation | Initial build | Repaired build |
|---|---|---|
| Requested chunk cap | 16 | 16 |
| Bulk cooperative matrix prefill | Unavailable | Unavailable |
| MTP fallback width | 8 | 8 |
| Intermediate saves on A | None | 64, 128 |
| Stored lengths before B | 140, 147 | 64, 128, 140, 147 |
| Tokens reused for B | 0 | 64 |
| Tokens remaining for B | 110 | 46 |

The first sequence completed successfully in both runs. Identical retries could use the full 140-token checkpoint even in the failing implementation. The absence of a single periodic save localized the problem to prefill, before the choice of a checkpoint to evict. Increasing the number of banks would have left the same two ineligible lengths.

## Put the schedule at the point where state becomes valid

Originally the optional bulk prefill implementation owned the chunk override and the periodic save loop. The Iris Xe lacked the cooperative matrix path. The engine accepted the chunk setting but had nowhere to retain it. The alternative prefill loops processed tokens and updated state without consulting that schedule.

The simplest change would have added an extra save to the eight-row MTP loop. It would fix the first failed assertion but leave both ordinary and sampled generation dependent on which prefill implementation happened to run. The implemented change gives `Qwen4Gpu` ownership of the override. It uses the actual capacity of [the bulk prefill buffer](https://github.com/wesen/lunatic-local/blob/b9400908278560c352a0470f38b26450b6fc4c0e/crates/model/src/qwen4_prefill.rs) when present and the existing `PF_CHUNK` default of 2,048 otherwise. The same `PeriodicAnchors` value now tracks the next due position inside each prefill operation.

```text
cap = effective_prefill_chunk_cap()
stride = clamp(4 * cap, 64, 8192)
next = restored_length + stride
end = restored_length + input_suffix_length

for each completed prompt group:
    commit its tokens and update the matching device histories
    position = length(committed_history)
    if next <= position and position < end:
        if using_mtp:
            record the committed MTP length
        save_periodic_prefill_anchor(using_mtp)
        next = position + stride
```

The multiplier and bounds reproduce the established bulk policy. This investigation supplies no reason to retune them. At cap 16 the schedule requests a checkpoint every 64 positions. An eight-row implementation reaches that boundary after eight groups. If a group crosses a boundary, only the position reached after the group is known to have valid state. Rounding back to a position inside the group would associate later buffers with earlier token IDs. The strict upper bound leaves the final prompt position to the existing exact checkpoint logic.

```mermaid
flowchart TD
  C["Committed prompt row or group"] --> H{"Due before prompt end?"}
  H -- No --> N["Continue prefill"]
  H -- Yes --> V["Check live token and optional head histories"]
  V --> S["Copy eligible recurrent and index state"]
  S --> N
  N --> E["At prompt end save prediction and bind history"]
  E --> L["Next request selects longest eligible prefix"]
```

## Check the continuation independently

The [branching integration fixture](https://github.com/wesen/lunatic-local/blob/b9400908278560c352a0470f38b26450b6fc4c0e/crates/model/tests/qwen4_q4km.rs) constructs a small deterministic GGUF model and its sidecar. It creates one single-slot ordinary engine to evaluate complete prompts from reset and a second engine with four slots and an inline MTP head. Both use a 512-token context. This separation matters. If the reference engine retained a checkpoint from the candidate, two calls could agree because they shared the same defect.

The original test already exercised retry, an interleaved request and alternative continuations of the first conversation. The expanded test resets all banks and slots before each of two more trials. One creates the shared state with ordinary generation, the other with sampled speculative generation. Each calls `restore_prefix_or_reset` for B, requires the result to be 64 and generates eight greedy tokens from the remaining suffix. The expected tokens come from the independently evaluated complete prompt. Sampling determines how one of the prefixes was constructed. The comparison itself uses the same decoding rule on both sides.

All nine enabled tests in the Qwen4 target passed. Two hardware benchmarks remained explicitly ignored. The hardware diagnostics revealed another reason to retain the actual test device description. An old display routine iterated over unused Vulkan memory entries and described a [dispatch dimension limit](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceLimits.html) as a count of processors. The repaired diagnostics respect the reported heap and type counts and label the three workgroup limits. A sentinel test exercises unused array entries.

## Reproduction and limits

Read the [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-056--verify-the-qwen4-periodic-prefix-anchors-exposed-by-the-clean-workspace-build/reference/02-experiment-log-and-numerical-results.md) for commands, toolchain, the failed shell rerun and the exact commits. Compare the [original sequence of lookups](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-056--verify-the-qwen4-periodic-prefix-anchors-exposed-by-the-clean-workspace-build/scripts/01-trace.txt) with the [repaired trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-056--verify-the-qwen4-periodic-prefix-anchors-exposed-by-the-clean-workspace-build/scripts/03-trace.txt) and the [complete test output](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-056--verify-the-qwen4-periodic-prefix-anchors-exposed-by-the-clean-workspace-build/scripts/03-repeat.txt). The related [[PROJECT REPORT - GB10-055 - Why a Vulkan inference server crashed after a successful HTTP response|server lifetime investigation]] explains a different failure encountered during the same release qualification.

The measured saving is 64 prompt positions on one deterministic branch. Snapshot copies have a cost. These results do not establish a percentage reduction in response latency or a throughput change on CUDA.

## Later

- Measure snapshot cost and branch hit rates on a Vulkan device that supports cooperative matrix prefill. This host only exercised fallback execution.
- Test the independent CUDA scheduler with its own slot and precision controls. Its cache layout and dispatch policy differ from the code examined here.
