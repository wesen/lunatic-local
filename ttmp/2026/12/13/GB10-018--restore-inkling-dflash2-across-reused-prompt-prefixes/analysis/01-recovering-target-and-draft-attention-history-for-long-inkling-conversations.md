---
Title: Recovering target and draft attention history for long Inkling conversations
Ticket: GB10-018
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/runner.rs
      Note: Order of regions, cache eligibility and prompt counters
    - Path: repo://crates/cuda/tests/mtp_spec.rs
      Note: Hit, miss and target-only snapshot transitions
ExternalSources: []
Summary: Reduce repeated long-prompt cost without changing the native draft or accepted tokens.
LastUpdated: 2026-12-13T22:28:33.083274753-05:00
WhatFor: ""
WhenToUse: ""
---

# Restoring the complete Inkling draft state for a second turn

> [!summary] A measured reduction in second-turn latency
> On a single DGX Spark, restoring 6,144 input positions reduced a 6,956-token follow-up from **2,414 to 528 ms** with Inkling-2-Mini and Inco DFlash2. Including the initial request, the two turns took 3.008 seconds instead of 4.828. The implementation preserves both the target’s local attention state and the draft model’s ten sliding key and value buffers. Three controlled state comparisons found zero differences across 41,943,040 draft bytes each.

## What a prefix cache must reproduce

A user submitted a technical passage, asked for a six-digit code and then asked for the same code in reverse order. The first question required the model to process 6,935 input tokens. Rendering the second request produced 6,956 tokens. Most of the document was identical. The extra question required very little generation. One could reduce the total cost substantially by retaining the computation for the common input.

The original streaming experiment is described in [[PROJECT REPORT - GB10-012 - Measuring Inkling prefill and long conversations on DGX Spark|the long-context measurement study]]. With a target alone, the second request finished in about 443 ms. With the faster speculative decoder enabled, it took about 2,464 ms. The two configurations produced the same answers. In the CUDA constructor, the prefix cache was explicitly disabled whenever the Inco draft was present. That condition prevented an incomplete restoration.

The investigation concerns native single-sequence Inkling, one GB10 device and the existing DFlash2 implementation with a block of eight positions. The target is the model that decides which token is valid. The draft model consumes intermediate target activations and proposes subsequent tokens. The verifier can accept several proposed tokens in one invocation. Its measured benefit depends on how many proposals survive verification. Both models carry information from earlier positions, and each requires an appropriate initial state when execution resumes.

## The storage layout determines what survives

Attention uses a key and a value derived from each earlier token. A full-history layer can store a token at its absolute position. If the application has written only later positions since saving a prefix, the earlier values are still present. A sliding-window layer has a different addressing rule. Let $p$ be an absolute position and $W$ the number of retained positions. The buffer location for a new token is $p\bmod W$. A later write at $p+W$ replaces the original contents.

Suppose a snapshot is taken at length 4,096 with a draft window of 2,048. The draft needs positions 2,048 through 4,095 to resume there. Position 4,096 overwrites the location for 2,048. Even one additional input can therefore alter the required data. Restoring a host-side length cannot reconstruct the old value.

The existing different kinds of state have distinct owners.

| State | Location | Restoration rule |
|---|---|---|
| Earlier global target keys and values | Live per-position storage | Retain in place while the saved IDs remain valid |
| Local target state and colocated draft state | First `local_state_bytes` in `SingleSlot::arena` | Copy the entire existing region |
| Inco draft keys and values | Five `k_rings` and five `v_rings` allocations | Copy all ten when a request needs speculative state |
| Position and draft length | Host-side slot metadata | Set to the restored count for the participating models |
| Saved input and draft eligibility | `PrefixCache::tokens` and `has_mtp` | Require matching input IDs and sufficient saved state |

The local target region in the full-model experiment occupied 843,399,168 bytes. Each additional draft allocation contained 4,194,304 bytes. The total mapped snapshot was 885,342,208 bytes, or 844.328125 MiB. Exactly 40 MiB of that is Inco state. The previous implementation allocated no snapshot for this draft. The full amount counts when assessing additional memory relative to that behavior.

```mermaid
flowchart TD
    A["Prefill reaches a complete chunk boundary"] --> B["Record the leading target arena region"]
    B --> C{"Capturing Inco draft state?"}
    C -->|Yes| D["Append five K rings then five V rings"]
    C -->|No| E["Record target-only eligibility"]
    D --> F["Record saved IDs and draft eligibility"]
    E --> G["Continue with the remaining input"]
    F --> G
    G --> H["Later writes can replace local history"]
    H --> I["Restore only for a compatible prompt"]
```

## An exact eligibility test

A snapshot is a state after a particular ordered sequence of token IDs. The application may render similar-looking messages differently. A new assistant generation header and the completed message in the next turn can have different markers. Comparing rendered token IDs avoids assuming that the entire previous request is reusable.

Let $B$ be the prefill chunk size and $L$ the prompt length. The existing implementation saves the last complete chunk strictly before the end, at $B\lfloor(L-1)/B\rfloor$. A nonempty suffix supplies the next prediction. When the request starts at position zero, the runner checks that the snapshot is valid, the saved sequence is shorter than the prompt and the saved IDs equal the beginning of the new sequence. If the new request will need a draft, the snapshot must contain the corresponding state. The reverse direction is useful. A target-only evaluation can reuse the target portion of a primed speculative snapshot.

```text
cursor = 0
if starting at zero and saved prefix is eligible:
    copy saved local target state back to the slot
    if the new request will draft:
        copy the saved draft rings back in the same order
        draft_length = saved_length
    position = saved_length
    cursor = saved_length
restored_tokens = cursor

process the remaining input by chunk
at the final complete boundary before the last token:
    save the participating regions and the prefix IDs
    remember whether the draft was primed
return the prediction and restored_tokens
```

A mismatched prompt beginning at zero can overwrite global key and value locations. It invalidates the saved association. A prompt equal in length to the saved prefix also fails the strict-prefix test. Under the current API at least one input must remain for prediction. Storing a last-token prediction beside every snapshot would introduce another kind of state to keep consistent.

## One copy implementation and one reporting path

In `crates/cuda/src/runner.rs`, `prefix_regions` enumerates the fixed target region followed by the draft model’s key and value buffers when present. The same order determines the allocation size and both copy directions. `InklingCuda::copy_prefix_state` advances an offset across the mapped buffer and enqueues `copy_uva_async` operations on the existing CUDA stream. Later operations on that stream observe the writes in order. No additional stream coordination is required.

The Inco snapshot is allocated lazily when an actual request needs to save a boundary. Reserving all 844 MiB at model load would have charged an interactive short-prompt session for unused capacity. Copying all global KV as well would scale the transfer with context length even though those earlier slots have not changed. Replaying the prefix for the draft alone would require recreating the corresponding intermediate target activations. The bounded copy preserves the original construction of those activations.

The existing public `prefill` method still returns a token. Internally `prefill_with_stats` also returns the restored length. The implementation captures that length immediately after the reuse decision. Reading the final cursor would count every input as a hit. Greedy generation forwards this value through `CudaSpecStats::cached_tokens`. Sampling and `eval_logits` share `prefill_logits`, which evaluates the last row separately to expose the complete scores. The OpenAI-compatible response reports the value in `usage.prompt_tokens_details.cached_tokens`.

## Testing state directly

An incorrect draft can produce a different set of guesses while an unchanged target still emits the same greedy answer. The final response cannot detect every state defect. The test in the ticket temporarily appends a private Rust test to the runner module, allowing direct access to the model allocations. This instrumentation stays out of the application interface. The test synchronizes the stream and compares the entire active K/V storage after each paired trajectory.

The first prompt consists of 4,097 IDs. Only one position remains after a 4,096-token snapshot. This maximizes dependence on the restored history. The experiment changes that final input, stops the alternate response after three IDs, then resets and replays the original prompt. A second sequence extends the input to 8,193 positions and exercises replacement of the saved boundary. A changed token inside the saved region forces recomputation. The final check supplies exactly 8,192 tokens to exercise the strict length rule.

| Comparison | Elements checked | Result |
|---|---|---|
| Fresh request versus replay after a stopped branch | 32 output IDs, proposal counts, ring bytes | Equal, 18 rounds and 14 accepts out of 126 |
| Extension versus replay from the new boundary | Same checks | Equal, 20 rounds and 11 accepts out of 140 |
| Extension versus full rebuild after a miss | Same checks | Equal, zero differing ring bytes |

The installed integration test in `crates/cuda/tests/mtp_spec.rs` covers a smaller checkpoint and the transitions between target-only evaluation and speculative generation. The full model test uses the actual Inco allocations and disables adaptive width to keep the counters comparable. The public HTTP runs retain the release defaults.

## Four fresh servers and a complete conversation

The release comparison used the same binary in all arms. Each server accepted one slot with a 32,768-token context. The client requested the original passage and its follow-up, then measured unrelated short requests. The outside pair set `INK_NO_PREFIX_CACHE=1`. The inside pair used normal cache behavior. This order permits both directions of the comparison without changing the model or server build.

| Run | First request ms | Follow-up first event ms | Follow-up complete ms | Two requests ms |
|---|---:|---:|---:|---:|
| Disabled 1 | 2,470.616 | 2,325.343 | 2,442.335 | 4,912.950 |
| Enabled 1 | 2,484.532 | 397.265 | 512.948 | 2,997.480 |
| Enabled 2 | 2,475.616 | 427.772 | 543.399 | 3,019.015 |
| Disabled 2 | 2,357.917 | 2,273.535 | 2,385.999 | 4,743.916 |

The repeated prompt saved 6,144 positions and evaluated 812 new positions. On average the first visible event arrived in 412.519 ms with the cache and 2,299.439 ms without it. The complete second response was 4.57 times faster. Total time for the pair fell 37.70%. The first question alone averaged 65.808 ms longer with caching enabled. This difference is smaller than the spread between the two disabled first requests. Two pairs are enough to show the large second-turn effect here, with limited information about small first-turn differences.

For the short controls, the two per-server medians averaged 106.71 tokens/s without reuse and 106.79 with reuse. There were no prefix hits. These prompts used a 128-token cap and reasoning disabled. The matched-template comparison with vLLM in [[PROJECT REPORT - GB10-009 - Why the same Inkling prompts give different speculative decoding rates|the workload analysis]] used different prompts and generation settings.

All fourteen records from each run agreed on history digests, response digests, input and completion counts and finish reasons. The test also required the final digit strings to equal `408`, `485217` and `712584` respectively, with no hidden reasoning and a normal stop. The follow-up result is a latency measurement on a short deterministic task.

## Transfer to other models

For each model, identify which arrays are indexed by absolute position, which are circular and which store a recurrent summary. Record the exact input prefix, the live position and whether auxiliary state was primed. Include a stopped branch and a forced miss. Finally compare a fresh, identically partitioned computation with the restored state. For recurrent models an additional comparison against a differently partitioned prefill can reveal arithmetic differences even when the saved bytes are correct.

### Later

- Measure the memory trade-off for multiple concurrent sequences before extending the single-slot policy.
- Reconsider shorter snapshot intervals only with real prompt-length distributions and measured extra copy cost.

## Reproduction

Implementation `9243e64` is paired with the [I01–I04 experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-018--restore-inkling-dflash2-across-reused-prompt-prefixes/reference/02-experiment-log-and-numerical-results.md), [full-model state test](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-018--restore-inkling-dflash2-across-reused-prompt-prefixes/scripts/01-ring.rs), [exact byte comparisons](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-018--restore-inkling-dflash2-across-reused-prompt-prefixes/scripts/01-final-rings.txt), [four-server driver](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-018--restore-inkling-dflash2-across-reused-prompt-prefixes/scripts/03-latency.sh) and [independent reducer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-018--restore-inkling-dflash2-across-reused-prompt-prefixes/scripts/04-compare.py). The [unrounded results](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-018--restore-inkling-dflash2-across-reused-prompt-prefixes/scripts/04-compare.txt) can be regenerated directly from the four local transcripts. The [release manifest](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/04-release.txt) records the hashes of all six binaries.
