---
Title: Concurrent prompt reuse for Qwen4 on DGX Spark
Ticket: GB10-062
Status: active
Topics:
    - architecture
    - intern-guide
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Locate draft buffers and shared proposal state
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Save and restore shared prefix state
    - Path: repo://crates/cuda/tests/tp2_qwen4_hf_parity.rs
      Note: Expand the existing synthetic replay control
    - Path: repo://crates/serve/src/http.rs
      Note: Prepare tokens and report cache hits
    - Path: repo://crates/serve/src/lib.rs
      Note: Schedule and release concurrent requests
    - Path: repo://ttmp/2026/12/14/GB10-062--design-concurrent-prompt-reuse-for-qwen4-on-dgx-spark/scripts/01-checkpoints.py
      Note: Reproduce prefill counts
ExternalSources: []
Summary: A first implementation path for reusing exact prompt state across concurrent Qwen4 chat requests.
LastUpdated: 2026-12-14T20:39:47.529041016-05:00
WhatFor: ""
WhenToUse: ""
---

# Concurrent prompt reuse for Qwen4 on DGX Spark

Two coding agents read the same project instructions. One asks for a patch and the other asks for a test. Their questions differ, but a language model must process the same instructions before answering either question. How can a server do that work once, let the agents continue independently, and still answer each as if it had received its own prompt?

This is a proposed change to `lunatic-local`, a Rust server that runs a language model on the user's machine. Our example uses Qwen4, the model, on one NVIDIA DGX Spark computer. The program uses CUDA, NVIDIA's interface for running computations on the graphics processor (GPU). The approach below changes how the server chooses and preserves input state. A client such as the Pi coding agent continues sending ordinary chat requests.

This guide assumes you can read a function, an array slice and a loop. Start with the small example and work it out on paper. By the end you should be able to identify exactly which GPU data to reuse, decide when to discard it, and write the first test without a GPU. The reference code is the [GB10-061 build](https://github.com/wesen/lunatic-local/tree/159392efdc2f9d110ce442d092974adda6bf95f7), also present in research commit `f5cb7a4`. The new concurrent behavior is a design. The measurements below distinguish existing service results from a simulation.

## 1. What one request computes

A **prompt** is the complete input that the model reads before it produces a reply. In chat, this often includes a system instruction, available tools, prior messages and the new question. A template writes the parts in a precise order with markers identifying each role. A **tokenizer** converts that representation to integers called token IDs. One token might represent part of a word, punctuation or a role marker. The program compares IDs because those integers are the actual input to this model.

Suppose the client sends this body to `POST /v1/chat/completions`. The method and path identify the HTTP operation.

```json
{
  "model": "q4",
  "messages": [
    {"role": "system", "content": "Use the project rules."},
    {"role": "user", "content": "Write a patch."}
  ],
  "temperature": 0,
  "max_tokens": 3,
  "reasoning_effort": "none"
}
```

Here `q4` is the configured name for the loaded model. Its **weights** are the learned numerical parameters shared by every request. The client asks for up to three output tokens to keep this exercise short. Temperature zero asks for greedy selection, which selects the token with the highest score. Sampling at positive temperature instead uses a probability distribution and a per-request random sequence initialized by a seed.

There are two stages of inference, the computation that uses those weights to produce text.

1. **Prefill** processes the prompt. The model computes a numerical vector for each position, called a hidden row. Its last row is enough for the final output operation to compute a score for each possible next token. These scores are called logits. Selecting from them gives the first reply token.
2. **Decode** consumes the selected token at the next position, updates the model's state and selects another token. It repeats until the request ends. Selecting a token and consuming it are separate events.

The computation is causal. A prompt position depends on preceding positions and itself. A later question cannot change what the earlier instructions meant to this computation. A **prefix** is a run of identical IDs starting at position zero. Given the same model and computation settings, a saved state after this run can let us skip processing it again. An identical paragraph in the middle of two otherwise different histories does not have this property.

### Two nine-token prompts

The following integers are invented for arithmetic. They are not the output of Qwen4's tokenizer. We number positions starting from zero. A vertical bar marks a group of rows processed together, called a **chunk**. Here we choose four rows per chunk to fit two full chunks and one remaining token on the page.

```text
position    0  1  2  3    4  5  6  7    8

A          11 12 13 14 | 15 16 17 18 | 19
B          11 12 13 14 | 15 16 17 18 | 29
                                      ^
                      first different position
```

The common prefix has length eight. In Rust, `ids[..8]` includes positions zero through seven, and `ids[8..]` starts at position eight. If the model saves enough state after the first eight IDs of A, B only needs to process ID 29. A still processes ID 19. Copying the state after ID 19 would make the computation of B depend on the wrong question.

A **checkpoint** here is a record that lets the program resume after a particular number of input tokens. It includes the token identity, saved values that later work may overwrite and access to earlier values that remain unchanged. It lives in the running server. It has a different purpose from a model checkpoint on disk, which supplies the learned weights at startup.

```text
                      start
                        |
            process shared IDs 11 to 18
                        |
                checkpoint at 8
                 /           \
          A consumes 19    B consumes 29
                 |             |
           A selects a1   B selects b1
                 |             |
           A consumes a1  B consumes b1
```

The letters `a1` and `b1` name first reply tokens. Each request has consumed nine positions when it selects that token. Its next write belongs at position nine. A counter initialized to the number of newly computed rows, one for B, would cause the next decode step to overwrite the beginning of B's history.

## 2. How concurrent conversations occupy the machine

A **slot** is a numbered set of buffers reserved for one evolving sequence. A buffer is a region of memory holding numbers. The model weights are shared, but two agents need separate writable state once their inputs differ. A **batch** is a group of operations performed together. The server can process one decode step for several active slots in one batch, even if those conversations have different lengths. A slot number is stable while the request runs. A batch row is temporary.

Consider two slots. In the first **admission wave**, the worker takes A and B from the waiting queue and assigns both to free slots. A receives slot 0 and B receives slot 1. A finishes first. B may now occupy row 0 of the next batch while its data still lives in slot 1. The worker must pass the slot numbers alongside the rows. Using the row number as the physical slot could mix two agents' histories.

```text
point in time       row 0       row 1      idle slots
A and B active      A -> 0      B -> 1     none
A finishes          B -> 1      absent     0
C joins             B -> 1      C -> 0     none
```

The context window is the maximum length available for the prompt and generated continuation in a slot. It is independent of the chunk size. A 32,768-position slot can process a prompt through multiple 4,096-row chunks. Extra slots enable more active calls. A single slot can still accept several waiting requests over HTTP.

### Three different opportunities

- **Within a reply**, the runner keeps previously computed data available for the next decode step. This already works.
- **Within one admission wave**, the existing native Qwen4 batch path groups completely identical prompts. It processes one leader, copies its state for followers and can sample separately. A and B above differ by one ID, so that comparison fails.
- **Between different prompts or separate waves**, the new design chooses an available checkpoint and processes only the remaining suffix. We need to keep the saved state alive after the previous reply finishes. This is the missing capability for concurrent agents.

Start with one trusted group of clients, one server process, one loaded native Qwen4 target on one GPU, and text requests eligible for the existing CUDA generation queue. The first implementation covers ordinary greedy and sampled chat, including tool definitions rendered as text. Use the engine's effective context capacity. The current multi-slot admission check requires a nonempty prompt, a positive output budget and `ids.len() + 2 < slot_ctx_cap`. The worker also observes cancellation and receiver closure.

Each client submits its complete history. A client-supplied session name is unnecessary and would be insufficient evidence of a token match. A restart or a model switch discards the resident state. Prefix timing and hit counts can reveal whether another request used a prefix. Keep sharing within one trust domain. Separate processes provide isolation when clients do not trust each other.

## 3. Follow a request through the current repository

The **host** is the Rust program executing on the CPU. The **device** is the GPU executing numerical operations. The Spark shares physical memory between them, but they still have distinct execution schedules and memory access rules. Start at the host. The component deciding who may write a slot is several function calls away from the code copying device memory.

### From a chat body to a waiting request

In `crates/serve/src/http.rs`, `chat_completions` parses the body and creates a `GenReq`, a description of generation options and messages. `prepare_prompt` calls `render_qwen4_tokens` in `crates/serve/src/qwen4_chat.rs` for this model. The result includes the final IDs and stop tokens, which tell the server when to end a reply. Tool ordering and reasoning settings can change the rendered IDs. Match only after this step.

`enqueue_prepared` connects the request to the worker. A channel lets one side send token IDs while the other side waits for them. A shared counter stores how many prompt tokens were reused. The HTTP side retains a `Job` and the receiving end. The queue gets a `QueuedGenReq` with IDs, options, a cancellation flag, the sending end `tx` and a reference called `cached_out` to that same counter.

```text
client
  |  messages and options
  v
chat_completions -> prepare_prompt -> enqueue_prepared
                                       |           |
                           QueuedGenReq |           | Job
                                       v           v
                                      queue       HTTP writer
                                       |           ^
                                       v           |
                                     worker -------+
                                       token channel
                                and shared hit count
```

A streaming response sends individual events as text becomes available. Request `"stream": true` and `"stream_options": {"include_usage": true}` to obtain the final usage event. A nonstreaming response collects the tokens first. Both use the same per-request counter. In the toy example B's proposed usage fragment would be

```json
{
  "prompt_tokens": 9,
  "prompt_tokens_details": {"cached_tokens": 8}
}
```

The input length stays nine. Eight means eight model input positions were reused. It is neither a byte count nor the number of generated tokens.

### From the queue to CUDA

In `crates/serve/src/lib.rs`, `drain_generation_queue` owns admission. The queue lock protects the list of waiting requests. A separate engine mutex gives one worker exclusive access to the inference engine while it schedules GPU work. The HTTP handlers can keep accepting requests without acquiring the engine mutex. Continuous batching means that new requests may enter between decode iterations as slots become available. It does not imply that a long prefill runs simultaneously with decoding.

There are two routes to inspect.

1. With one slot, or an isolated greedy request even when more slots are configured, the worker can call `chat_tokens_with_opts`. The native model uses `Qwen4Cuda::chat_stream`. Its cache switch currently requires one slot and no tensor-parallel endpoint. Tensor parallelism splits a model across devices.
2. In the continuous CUDA branch, the worker builds `free_slots` and `active`. It currently pops a slot for each admitted request, resets it, then calls `prefill_ragged_slots`. Ragged means prompts can have different lengths. The returned vector contains one first token per request. A `CudaSlotState` holds the physical slot, current token, position, sample settings and output channel during decode.

The server's `CudaGraph` enum directs these operations to the correct backend. Its `Qwen4Hf` variant is the native directory loader used here. Other variants include a separate implementation that loads GGUF weight files. An edit to that implementation alone would leave this route unchanged.

**Find the first missing connection.** Search for `cached_out` in the queue worker. The single-request path stores the count returned by the engine. The CUDA batch path sends first tokens without a corresponding store. A zero in today's batched usage field can therefore coexist with a real copy of an identical prompt. Changing the counter alone would leave the unconditional reset and the missing lookup in place.

## 4. What must survive a reply?

The central engineering question is whether we can restore the state at eight after A has already decoded further. To answer it, examine what changes when a model consumes one token. The Rust types and functions in this section live in `crates/cuda/src/qwen4_runner.rs` unless a different file is given.

### Data that grows with the sequence

An attention layer computes a query for the current position. It compares that query with keys for earlier positions and combines their values to obtain information about the earlier text. Retaining the keys and values avoids recomputing them. The resulting arrays form the **KV cache**. In this runner earlier rows remain in the slot while later positions are appended.

Qwen4 also uses a sparse attention index. It helps choose earlier positions to consider when the prompt is long. On the installed model, four raw index keys form one compressed entry, called a pool. The index keeps completed pools plus a rolling buffer for recent raw keys, called the tail. The pool size and the prefill chunk size are separate parameters. Their equality in the toy example is incidental.

A small numerical value stored with limited precision often needs a scale to recover its magnitude. The model stores both data and scales for its eight-bit floating point (FP8) KV representation and for its compressed pools. If a checkpoint covers nine tokens, positions zero through eight have nine KV rows, two completed pools and one raw key toward the next pool. Copying three complete pools would include data beyond the checkpoint. Copying two without the saved tail would lose the start of the third.

Inspect `q4_qsa_prep_append` and `q4_qsa_pool_update` in `crates/cuda/cu/qwen4_qsa.cu`. The first writes raw index keys at positions modulo the tail capacity. The second writes a pool only when its last key arrives. This is why complete earlier pools can remain in place, while the tail needs a snapshot. A snapshot is a copy of the values as they were at the chosen position.

### Data that changes in place

The model also contains layers where retaining earlier KV rows is insufficient. A recurrent layer updates a fixed-size numerical state each time it consumes input. Once ID 19 has updated that state, feeding ID 29 into it would extend A instead of starting B's branch. Saving the state at eight is essential.

| What to preserve | Where to look | Why it matters |
|---|---|---|
| Gated DeltaNet recurrent matrices and recent convolution inputs | `gdn`, `ssm_state`, `conv_state` | A convolution combines a small window of nearby inputs. Later rows replace that history. |
| Per-layer embedding history | `ple_hist` and `ple_prev` | The embedding lookup uses the previous token IDs on the host and history on the device. |
| Sparse index tail | `idx_k_tail` | Later writes can wrap onto old positions. |
| Last hidden row | `mixed_bf16` | On an exact repeat there is no new row from which to compute logits. |
| Draft context | `k_rings` and `v_rings` in `qwen4_dflash2.rs` | The draft model has its own limited window of recent keys and values. |

A ring is an array whose writes wrap back to the beginning after the last element. DFlash2 is a smaller **draft model** that proposes possible next tokens. The target checks those proposals. This is speculative decoding. Saving draft context lets the draft resume at the same input position as the target. The request's sampling seed, stop criteria, presence penalties for generated tokens, output channel and cancellation state belong to its new generation. Never inherit those from the source conversation.

### Read the existing checkpoint implementation

The current `PromptCache` owns two `PromptCheckpoint` records. Each can hold IDs, previous host token IDs and a packed device buffer assembled from the regions above. The KV rows and completed index pools remain in their original slot. The checkpoint consequently depends on that slot. Copying just the packed buffer to an unrelated slot cannot restore the prompt.

- `boundary` describes the last complete prefill chunk. It may serve a new input beginning with all the saved IDs.
- `end` describes a final incomplete chunk. It may serve a repetition of exactly that prompt. If the prompt ends on a full chunk, the boundary can serve the repeat.
- `prefill_body` visits chunks in order and saves those records. `begin_prompt` and `PromptCache::lookup` restore a compatible record or reset. The current lookup also **mutates** the cache, clearing incompatible IDs. It cannot be used to compare several possible owners without changes.

The restriction on incomplete chunks preserves how rows are grouped in the numerical operations. Changing the number of rows in a matrix multiplication may select a different kernel or change how floating-point sums are grouped. Tiny differences can affect token selection. For example, extending a nine-token prompt to ten with a four-row chunk should process groups of 4, 4 and 2. Resuming after nine would instead use 4, 4, 1 and 1. Resume after eight and process both remaining rows together.

### What has already been measured

[GB10-061's deployed replay](https://github.com/wesen/lunatic-local/blob/f5cb7a4/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/11-live.txt) used a single slot on the Spark. The client timed the interval from submitting the HTTP request to the first nonempty text or reasoning event.

| Single-slot request | Input | Reused | First output |
|---|---:|---:|---:|
| First long input | 9,534 | 0 | 4,298.106 ms |
| Same input | 9,534 | 9,534 | 14.468 ms |
| Follow-up | 9,554 | 8,192 | 491.253 ms |
| Same follow-up after an unrelated prompt | 9,554 | 0 | 2,810.088 ms |

The follow-up used two complete 4,096-row chunks. Its last 1,362 rows still needed computation. The final two rows of the table compare the same input. Each figure is one observation. The test establishes that this state pattern is useful on one slot. It gives no measured multi-slot speedup.

## 5. Design the smallest useful extension

First keep a checkpoint history on each slot. Then allow another slot to copy a saved prefix. These are separate milestones because a same-slot restore can keep all earlier rows in place. A cross-slot restore must make the destination independent before either request continues.

### Milestone A. Keep state with its physical slot

Move the current checkpoint ownership from the single runner field to the slot lifetime, for example by adding a `PromptCache` member to `SeqSlot`. Make every state helper take the slot explicitly. Use the same helper for slot zero in single-slot mode. The existing free list is recreated each time the worker enters the batching loop. A cache placed in that list would disappear whenever the queue drained.

An idle slot can hold useful data. An active slot is one the worker is still generating into. With only local reuse, search idle slots for the longest eligible match. Prefer an exact hit when possible. If no slot matches, use an empty slot first, then the idle slot with the shortest recorded prompt, then the lowest slot number. This deterministic fallback needs no clock. It may discard a frequently used short history. Compare against recency-based replacement only if observed workloads justify that extra state.

Consider a second wave. B returns first with the same nine IDs. A returns with its original nine followed by another ID. Both previous replies have completed.

```text
request        slot 0 offers   slot 1 offers   selected
B repeated          8               9          1, exact
A extended          8              busy        0, boundary
```

B projects the restored final hidden row and chooses its first token using the new request's options. A consumes ID 19 and the new ID together. The worker has recomputed two rows out of nineteen. Assigning by arrival order alone could put both agents in the wrong slots. No client needs to know which slot it used last time.

### Milestone B. Copy a saved prefix to another slot

Now allow a request to use the best eligible record on any slot, including one still generating. A source can be active only if we read an already published checkpoint and the earlier rows it protects. A **published** record is one for which the worker has finished the necessary writes and made the match visible to admission. A destination must be idle and then reserved exclusively for this request.

Return to the first wave. A has reached position nine and selected `a1`. B needs the state at eight. The existing `clone_seq_slot(dst, src)` reads the *live* position and mutable state of A. That is correct for an identical prompt immediately after prefill. It would copy A's ID 19 into the computation for B. Changing just the number of KV rows copied would still leave the wrong recurrent state.

```text
A, slot 0                                B, slot 1
----------------------                   -----------------
KV rows [0,8)          ----- copy -----> KV rows [0,8)
completed pools [0,2)  ----- copy -----> two pools
saved state at 8       ---- restore ---> mutable state at 8
live state at 9        stays with A      consume ID 29
                                         select b1
```

The notation `[0,8)` means start at zero and stop before eight. Factor the KV and completed-pool copies out of `clone_seq_slot` into a length-bounded helper. Keep the original live-clone operation for identical prompts whose leader has just finished prefill. A retained historical match uses the bounded helper plus the checkpoint snapshot. In both cases the destination owns its new state. The source may later be evicted without affecting the destination.

### Eligibility and selection

The engine owns one set of loaded weights and one set of numerical options. Keep records inside that engine. Rebuilding it naturally invalidates them. Within its lifetime, match the operation mode and draft eligibility, then compare actual IDs. A digest could eventually narrow the search, but comparing token slices works with the existing bounded number of slots and avoids a second structure to invalidate.

For a new prompt `p` and a saved length `k`, a full boundary can be used when `p.len() >= k` and `p[..k]` matches. A terminal-only record additionally requires equality of lengths. An empty record offers nothing. A **hit** means a usable state was actually restored. `peek` below is a new read-only operation. It must not clear entries while probing.

```text
admit(p, free, remaining):
    offers = all compatible published records
             whose token rule accepts p
    if local-only milestone:
        exclude owners outside free

    choose longest offer, prefer an idle owner
    break remaining ties by lowest slot number
    if chosen owner is idle:
        dst = chosen owner
    else:
        dst = least costly idle replacement
    remove dst from free

    if no offer:
        reset just dst
        k = 0
    else:
        k = chosen length
        restore chosen state into dst at k

    prefill p[k..] starting at absolute position k
    record useful checkpoints during that work
    select first output from the final hidden row
    return (dst, first output, k)
```

Process the oldest eligible requests first. Compare and commit one leader assignment at a time, with the engine mutex held. A candidate is a short-lived description such as `(owner, kind, k)`. Keep borrow scopes short in Rust. Extract the numbers from the immutable search, end that borrow, then enter the mutable execution step. There is no unlocked interval in which a different worker can replace the selected source.

This is a greedy policy. A cold request can evict the history that the next request would have used. It is simpler than maximizing total hits across a wave, which has to resolve competing donors and destinations. Retain the existing exact-duplicate grouping in input order. Reserve a distinct destination per follower, clone before the leader decodes, and scatter results back by the original request indexes. A follower receives its own sample and counts its full prompt as reused. A follower with its own longer-lived matching record may sacrifice that record under this policy. The priority is a single computation of each duplicate prompt.

## 6. Save the point where conversations separate

The earlier example deliberately placed the difference just after a chunk boundary. A normal prompt may have several chunks of private work after the shared text. The last complete chunk may already contain a different question. Selecting a shorter prefix length from the IDs alone cannot recover an earlier recurrent state.

Imagine four agents in one admission wave. They share 20,000 input positions and then add 2,000, 3,000, 1,000 and 4,000 positions respectively. Computing all four independently processes 90,000 rows. An ideal split at 20,000 would process 30,000. That split is unavailable under the complete-chunk rule for either chunk size below.

With chunks of 4,096 rows, A's last complete boundary is at 20,480. It includes 480 private rows. All the other agents diverge before it. The best eligible common position is 16,384. During A's prefill, save an additional snapshot there while that state still exists. We call this optional record the **fork checkpoint**, meaning the saved state from which the other histories may continue separately.

```text
0            16,384      20,000   20,480    22,000
|---------------|-----------|--------|---------|
A               save        |        save      end
B               restore ----+---- different suffix
                            |
                    first different ID
```

Compute the length of the longest matching prefix with each *remaining distinct prompt in this admission wave*. Round each length down to a multiple of the actual chunk size. Select the largest such length that the pass will cross before its final full boundary. At most one additional snapshot per slot bounds the extra storage. Choosing the deepest useful position can serve fewer peers than choosing a shorter, more popular prefix. This policy is a starting point to measure.

```text
last = floor(len(p) / chunk) * chunk
fork = absent
for peer in remaining:
    common = count matching IDs from position zero
    cut = floor(common / chunk) * chunk
    if restored_length < cut < last:
        retain the largest such cut as fork

for each new chunk ending at position n:
    if n == fork: save optional shared state
    if n == last: save boundary
    if n == len(p) and n != last: save terminal
```

There is no extra prefill pass to recover a missed cut. When restoration itself supplied the last full boundary, keep that record or install an independent copy in the destination before the suffix changes the state. On a full repeat, retain the restored terminal or aligned record. Drop incompatible records before reusing rows. A simple initial rule retires the previous optional fork after each new admission to that slot, after any selected restore has consumed it. If the new wave requests no earlier point, it gets no new fork.

### Reproduce the experiment without a GPU

From the [GB10-062 ticket](https://github.com/wesen/lunatic-local/tree/gb10-research/ttmp/2026/12/14/GB10-062--design-concurrent-prompt-reuse-for-qwen4-on-dgx-spark), run `python3 scripts/01-checkpoints.py`. The script represents each invented token by a byte. The policy uses equality only. Each request remains active until all four are admitted. The second wave reverses their order and appends one token to each original input. The word `rows` refers to the number of token positions that require forward computation.

| Chunk | Policy | First wave rows | Follow-up rows |
|---:|---|---:|---:|
| 4,096 | Always cold | 90,000 | 90,004 |
| 4,096 | Local only | 90,000 | 8,084 |
| 4,096 | Other slots, last boundary only | 90,000 | 8,084 |
| 4,096 | Additional fork | **40,848** | **8,084** |
| 2,048 | Always cold | 90,000 | 90,004 |
| 2,048 | Local only | 90,000 | 3,988 |
| 2,048 | Other slots, last boundary only | 90,000 | 3,988 |
| 2,048 | Additional fork | **34,704** | **3,988** |

For 4,096 rows per chunk, subtract three copies of 16,384 from 90,000. This leaves 40,848. On the follow-up each agent can start from its own position 20,480. Subtract four copies of that length from 90,004. This leaves 8,084. The first wave benefits from cross-slot sharing. The second benefits from keeping each agent's own progress.

All 24 orderings of the first wave give the same totals for the fork policy in this symmetric example. Altering the first ID in each prompt removes the common prefix. Running A alone, then bringing B in after A has passed the useful point also misses if A saved only 20,480 and its end. This is a cost of deciding what to save using only visible demand.

The two chunk sizes come from the native server's defaults on a single large GPU. `crates/serve/src/lib.rs` selects 4,096 up to a context of 65,536 and 2,048 above that for this device, unless overridden. Smaller chunks can expose better reuse positions and also change kernel efficiency. No GPU latency or prediction quality follows from these Python counts.

## 7. Make the GPU state transitions precise

### Publication and lifetime

Distinguish the state of the request from the state of its checkpoints. A request can finish while its prompt is still useful. A slot can be generating while its immutable prompt checkpoint remains readable. The worker owns all changes to those records. Publish only after the saved values correspond to the recorded IDs.

```text
idle, with or without a record
       |
       | worker reserves destination
       v
restoring or prefilling, unpublished work
       |
       | finish copies and first-token computation
       v
active, prompt record available for reading
       |
       | stop, output limit or disconnect
       v
idle, completed prompt record may survive
```

CUDA operations submitted to the same **stream**, an ordered sequence of GPU work, execute in the required order. The CPU can continue before they finish. A mutex serializes host decisions, but it cannot by itself establish GPU completion. Use the runner's existing stream for checkpoint copies, forward passes and projection. Initially reuse a synchronization point before publishing the record. The host may consume the first sampled token only once its device result is ready. Confirm that followers' copies are also complete before publishing them. If a later optimization moves copies to other streams, add explicit completion dependencies before reusing source or destination memory.

An active donor retains its published input rows while decode appends beyond them. Read its saved snapshot and earlier rows only between completed worker steps. Never restore into a busy slot. Do not let a new reservation reuse the donor storage until the copy is complete. If the runner cannot establish these conditions for a path, exclude that donor and prefill normally. This does not require a second worker or a global lock for a directory of prefixes.

### A short implementation reference

All names in the following sketch are proposed, except the existing `PromptCheckpoint` and `SeqSlot` types. A request index associates an answer with its original place in a wave. A slot index selects device storage. They are different numbers.

```text
RecordKind = Boundary | End | Fork

Offer
    owner_slot
    kind
    length

Admission
    request_index
    slot
    first_token
    reused_tokens

SeqSlot
    existing live tensors and position
    prompt_cache
        boundary, end, optional fork
        operation mode, draft mode
```

Keep the free-list policy in the worker and the token matching and device operations in the native runner. One workable interface is for the worker to pass the available slot numbers and the ordered requests to a Qwen4 admission method. The runner selects among those numbers using the rule in section 5 and returns the actual assignments. The worker verifies the results against its free list and removes each assigned destination before sending tokens. The runner needs its own shrinking view during the call so it never assigns the same destination twice. Holding the engine lock across this call keeps the two views consistent.

For the existing other CUDA backends retain their fixed assignments, resets and ragged prefill. Keep their current return contract where other callers depend on it. Extend the serving dispatch where it already distinguishes `CudaGraph::Qwen4Hf`. Avoid generalizing the new checkpoint layout to Inkling or GGUF. They have different sets of mutable tensors.

### Copy exactly the prefix

`copy_dtod_async` in `crates/cuda/src/runtime.rs` queues a device-to-device byte copy. For a remote hit of length `k`, first retire the destination's obsolete metadata. Copy the protected data described below and unpack the donor's saved mutable state into the destination. For a local hit, skip the first group of copies. Preserve the selected record until unpacking has finished.

- For each attention layer, copy `k` rows from each of `k_cache` and `v_cache`. Each row uses `qsa_kv_dim()` elements, with one byte per FP8 element or two per 16-bit element. Copy the corresponding scales in FP8 mode.
- Copy `floor(k / indexer_compress_ratio)` complete index entries and their scales. In `idx_k_pool_and_sc` the scale region starts at `max_pools * indexer_head_dim` bytes, using allocated capacity. The number of live entries determines how many scales to copy.
- Unpack the hidden row, per-layer history, recurrent and convolution state, index tails and relevant draft rings. Restore the previous IDs on the CPU and set `slots[dst].pos = k`. Use `k` instead of the live position of the donor.
- Clear only the destination's generated-token presence information. Rebuild its suffix lookup history from the full request exactly once. The suffix lookup tracks recent token patterns used to propose continuations. Preserve the request's own seed, sampling rules, output limit and stops.
- Run `prefill_body` on `ids[k..]` with the full prompt available for checkpoint identity. On an empty suffix, use the restored hidden row directly. Apply the ordinary output operation and return the actual hit with the new first token.

The hidden row lives temporarily in shared working memory, called **scratch**. The next prompt can overwrite it. Finish sampling the current prompt and its identical followers before reusing that scratch. In particular, `prefill_ragged_slots` currently calculates the leader row using the length of its last chunk. After an exact restore the row sits at the beginning of scratch. Return the actual row address from the prefill or restore operation. Recomputing the old offset can sample stale data.

### Eliminate slot-zero assumptions

Read `checkpoint_regions`, `save_prompt`, `begin_prompt`, `prefill_first` and `reset_seq_slot` as a unit. They currently rely on slot zero, a single cache, or both. Give each helper the chosen slot and use that slot for both the host history and the device buffers. `PromptCache::lookup` clears identities during a miss. Split it into read-only selection and mutation of the selected destination.

`Qwen4DFlash2` allocates one key ring and one value ring per draft layer, each holding slices for all draft slots. With one slot, copying an entire ring is correct. With more, the slice length in bytes is

```text
window positions * KV heads * head dimension * 2
slot byte offset = physical slot * slice length
```

The factor two is the size of a 16-bit element. Use the configured draft dimensions, just as `clone_seq_slot` does. Restoring a whole allocation could overwrite unrelated agents. Likewise, `Qwen4Cuda::reset` calls the draft's global `reset`, which zeros every ring. Use a slot-local reset on an ordinary miss. A full runner reset must invalidate every record whose underlying storage it changes.

There is also a shared draft vocabulary shortlist, a subset of candidate tokens updated by `note_tokens_async`. It is distinct from positional ring contents. Keep the existing prompt update for each distinct leader, including a full hit, in the same order as cold admission. Do not roll this shared object back to the state of a donor. Check with controlled cold and warm sequences, because a proposal can depend on execution history.

### Protect the existing decode behavior

Greedy batches may use `step_batched_spec_slots` when `can_batched_spec` permits it. A regular batch calls `step_batched_slots`. The current speculative check includes the number of active slots, their draft capacity and remaining space below the sparse index budget. The installed Qwen4 has a budget of 2,048 positions. A long prompt can still reuse prefill while falling outside this batched speculative path.

When sampled and greedy requests mix, or a batch shrinks to one, ordinary decode can advance target state without advancing all draft history. Audit every transition back into speculation. Track draft validity per active sequence and keep that sequence on the ordinary path until the needed draft state is known current. The simplest conservative policy is to disallow speculative re-entry for that sequence after an ordinary step unless its rings were also advanced. Do not change sampling to manufacture a hit.

## 8. Connect admission to observable behavior

### Use the selected slot on every route

A correct GPU implementation can still appear broken if one request takes an unexpected route. For a native Qwen4 server configured with multiple slots, direct eligible text requests through the same admission logic even when one greedy request is alone. This avoids a global reset and permits later arrivals to join. A consequence is that a lone request may lose the specialized single-stream draft algorithm. Measure that change explicitly. Keep the actual single-slot server on its current fast path.

Preserve the queue's request boundaries. Before removing a waiting item into a text batch, check that it belongs in that batch. If the next item uses another supported path, stop adding text requests, let active work finish and return to dispatch. Scoring requests such as `/v1/decisions` use the same engine under its mutex. They can reset slot zero and shared draft state through `eval_logits`. As a first policy invalidate all affected cache identities before such a global operation. Do not offer a chat checkpoint to a scoring call.

Map each returned `Admission` by original request index. Confirm the assigned slot is available, then store `reused_tokens` in the corresponding `cached_out` with release ordering before the first send or early stop. The HTTP writer loads that shared value with acquire ordering, the existing paired operations used to publish and observe the count. A single runner-wide last-hit field cannot report a batch where A hit zero and B hit eight.

```text
for each admission in original request order:
    job = requests[admission.request_index]
    publish hit count to job
    if cancelled, closed or first token is a stop:
        release destination after device work
    else:
        send first token to this job
        if send failed or generation limit reached:
            release destination after device work
        else:
            add active state using assigned slot,
            pos = full input length, emitted = 1,
            correct next seed and this job's channel
```

Carry the cancellation flag into `CudaSlotState` alongside the channel. Recheck it at step boundaries and while delivering a speculative group. A channel accepting an ID means the server queued the output. It does not prove the client received it. If a client disconnects during a copy, let the worker finish the device dependency before releasing the slot. A completed prompt record may remain useful. Never publish a partial snapshot or treat undelivered generated output as the next user's history.

An optional checkpoint allocation can be skipped as the existing `save_prompt` does. If the worker cannot retain a checkpoint, leave that record unavailable. If a CUDA transfer fails, do not advertise the destination as a hit or continue decoding from it. Use the existing worker's device-error handling, retire uncertain records, and complete or abandon pending work before reuse. In the first implementation, test this decision with injected failures in the host-side planner and copy path.

## 9. Understand the memory and latency trade

The installed target uses ten sparse attention layers. Each layer has two KV heads, each with 256 elements, so a key row has 512 values and a value row has another 512. For this FP8 layout, the additional KV scales take eight bytes per layer per position. Each completed four-token pool adds 128 bytes and a two-byte scale. For a length `k`, one cross-slot copy of growing state therefore transfers approximately

```text
per layer = k * (512 + 512 + 8)
          + floor(k / 4) * (128 + 2)
all layers = 10 * per layer
```

At `k = 16,384` this is 174,407,680 bytes, about 166 MiB. Three followers require about 499 MiB of such copies, in addition to mutable snapshots. This is a byte count. A real transfer also consumes memory bandwidth and launch time. Compare the time to copy and restore with the prefill time saved, especially when many agents share a short prefix.

Four slots with 262,144 positions each would allocate approximately 10.4 GiB for the growing state alone. One GiB is 1,073,741,824 bytes. Separately budget model and draft weights, fixed per-slot state, the snapshot buffers, scratch, any host mappings and other processes. Use the actual byte lengths from `checkpoint_regions` after slicing draft rings. The proposed three records per slot are allocated lazily. Include the high-water mark when all records are populated. Device memory estimates cannot establish usable context or response quality. Confirm the effective capacity in `GET /v1/models`.

A simple scan over resident records keeps token matching and ownership together. The runner caps the number of slots at 64. At four slots the proposed limit is twelve records. Measure the CPU cost of comparing long equal prefixes before adding a radix tree, a data structure that indexes shared initial runs of IDs. A tree would still need to locate a valid checkpoint at the requested position.

Copying lets each slot keep the contiguous arrays the existing kernels expect. Physically sharing those rows would require tracking which requests still reference each block, allocating private storage on a write and teaching the kernels to read through a block mapping. That would save storage for repeated prefixes. It would still require snapshots of the recurrent state. Begin with bounded copies and existing kernels.

## 10. Implementation sequence and acceptance tests

### Start with a test you can write today

Find `native_qwen4_prefix_tracks_only_live_tokens` in the runner. It tests the current metadata without needing actual model weights. Put a new test next to it. Populate slot 0 with A's eight-token boundary and nine-token end, and slot 1 with B's corresponding records. Ask for B first and check that the planner chooses slot 1 without modifying slot 0. Reserve slot 1. Extend A and require an eight-token hit on slot 0. Inspect the IDs before and after the lookup. This catches an accidental call to the destructive lookup even when the chosen answer happens to be right.

Keep the work in independently reviewable changes. Each milestone should have a separate implementation ticket with a benchmark record.

1. **Local reuse.** Introduce slot-owned records, immutable lookup and the assignment result. Implement local restoration, route both isolated and grouped native text admission through it, and publish per-request usage. Keep existing identical-prompt grouping. Test crossed arrival order and an empty queue between turns. Ship only after verifying that no other slot changes.
2. **Cross-slot reuse.** Extract the bounded row copy, restore from a published snapshot and save the additional fork where the new prefill actually visits it. Add tests for a donor that continued decoding and a late client whose branching point was never saved. Keep local reuse measurable as a control.
3. **Workload qualification.** Compare the same serving build with reuse off, local reuse and sharing. Hold weights, draft, slot count, capacity, chunk size, prompt IDs, order and seeds fixed. Test the intended deployment profiles separately before changing client or server defaults.

### Test the numerical state on the GPU

`crates/cuda/tests/tp2_qwen4_hf_parity.rs` contains `native_prompt_restore`. Despite the filename, this test opens a single native GPU runner using a generated small model. Its prompt has 65 positions at a chunk size of 64. The last position is the smallest possible partial chunk. It gives you an existing control for the last-row and restore paths. Run the baseline from the checkout root on a CUDA-enabled build machine.

```bash
cargo test --release --locked -p cuda --features cuda \
  --test tp2_qwen4_hf_parity native_prompt_restore \
  -- --nocapture
```

The test can return early if CUDA initialization fails or no device is available. Check for the printed post-chat versus post-scoring diagnostic and verify the device. In new tests record the selected device, effective slot count, prompt lengths and number of numerical comparisons. Use a dedicated process for multi-slot configuration so parallel tests cannot change the slot count midway through another fixture.

Compare cold and reused execution at the same physical slot and batch shape. First compare two cold runs after the same preceding work. Then repeat with reuse and compare every logit before sampling. Where the cold reference is stable, require exact equality for the controlled replay. Otherwise locate the first differing layer and record the cold variation before drawing conclusions. The earlier [synthetic run](https://github.com/wesen/lunatic-local/blob/f5cb7a4/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/08-build5.txt) observed a maximum absolute cold logit difference of 0.0028719902 across *different* preceding workloads. That observation is not a tolerance for future tests.

Add cases whose expected outcome follows from the operation being tested.

- **Boundary and terminal.** Try lengths one below, at and one above a chunk boundary. Repeat, extend and edit at the first private ID. Choose a nontrivial last row to expose stale scratch offsets.
- **Pool completion.** Restore just before and just after a group of four keys completes. Inspect both the compressed data and its scales. Run past the tail's wrap point.
- **Interference.** Advance A beyond its published state, admit B from A, then continue A. Compare A with its uninterrupted control. Repeat with physical slots exchanged. Include a draft-enabled real model to exercise ring wrap.
- **Sampling and lifetime.** Try identical prompts with different seeds, a one-token output budget, stop at the first token, disconnect during prefill, a scoring call between waves and a new worker after idle. Compare seeded results against the corresponding cold request. Different seeds may choose the same token.
- **Negative controls.** Edit the first token, switch the engine, disable a checkpoint allocation and request an earlier position that was never retained. A hit requires both matching IDs and live state.

### Measure the actual service

Reuse the request construction in GB10-061, `scripts/01-matrix.py`, and the concurrent scheduling examples in GB10-037, `scripts/01-http.txt`. The first is a sequential client. The second is a recorded trace. A new concurrent harness must start independent clients together and also admit a late request during generation. Give each request a distinct marker in its private suffix. Never use another user's real conversation as test data.

Record arrival, assignment, first visible text or reasoning event, completion, prompt length, reported reused length, rows actually executed, copied bytes, selected physical slot and completion digest. Include queue wait and prefill duration separately. A copy that saves prefill work can still delay an existing stream because the worker processes admissions between decode steps.

- Run A and B independently, together, in reverse order and after a complete drain. Compare a repeated prompt, an extension, an early edit and an unrelated prompt.
- Check that the sum of reported hits agrees with the avoided rows for admitted successful requests. A same-wave follower counts as reuse even if no older request contributed.
- Compare first-output latency, per-client gaps during decode, total output tokens divided by wall time, and peak memory. Use repeated paired runs, report the distribution and retain raw samples. A high aggregate decode rate alone cannot establish responsive agent sessions.

For the first deployment decision, require correct histories and usage before considering speed. If the copy policy saves rows but increases interactive delay, keep the local-only configuration while measuring the copy and queue costs. The existing single-slot build and configuration remain the operational fallback.

## 11. A source map for the first change

Read in this order. Paths below are relative to the repository root. Search for the symbols because line numbers change between revisions.

1. `crates/serve/src/http.rs` — `prepare_prompt`, `enqueue_prepared`, `chat_completions` and `sse_openai`. Find the request IDs and follow the same usage counter from creation to output.
2. `crates/serve/src/lib.rs` — `QueuedGenReq`, `drain_generation_queue` and `CudaGraph`. Mark where a request obtains a destination and every place the worker releases it.
3. `crates/cuda/src/qwen4_runner.rs` — `SeqSlot`, `PromptCache`, `checkpoint_regions`, `begin_prompt` and `prefill_body`. Identify the state that depends on a specific owner and the values that must be copied.
4. In the same file, compare `prefill_ragged_slots`, `clone_seq_slot`, `step_batched_slots` and `can_batched_spec`. Annotate each use of a row number versus a slot number.
5. `crates/cuda/src/qwen4_dflash2.rs` and `crates/cuda/cu/qwen4_qsa.cu` — check ring offsets, shared draft state and completed-pool indexing against the copy plan.
6. `crates/cuda/tests/tp2_qwen4_hf_parity.rs` — extend the existing fixture after the planner passes the two-prompt paper example.

## Later

- **Physical KV sharing.** Revisit if measured copy traffic or slot capacity makes contiguous private storage too expensive.
- **Multiple independent trust domains.** Introduce explicit isolation before permitting shared state across unrelated clients.
- **Other model families and tensor-parallel execution.** Map their actual mutable state and device ownership before reusing this design.
- **Long-context rollout.** Validate retrieval and prompt latency at the intended window separately from concurrent admission.
