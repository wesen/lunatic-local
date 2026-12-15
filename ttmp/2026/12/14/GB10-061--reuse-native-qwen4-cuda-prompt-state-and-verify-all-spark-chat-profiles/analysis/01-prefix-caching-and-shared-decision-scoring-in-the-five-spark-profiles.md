---
Title: Prefix caching and shared decision scoring in the five Spark profiles
Ticket: GB10-061
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/flint.rs
      Note: Retain the penultimate chunk
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Capture and restore native state
    - Path: repo://crates/serve/src/lib.rs
      Note: Route chat and scoring
ExternalSources: []
Summary: Preserve reusable prompt state across single-user CUDA chat requests and verify the decision surfaces.
LastUpdated: 2026-12-14T20:14:55.078470509-05:00
WhatFor: ""
WhenToUse: ""
---

# Prompt reuse and shared decision scoring on DGX Spark

> [!summary]
> On a DGX Spark serving Qwen4, repeating 9,534 prompt tokens took 2.765 seconds to first output in the previous build. The revised server returned the first output in 19.901 milliseconds in the isolated test. Extending that history reused 8,192 tokens. Understanding why these two cases differ requires tracing the server from the chat template to the recurrent layers and the draft model.

## Which computation can a second request omit?

A coding agent typically submits the system instructions, tool definitions, previous messages and a new user message together. The HTTP server renders this history using the model's template. Tokenization maps the resulting string into integer IDs. The model processes these IDs during prefill, producing the internal state needed to predict the next token. Decode then produces a sequence of new tokens. A streaming client observes the accumulated cost of all operations up to its first visible output.

Within a generation, attention reads previously computed keys and values. Keeping those tensors live during decode avoids recomputing the prior sequence at every step. Reusing computation between two HTTP requests requires an additional decision. The server must know which state still describes the new prompt, including every input position that contributed to it. On the native Qwen4 path in the upstream revision we used, the serving adapter reset the sequence before every chat. The process retained model weights and allocated buffers. It discarded the logical sequence length.

The distinction matters for operations. A fast restart from a `.qsc` sidecar reduces the cost of loading compatible GGUF weights. A fast decode kernel reduces the interval between generated tokens. Neither observation establishes a cross-request hit. For that measurement request `stream_options.include_usage` and inspect `usage.prompt_tokens_details.cached_tokens` in the final usage event.

## Weights and request routing

The five launch profiles select independent checkpoints. A single running profile serves several request types from one loaded target. The [archived model manifests](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/sources) record the upstream revisions. In particular, the target directory called `q4` holds RadixArk Qwen4-35B-A3B-NVFP4 at revision `b5e5f103`. Its auxiliary DFlash2 proposal model comes from `162f0a55`. The alias identifies the Qwen generation in this launcher. The quantization follows from the selected files. Rebuilding the inference engine leaves these files unchanged.

| Profile | Target | Auxiliary draft |
|---|---|---|
| q4 | Qwen4-35B-A3B NVFP4 safetensors | DFlash2 |
| dense | Qwen3.5-4B Q4_K_M GGUF | None |
| moe | Qwen3.6-35B-A3B UD-IQ4_XS GGUF | None |
| flint | Flint v1.1 NVFP4 GGUF | None |
| inkling | Inkling-2-Mini native directory | DFlash2 |

A draft proposes continuations that the target verifies. Decision requests instead need target scores. In [the decision handler](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/serve/src/decisions.rs), the server obtains the existing engine, constructs question inputs, evaluates logits and converts the relevant scores to probabilities. A predicate can therefore return its probability without generating a paragraph. SystemOne maps a keyed question such as `refund` to a result. Decisions accepts an ordered array of questions. Both use the same target. The score depends on wording, tokenization and weights. Agreement on a refund example establishes consistency on that input and says nothing about calibration over a population.

```mermaid
flowchart TD
    A[Request] --> B{Endpoint}
    B -->|Chat| C[Render conversation]
    B -->|Decisions or SystemOne| D[Encode state and question]
    C --> E[Shared target engine]
    D --> E
    E --> F{Compatible cached tokens}
    F -->|Yes| G[Restore matching state]
    F -->|No| H[Reset sequence]
    G --> I[Prefill remaining tokens]
    H --> I
    I --> J[Target output projection]
    J --> K[Sample and decode for chat]
    J --> L[Score decision alternatives]
```

## Choosing a checkpoint

The supported case is serialized text inference with one CUDA device and one sequence slot. The Spark launcher uses a context capacity of 32,768 tokens. Each profile has its own engine lifetime. Unloading a profile ends that lifetime. This design makes no assumption about a stable client session ID. It compares exact token IDs from position zero.

The simplest implementation would retain the state immediately after the last prompt. This works well for repeated input. When a new message is appended, the template may replace the assistant generation marker. Even if the earlier prompt is a literal prefix, splitting a matrix operation at an arbitrary position can alter floating-point results. The implementation therefore distinguishes two checkpoints.

- A terminal checkpoint retains the final hidden row. Repeated input can apply the vocabulary projection and sampling settings again. No generated answer is stored.
- A complete chunk checkpoint describes a stable boundary in the original cold prefill. A later edit or extension may resume there if every saved token still matches. With 4,096 rows per chunk, 9,534 tokens give two complete chunks and a tail of 1,342. For the 9,554-token follow-up, the server computes 1,362 remaining rows.

For a prompt ending exactly at a chunk boundary one checkpoint serves both roles. With a shorter prompt an identical request can still hit, while a changed prompt may require full prefill. Retaining all boundaries would accommodate earlier edits at the cost of additional state copies and memory.

```text
if scoring mode or draft mode changed
    invalidate previous checkpoints
discard the terminal checkpoint unless its tokens equal the request
discard the boundary unless the request begins with its tokens
restore the terminal checkpoint if present, otherwise the boundary
if neither is present, reset the sequence
for each remaining chunk
    run the target and update any draft context
    save the last complete boundary and the final row as applicable
apply the requested output operation
```

## Which bytes must survive?

Read [Qwen4Cuda](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/qwen4_runner.rs) starting at `checkpoint_regions`. Earlier attention rows and completed sparse index pools remain resident. Copying them all would make snapshot traffic grow with prompt length. Subsequent decode can overwrite several other tensors, so the runner packs those into lazy device allocations using ordered CUDA copies.

- The gated delta network updates a recurrent state and convolution history. Both must return to the selected position.
- The per-layer embedding computation needs its convolution history and the prior token IDs used for lookup. Mapped host staging must remain valid while the transfer reads it.
- The sparse attention indexer has an unfinished tail. Later tokens can modify this partial pool.
- The DFlash2 context rings wrap during continued generation. Chat with drafting requires their saved contents. Scoring skips them.
- The final hidden row permits an exact replay even when no suffix remains. Presence tracking and suffix lookup are initialized for the new generation.

The [CUDA serving adapter](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/serve/src/lib.rs) delegates chat, explicit priming and score evaluation to this runner. In [Flint](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/flint.rs), the existing sliding-window restore requires a nonempty suffix to produce logits. A snapshot at the prompt end therefore helped extensions but failed the repeat test. Saving the state immediately before the final chunk solves the long repeat case using the original checkpoint storage. The other three profiles already reported nonzero hits in the [baseline matrix](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/01-base.txt).

## Testing numerical correctness

The [initial candidate](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/03-candidate.txt) accelerated chat while changing the SystemOne refund likelihood from 0.999968 to 0.992361. The server tried to prime a shared state ending inside a prefill chunk. This changes the matrix shapes when the question is added. The revised runner rounds explicit shared priming down to a full chunk. Short questions can still obtain exact repeats through the ordinary logit path. The final run recovered both baseline scores, including 0.000007 for the unrelated shipping question.

The synthetic CUDA fixture uses a small model with both linear and full attention. Choose 65 tokens at the fixture's 64-row chunk size to leave the smallest possible suffix. Run three generation steps to modify the live state, repeat, change the last token, then reset and recompute the branch. This distinguishes restoring the exact terminal state from restoring the preceding chunk. For scoring, compare the entire vocabulary vector.

An important control emerged during this test. The [second cold pass](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/06-build4.txt) differed from the first even with an explicit reset. One followed chat and the other followed scoring. The maximum absolute logit difference was 0.0028719902. The source of this variation remains open. Comparing cold and primed passes after scoring gave exact equality, as did repeating the original score from its saved terminal state. The [last build transcript](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/08-build5.txt) records the diagnostic alongside the passing test. These measurements support the tested transitions. They do not establish bitwise invariance across arbitrary workloads.

## Reproducing the comparison

Run the [profile launcher](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/01-run.sh) with a release binary and the profile names on the staged Spark. It serializes the tests on port 18677. The [Python client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/01-matrix.py) sends a warm-up, 800 numbered lines and a short arithmetic request, an identical request, a follow-up containing the actual assistant answer, an unrelated prompt, the follow-up again and a late question edit. The unrelated prompt forces a miss before the cold follow-up. Compare the full responses by digest, then compare the structured scores separately.

The table reports one observation per condition from the [five-profile replay](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/09-verify.txt). Each time is in milliseconds from the client initiating the request to its first nonempty text or reasoning event. Elapsed time includes queueing, request processing and streaming. The original service was still resident on the same machine. The shapes and cache counts are useful for diagnosis. Use repeated measurements under isolated load for a throughput ranking.

| Profile | Repeat cached / input | Repeat ms | Follow-up cached / input | Follow-up ms | Same follow-up cold ms |
|---|---:|---:|---:|---:|---:|
| q4 | 9534 / 9534 | 19.901 | 8192 / 9554 | 489.371 | 2943.414 |
| dense | 9216 / 9523 | 157.403 | 9216 / 9541 | 162.594 | 2380.981 |
| moe | 9216 / 9523 | 232.695 | 9216 / 9541 | 234.350 | 2907.567 |
| flint | 6144 / 7220 | 835.996 | 7220 / 7228 | 187.839 | 4092.478 |
| inkling | 6144 / 8040 | 1355.953 | 6144 / 8053 | 1361.739 | 3460.093 |

Run `python3 09-check.py 09-verify.txt` in the ticket scripts directory. All five profiles matched their respective baseline response digests and decision answers. Different tokenizers produce different lengths from identical text. Different models can also answer differently. The relevant comparison is between two executions of the same model on the same input.

## Operating the deployed server

The [installation transcript](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/10-deploy.txt) identifies the binary by its SHA256 and the public code revision `159392e`. The launcher restarted `q4` in the `lunatic-chat` tmux session. The workstation can discover the active profile with `GET http://192.168.0.93:18672/v1/models`. Pi uses `bling/q4`. A client that already sends the full message history needs no new option.

The [post-restart replay](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/11-live.txt) ran against the LAN address from the Spark itself. Cold prefill through first output took 4,298.106 ms on the first long input. The repeat took 14.468 ms. The extended input took 491.253 ms with the matching boundary and 2,810.088 ms after a miss. That is a 5.72-fold improvement on the same extended input. The decision repeat reused 80 of 80 tokens with probability 0.99767 on both calls. With a 31-token writing prompt and temperature 0.9, seed 31 reproduced its sentence on the cache hit. Seed 72 produced a different sentence while reusing the same 31 tokens.

Keep the beginning of a conversation stable. A timestamp inserted at the start, a rewritten system prompt or reordered tool definitions can invalidate the first chunk. A different conversation or a switch to scoring can also replace the retained state. A zero hit after these changes is consistent with the design. A zero hit on the unchanged long replay merits investigation.

## Later

- Quantify how often Pi histories share fewer than 4,096 tokens before choosing a smaller chunk. Smaller prefill matrices may affect both latency and scores.
- Trace the synthetic cold-run difference across workload types separately. The present experiment isolates the cache comparison.
- Extend coverage to tensor parallelism and concurrent slots only after defining ownership and invalidation for shared rows across those configurations.
