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

You can work through the first example with arrays and loops. Implementing the Rust changes also requires ownership and borrowing. An owner controls a value's lifetime. A shared borrow lets a function inspect it, and an exclusive borrow lets one function change it. We will use that distinction to separate choosing a request's destination from writing it. Start with the small example and work it out on paper. By the end you should be able to identify exactly which GPU data to reuse, decide when to discard it, and write the first test without a GPU. The reference code is the [GB10-061 build](https://github.com/wesen/lunatic-local/tree/159392efdc2f9d110ce442d092974adda6bf95f7), also present in research commit `f5cb7a4`. The new concurrent behavior is a design. The measurements below distinguish existing service results from a simulation.

### Where to start

Read sections 1 and 2 for the model and scheduling concepts. Section 3 follows the code that runs today. Sections 4 through 6 explain exactly which data can be reused and include a CPU-only experiment. Sections 7 through 9 turn those rules into GPU operations. Section 10 includes the build, test and benchmarking procedures. The final source map gives the order for opening files.

For a quick check, the question to answer after section 2 is “Where is the state for the first eight tokens after the ninth token has been processed?” A correct answer must account for both the values that stayed in place and the ones that changed.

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

1. **Prefill** processes the prompt. The model computes a numerical vector for each position, called a hidden row. The final output operation, called the vocabulary projection, multiplies the last hidden row by a matrix of learned weights to compute a score for each possible next token. These scores are called logits. Selecting from them gives the first reply token.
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

A **checkpoint** here is a record that lets the program resume after a particular number of input tokens. The server assigns a sequence a numbered area of GPU memory, its **slot**. A checkpoint depends on the slot where the original input was processed. At position eight the server needs three things.

- **Identity.** The record stores the exact first eight IDs and enough information to locate their slot. The previous two IDs also matter for a lookup described in section 4.
- **Saved values.** It copies the changing state and the last hidden row, the vector for position seven, into separate storage before processing ID 19.
- **Values left in place.** Some arrays grow by appending rows. The first eight rows remain in the slot. A second slot needs a copy of those rows as well as the saved values.

The record lives in the running server. It has a different purpose from a model checkpoint on disk, which supplies the learned weights at startup.

This diagram describes the proposed computation. Each branch has independent writable storage by the time it consumes its private input.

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

The letters `a1` and `b1` name first reply tokens. Each request has consumed nine positions when it selects that token. Its next write belongs at position nine. A counter initialized to the number of newly computed rows, one for B, would cause the next decode step to overwrite position one of B's history. A computed nine input rows and B computed one, a total of ten instead of eighteen.

## 2. How concurrent conversations occupy the machine

Each slot contains several buffers, regions of memory holding numbers. It can be idle, reserved for a new prompt, or active with a reply in progress. The model weights are shared, but two agents need separate writable state once their inputs differ. A **batch** is a group of operations performed together. The server can process one decode step for several active slots in one batch, even if those conversations have different lengths. A slot number is stable while the request runs. A batch row is temporary.

The **worker** is the part of the server that takes requests from a waiting queue and decides what to compute next. Admission means reserving storage for a new request. One **admission wave** is the ordered set of requests taken from the queue in one iteration, limited by the number of currently free slots. Membership closes when the worker releases the queue lock, the mechanism that prevents simultaneous edits to the queue. A later arrival waits for another iteration, even if its predecessor is still processing the first chunk.

Consider two slots. In the first wave, the worker takes A and B from the queue and assigns both to free slots. A receives slot 0 and B receives slot 1. A finishes first. B may now occupy row 0 of the next batch while its data still lives in slot 1. The worker must pass the slot numbers alongside the rows. Using the row number as the physical slot could mix two agents' histories.

```text
point in time       row 0       row 1      idle slots
A and B active      A -> 0      B -> 1     none
A finishes          B -> 1      absent     0
C joins             B -> 1      C -> 0     none
```

The context window is the maximum length available for the prompt and generated continuation in a slot. It is independent of the chunk size. A 32,768-position slot can process a prompt through multiple 4,096-row chunks. Extra slots enable more active calls. A single slot can still accept several waiting requests over HTTP.

In the proposed algorithm, members of a wave start prefill in a definite order. A completes prefill first and makes its saved state readable. B can then use that state. The worker does not interrupt A halfway through prefill to serve B. It can still choose useful save positions for A because it already knows B's IDs. If C arrives during this work, it can only use records that happen to exist by its own admission.

### Three different opportunities

- **Within a reply**, the runner keeps previously computed data available for the next decode step. This already works.
- **Within one admission wave**, the existing native Qwen4 batch path groups completely identical prompts. It processes one request, the leader, and copies its state for the others, called followers. If both leader and follower are greedy, the follower receives the same first token. Otherwise the runner selects the follower's token using that request's settings. A and B in the nine-token example differ by one ID, so that comparison fails.
- **Between different prompts or separate waves**, the new design chooses an available checkpoint and processes only the remaining suffix. We need to keep the saved state alive after the previous reply finishes. This is the missing capability for concurrent agents.

Start with one trusted group of clients, one server process, one loaded native Qwen4 target on one GPU, and text requests eligible for the existing CUDA generation queue. The first implementation covers ordinary greedy and sampled chat, including tool definitions rendered as text. The running model and its buffers form the **engine**. Use its effective capacity. The existing CUDA batch path requires a nonempty prompt, a positive output budget and `ids.len() + 2 < slot_ctx_cap`. At capacity 32,768 the largest input satisfying this check is 32,765. It leaves at least three positions. Treat this as the existing scheduler's headroom rule. Reuse saves computation, so the check still uses the entire prompt length. A closed receiving channel or a cancellation signal also prevents admission.

Each client submits its complete history. A client-supplied session name is unnecessary and would be insufficient evidence of a token match. A restart or a model switch discards the resident state. A **hit** means that some prompt computation was actually reused. Prefix timing and hit counts can reveal whether another request used a prefix. Only enable sharing where all clients are allowed to learn this fact about one another. This is the trust boundary of the design. Separate processes provide isolation when clients do not trust each other.

## 3. Follow a request through the current repository

The **host** is the Rust program executing on the CPU. The **device** is the GPU executing numerical operations. The Spark shares physical memory between them, but they still have distinct execution schedules and memory access rules. Start at the host. The component deciding who may write a slot is several function calls away from the code copying device memory.

Three files explain most of the behavior. Begin in `crates/serve/src/http.rs` for the web interface, move to `crates/serve/src/lib.rs` for the worker, then open `crates/cuda/src/qwen4_runner.rs` for the GPU operations. From the checkout root use `rg -n 'enqueue_prepared|drain_generation_queue' crates/serve/src` to find the handoff. The command `rg` searches for text and `-n` prints line numbers.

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

A streaming response sends individual events as text becomes available, using the Server-Sent Events (SSE) format. Request `"stream": true` and `"stream_options": {"include_usage": true}` to obtain the final usage event. A nonstreaming response collects the tokens first. Both use the same per-request counter. In the toy example B's proposed usage fragment would be

```json
{
  "prompt_tokens": 9,
  "prompt_tokens_details": {"cached_tokens": 8}
}
```

The input length stays nine. Eight means eight model input positions were reused. It is neither a byte count nor the number of generated tokens.

### From the queue to CUDA

In `crates/serve/src/lib.rs`, `drain_generation_queue` owns admission. The queue lock protects the list of waiting requests. A separate engine mutex, a lock granting exclusive access to a single caller at a time, gives one worker exclusive access to the inference engine while it schedules GPU work. The HTTP handlers can keep accepting requests without acquiring the engine mutex. Continuous batching means that new requests may enter between decode iterations as slots become available. It does not imply that a long prefill runs simultaneously with decoding.

There are two routes to inspect.

1. With one slot, or an isolated greedy request even when more slots are configured, the worker can call `chat_tokens_with_opts`. The native model uses `Qwen4Cuda::chat_stream`. Its cache switch currently requires one slot and no tensor-parallel endpoint. Tensor parallelism splits a model across devices. The launch option `--tp 1` uses one device. The two-device variant `Qwen4HfTp2` is outside this change.
2. In the continuous CUDA branch, the worker builds `free_slots` and `active`. It currently pops a slot for each admitted request, resets it, then calls `prefill_ragged_slots`. Ragged means prompts can have different lengths. The returned vector contains one first token per request. A `CudaSlotState` holds the physical slot, current token, position, sample settings and output channel during decode.

The server's `CudaGraph` enum directs these operations to the correct backend. Its `Qwen4Hf` variant is the native directory loader used here. Here HF identifies a Hugging Face model directory with a configuration and tensor files. GGUF is another file format for model metadata and weights. It reaches a different implementation. The name `CudaGraph` here refers to Rust dispatch. A CUDA graph on the device is a reusable sequence of GPU operations, a separate concept. An edit to that implementation alone would leave this route unchanged.

The following table compares current routing with the proposed opt-in policy. In this guide *eligible* means that the request carries a valid text prompt for the native Qwen4 runner on one GPU, with the existing admission checks satisfied. The design concerns chat generation. Other text routes that share this queue and contract must follow the same rule. The proposed mode switch is described in section 8.

| Request | Current route | Proposed route |
|---|---|---|
| One configured slot | Single stream | Keep existing cache and decode |
| Multiple slots, one greedy request alone | Usually single stream | Use slot-aware admission |
| Multiple slots, sampled request alone | Batch loop | Use slot-aware admission |
| Several text calls ready | Batch loop | Use slot-aware admission |
| Image input | Separate if supported | Keep outside text batch |
| Decision scores | Engine scoring methods | Keep outside chat reuse |

Streaming changes delivery. Tools and reasoning change the rendered tokens. Drafting, explained in section 4, changes what state must be saved. None of these alone selects a new text route. Stop a text wave before an incompatible job, including one that arrived behind a text request. Preserve the existing single-request checks for work handled on other routes.

**Find the first missing connection.** Search for `cached_out` in the queue worker. The single-request path stores the count returned by the engine. The CUDA batch path sends first tokens without a corresponding store. Follow the call to `runner.prefill_ragged_slots` near line 1953, then the send through `req.tx`. Compare with the store near line 1778. A zero in today's batched usage field can therefore coexist with a real copy of an identical prompt. Changing the counter alone would leave the unconditional reset and the missing lookup in place.

## 4. What must survive a reply?

The central engineering question is whether we can restore the state at eight after A has already decoded further. To answer it, examine what changes when a model consumes one token. A model consists of successive stages called layers. Each layer transforms the vectors it receives and may retain information for future positions. The Rust types and functions in this section live in `crates/cuda/src/qwen4_runner.rs` unless a different file is given.

### Data that grows with the sequence

An attention layer computes three vectors called the query, key and value for each position. It compares the current query with the keys at positions it can attend to, including its own. The comparison determines how strongly each corresponding value contributes to the result. Retaining the keys and values avoids recomputing them. The resulting arrays form the **KV cache**. In this runner earlier rows remain in the slot while later positions are appended.

Qwen4 also uses a sparse attention index. It helps choose earlier positions to consider when the prompt is long. On the installed model, four raw index keys form one compressed entry, called a pool. The index keeps completed pools plus a rolling buffer for recent raw keys, called the tail. The pool size and the prefill chunk size are separate parameters. Their equality in the toy example is incidental.

A **head** is one group of coordinates processed together in an attention calculation. A row can contain several heads. A small numerical value stored with limited precision often needs a scale to recover its magnitude. The model stores both data and scales for its eight-bit floating point (FP8) KV representation and for its compressed pools. If a checkpoint covers nine tokens, positions zero through eight have nine KV rows, two completed pools and one raw key toward the next pool. Copying three complete pools would include data beyond the checkpoint. Copying two without the saved tail would lose the start of the third.

Inspect `q4_qsa_prep_append` and `q4_qsa_pool_update` in `crates/cuda/cu/qwen4_qsa.cu`. The first writes raw index keys at positions modulo the tail capacity. The second writes a pool only when its last key arrives. This is why complete earlier pools can remain in place, while the tail needs a snapshot. A snapshot is a copy of the values as they were at the chosen position.

### Data that changes in place

The model also contains layers where retaining earlier KV rows is insufficient. A recurrent layer updates a fixed-size numerical state each time it consumes input. Once ID 19 has updated that state, feeding ID 29 into it would extend A instead of starting B's branch. Saving the state at eight is essential.

Read the names below as a guide to the code. GDN abbreviates Gated DeltaNet. Its `ssm_state` field holds the recurrent matrices. PLE denotes per-layer embedding, a lookup that supplies extra information based on the current and previous IDs. QSA names the sparse attention implementation. A **draft** is a sequence of possible next tokens proposed by another model named DFlash2. The target checks the proposals, an optimization called speculative decoding. The working buffers temporarily shared between operations are called **scratch**. BF16 denotes a 16-bit floating-point format.

| What to preserve | Where to look | Why it matters |
|---|---|---|
| Gated DeltaNet recurrent matrices and recent convolution inputs | `gdn`, `ssm_state`, `conv_state` | A convolution combines a small window of nearby inputs. Later rows replace that history. |
| Per-layer embedding history | `ple_hist` and `ple_prev` | The embedding lookup uses the previous token IDs on the host and history on the device. |
| Sparse index tail | `idx_k_tail` | Later writes can wrap onto old positions. |
| Last hidden row | `mixed_bf16` | On an exact repeat there is no new row from which to compute logits. |
| Draft context | `k_rings` and `v_rings` in `qwen4_dflash2.rs` | The draft model has its own limited window of recent keys and values. |

A ring is an array whose writes wrap back to the beginning after the last element. Saving draft context lets the draft resume at the same input position as the target. The request's sampling seed, stop criteria, presence penalties that reduce scores for previously generated tokens, output channel and cancellation state belong to its new generation. Never inherit those from the source conversation.

### Read the existing checkpoint implementation

The current `PromptCache` owns two `PromptCheckpoint` records. Each can hold IDs, previous host token IDs and a packed device buffer assembled from the regions above. The KV rows and completed index pools remain in their original slot. For length `k` the saved hidden row represents absolute position `k - 1`. The working row in `mixed_bf16` will be overwritten. Its copy in the packed buffer outlives that scratch use. Copying just the packed buffer to an unrelated slot leaves the earlier KV rows missing.

- `boundary` describes the last complete prefill chunk. It may serve a new input beginning with all the saved IDs.
- `end` describes a final incomplete chunk. It may serve a repetition of exactly that prompt. If the prompt ends on a full chunk, the boundary can serve the repeat.
- `prefill_body` visits chunks in order. When caching is enabled it saves the last complete chunk and any partial end, skipping earlier complete chunks. `begin_prompt` and `PromptCache::lookup` restore a compatible record or reset. The current lookup also **mutates** the cache, clearing incompatible IDs. It cannot be used to compare several possible owners without changes.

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

An idle slot can hold useful data. Its cache priority is the longest length among its valid records, or zero when none remain. An active slot is one the worker is still generating into. With only local reuse, search idle slots for the longest eligible match. Prefer an exact hit when possible. If no slot matches, use an empty slot first, then the idle slot with the smallest such length, then the lowest slot number. This deterministic fallback needs no clock. It may discard a frequently used short history. Compare against recency-based replacement only if observed workloads justify that extra state.

Consider a second wave. B returns first with the same nine IDs. A returns with its original nine followed by another ID. Both previous replies have completed.

```text
request        slot 0 offers   slot 1 offers   selected
B repeated          8               9          1, exact
A extended          8              busy        0, boundary
```

B projects the restored final hidden row and chooses its first token using the new request's options. A consumes ID 19 and the new ID together. The worker has recomputed two rows out of nineteen. Assigning by arrival order alone could put both agents in the wrong slots. No client needs to know which slot it used last time.

### Milestone B. Copy a saved prefix to another slot

Now allow a request to use the best eligible record on any slot, including one still generating. Call the source the **donor**. A source can be active only if we read an already published checkpoint and the earlier rows it protects. A **published** record is one for which the worker has finished the necessary writes and made the match visible to admission. A destination must be idle and then reserved exclusively for this request.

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

The engine owns one loaded target, its tokenizer, numerical configuration, draft identity, slot layout and chunk size. Keep all records inside that engine lifetime. These conditions form one compatibility domain. Discard all records when replacing the engine or changing any of these conditions in place. Changing the chat template is safe only to the extent that it produces the same IDs from the beginning. Within this domain, test the operation (chat versus scoring), whether draft rings were populated, the allowed record kind and the exact IDs. Sampling parameters govern the new output. They do not identify a previously sampled answer to reuse. A digest could eventually narrow the search, but comparing token slices works with the existing bounded number of slots and avoids a second structure to invalidate.

For a new prompt `p` and a saved length `k`, a full boundary can be used when `p.len() >= k` and `p[..k]` matches. A terminal-only record additionally requires equality of lengths. An empty record offers nothing. A candidate match alone contributes zero reported hits until the restore succeeds. Call the new read-only operation that enumerates matching records `peek`. It must not clear entries while probing.

```text
admit(p, free, remaining):
    offers = peek(p) across compatible published records
    if local-only milestone:
        exclude owners outside free

    choose longest offer, prefer an idle owner
    break remaining ties by lowest slot number
    if an offer exists and its owner is idle:
        dst = chosen owner
    else:
        dst = idle slot minimizing
              (longest valid record length, slot number)
    remove dst from free

    if no offer:
        reset just dst
        k = 0
    else:
        k = chosen length
        restore chosen state into dst at k

    choose fork using remaining peers (section 6)
    prefill p[k..] starting at absolute position k
    record useful checkpoints during that work
    select first output from the final hidden row
    synchronize and publish completed records
    return (request index, dst, first output, k)
```

Here `p` is the current distinct leader's array of rendered IDs. The worker takes a wave in queue order. The runner handles the oldest leader first. In milestone A there is no fork selection. Compare and commit one leader assignment at a time, with the engine mutex held. A candidate is a short-lived description such as `(owner, kind, k)`. Keep borrow scopes short in Rust. Extract the numbers from the immutable search, end that borrow, then enter the mutable execution step. There is no unlocked interval in which a different worker can replace the selected source.

This is a greedy assignment policy, independent of whether the client asks for greedy generation. A cold request can evict the history that the next request would have used. It is simpler than maximizing total hits across a wave, which has to resolve competing donors and destinations. Retain the existing exact-duplicate grouping in input order. Reserve a distinct destination per follower, clone before the leader decodes, and scatter results back by the original request indexes. Keep the first-token rule from section 2. Under the proposed accounting, a follower counts its full prompt as reused. For a follower, prefer its own matching idle slot if present, then use the same replacement order. Retire its previous records before overwriting rows. Leave the follower's records empty. Duplicating the leader's checkpoints could preserve more histories after eviction, but would require another snapshot copy per record. The follower needs only live state to continue decoding. The original exact-duplicate optimization must still work when optional checkpoint allocation is unavailable.

**Account for identical requests explicitly.** Suppose A, A and A arrive together, each with nine positions. The leader computes nine rows. The followers each reuse nine via the live clone. The client counters are 0, 9 and 9. In a second run suppose the leader itself restores eight. The counters become 8, 9 and 9 and only one row is computed. In both cases the sum of the full input lengths minus the sum of reused lengths equals the number of target prefill rows executed for this successful wave. Track the actual row counter independently inside the forward loop. Copies, draft work and output projections still cost time even when this count is zero.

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

Compute the length of the longest matching prefix with each *remaining distinct prompt in this admission wave*. Round each length down to a multiple of the actual chunk size. Select the largest such length that the pass will cross before its final full boundary. At most one additional snapshot per slot bounds the extra storage. Choosing the deepest useful position can serve fewer peers than choosing a shorter, more popular prefix. When two peers suggest the same length they refer to the same prefix of the leader. Store one copy and let both use it. Reads from other slots never retire it. The cost of the additional snapshot is calculated in section 9.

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

For 4,096 rows per chunk, subtract three copies of 16,384 from 90,000. This leaves 40,848. On the follow-up each agent can start from its own position 20,480. Subtract four copies of that length from 90,004. This leaves 8,084. For 2,048-row groups the original four boundaries are 20,480, 22,528, 20,480 and 22,528. The follow-up remainders in original request order are 1,521, 473, 521 and 1,473. They sum to 3,988. The first wave benefits from cross-slot sharing. The second benefits from keeping each agent's own progress.

The deterministic script ran on Python 3.11.3. It prints one line for each combination of policy and chunk size, asserts the toy assignments and the fork totals, and checks the negative controls. For example, the line for `4096 fork` must contain these values, shown wrapped.

```text
first hits [0, 16384, 16384, 16384]
rows 40848 append rows 8084
```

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

CUDA operations submitted to the same **stream**, an ordered sequence of GPU work, execute in the required order. The CPU can continue before they finish. A mutex serializes host decisions, but it cannot by itself establish GPU completion. Use the runner's existing stream for checkpoint copies, forward passes and projection. In the current `sample_logits_gpu`, `self.stream.synchronize()?` runs before the host reads the sampled IDs. Stage the metadata for the boundary, terminal and optional fork privately while computing one leader. These copies precede sampling on the same stream. Publish all successfully staged records together after that synchronization succeeds, before processing the next distinct leader. Do not wait until the entire wave returns. The second leader in the toy wave would otherwise see no match. An exact greedy follower can reuse the leader's token without calling the sampler. In that case explicitly synchronize after the follower copies and before making that destination available to decode or releasing its slot. If a later optimization moves copies to other streams, add explicit completion dependencies before reusing source or destination memory.

An active donor retains its published input rows while decode appends beyond them. For length `k` the protected ranges are KV and their scales below `k`, plus pool data and scales below `floor(k / pool_size)`. The current arrays grow to the context limit without wrapping. The raw index tail and draft rings can wrap, so read only their saved copies. The saved recurrent state and hidden row are also immutable. No slot reset, eviction or write into a protected range is permitted during the transfer. Read its saved snapshot and earlier rows only between completed worker steps. Never restore into a busy slot. Do not let a new reservation reuse the donor storage until the copy is complete. If the runner cannot establish these conditions for a path, exclude that donor and prefill normally. This does not require a second worker or a global lock for a directory of prefixes.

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

The worker owns slot availability and release. The runner owns selection, reservation and device operations. Pass the worker's list by exclusive borrow during admission. This gives the runner one authoritative list to shrink. The worker cannot inspect or modify it through that borrow until the call returns. A sketch in Rust notation follows. A slice such as `&[u32]` is a borrowed view of a contiguous range of IDs. The call may return a list of assignments or an error through the existing result type.

```text
// Proposed types and method signature, in Rust notation.
struct Prompt<'a> {
    ids: &'a [u32],
    sample: Option<(CudaSampleCfg, u64)>,
}

fn admit_prompts(
    &mut self,
    free: &mut Vec<usize>,
    wave: &[Prompt<'_>],
) -> Result<Vec<Admission>>
```

First remove the eligible queue entries into a wave of at most `free.len()` jobs. Do not pop slots yet. Pass only IDs and sample settings to the native runner. Keep channels, counters and cancellation flags in the worker. The runner removes destinations as it chooses them and returns one result per original index. The worker must not remove them a second time. Keep the engine mutex held across the call. On a device error abandon that batch, invalidate affected identities and follow the existing error path. Rebuild availability only after all still-active jobs are accounted for and device work is safe to retire.

For the existing other CUDA backends retain their fixed assignments, resets and ragged prefill. Keep their current return contract where other callers depend on it. Extend the serving dispatch where it already distinguishes `CudaGraph::Qwen4Hf`. Avoid generalizing the new checkpoint layout to Inkling or GGUF. They have different sets of mutable tensors.

### Copy exactly the prefix

`copy_dtod_async` in `crates/cuda/src/runtime.rs` queues a device-to-device byte copy. For a remote hit of length `k`, first retire the destination's obsolete metadata. Copy the protected data described below and unpack the donor's saved mutable state into the destination. For a local hit, skip the first group of copies. Preserve the selected record until unpacking has finished.

- For each attention layer, copy `k` rows from each of `k_cache` and `v_cache`. Each row uses `qsa_kv_dim()` elements, with one byte per FP8 element or two per 16-bit element. Copy the corresponding scales in FP8 mode.
- Copy `floor(k / indexer_compress_ratio)` complete index entries and their scales. In `idx_k_pool_and_sc` the scale region starts at `max_pools * indexer_head_dim` bytes, using allocated capacity. The number of live entries determines how many scales to copy.
- Unpack the hidden row, per-layer history, recurrent and convolution state, index tails and relevant draft rings. Restore the previous IDs on the CPU and set `slots[dst].pos = k`. Use `k` instead of the live position of the donor.
- Clear only the destination's generated-token presence information. Rebuild its suffix lookup history from the full request exactly once. The suffix lookup tracks recent token patterns used to propose continuations. Preserve the request's own seed, sampling rules, output limit and stops.
- Run `prefill_body` on `ids[k..]` with the full prompt available for checkpoint identity. On an empty suffix, use the restored hidden row directly. Apply the ordinary output operation and return the actual hit with the new first token.

The hidden row lives temporarily in shared working memory, called **scratch**. The next prompt can overwrite it. Finish sampling the current prompt and its identical followers before reusing that scratch. In particular, `prefill_ragged_slots` currently calculates the leader row using the length of its last chunk. After an exact restore the row sits at the beginning of scratch. Return the actual row address from the prefill or restore operation. Recomputing the old offset can sample stale data.

For example, consider an exact repeat of ten IDs in four-row chunks. Absolute position nine occupied row one of the final two-row chunk. After unpacking it occupies scratch row zero. With a one-row tail both offsets are zero, which is why the original nine-ID example alone cannot test this bug.

### Eliminate slot-zero assumptions

Read `checkpoint_regions`, `save_prompt`, `begin_prompt`, `prefill_first` and `reset_seq_slot` as a unit. They currently rely on slot zero, a single cache, or both. Give each helper the chosen slot and use that slot for both the host history and the device buffers. `PromptCache::lookup` clears identities during a miss. Split it into read-only selection and mutation of the selected destination.

`Qwen4DFlash2` allocates one key ring and one value ring per draft layer, each holding slices for all draft slots. With one slot, copying an entire ring is correct. With more, the slice length in bytes is

```text
window positions * KV heads * head dimension * 2
slot byte offset = physical slot * slice length
```

Here the window is allocated capacity. Each BF16 element occupies two bytes. For the installed draft the slice is `2048 * 2 * 128 * 2 = 1,048,576` bytes per ring and layer. Target physical slot `s` uses draft slice `s` when `s < df2.max_slots`. A destination that needs drafted state cannot accept a record lacking those slices. Use the configured draft dimensions, just as `clone_seq_slot` does. Restoring a whole allocation could overwrite unrelated agents. Likewise, `Qwen4Cuda::reset` calls the draft's global `reset`, which zeros every ring. The existing target `reset_seq_slot` clears that target slot's state. Add a draft helper that clears only its slices on the same stream and call it on a cold miss. Do not clear a donor while selecting a slot. A full runner reset must invalidate every record whose underlying storage it changes.

There is also a shared draft vocabulary shortlist, a subset of candidate tokens updated by `note_tokens_async`. It is distinct from positional ring contents. Call `note_tokens_async` once with the full ID slice for each distinct leader before restoration or cold prefill, including a full hit, in the same order as cold admission. Test that the same full prompt IDs reach it even when only one target row runs. Do not roll this shared object back to the state of a donor. Check with controlled cold and warm sequences, because a proposal can depend on execution history.

### Protect the existing decode behavior

Greedy batches may use `step_batched_spec_slots` when `can_batched_spec` permits it. A regular batch calls `step_batched_slots`. The current speculative check includes the number of active slots, their draft capacity and remaining space below the sparse index budget. The installed Qwen4 has a budget of 2,048 positions. A long prompt can still reuse prefill while falling outside this batched speculative path.

When sampled and greedy requests mix, or a batch shrinks to one, ordinary decode can advance target state without advancing all draft history. Audit every transition back into speculation. Track draft validity per active sequence and keep that sequence on the ordinary path until the needed draft state is known current. For the first release, set a proposed `draft_valid` flag to false on every active slot whose target advanced without a matching draft commit. Require that flag on all participants before entering speculation. Clear this restriction on the next independent admission with a valid draft context. Measure the cost with alternating sampled and greedy arrivals. Do not change sampling to manufacture a hit.

**Test the transition.** Start two greedy requests and one sampled request with short prompts and enough draft capacity for all three slots. Let all three take an ordinary decode step. End the sampled request and leave the other two running. The [worker's greedy check](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/serve/src/lib.rs#L1995-L2040) can now pass. Compare [ordinary stepping and the eligibility check](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/qwen4_runner.rs#L3168-L3251) with the [draft commit during speculative verification](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/qwen4_runner.rs#L3356-L3372). The ordinary path has no equivalent commit visible here, and the eligibility check does not track that history. This is a risk inferred from code inspection. We have no GPU result demonstrating incorrect output. Log the target and draft positions at the transition, verify that the guard prevents re-entry with stale rings, then check the two continuations against matched cold controls.

## 8. Connect admission to observable behavior

### Use the selected slot on every route

Scheduling determines which requests reach the cache. For a native Qwen4 server configured with multiple slots, direct eligible text requests through the same admission logic even when one greedy request is alone. This avoids a global reset and permits later arrivals to join. A consequence is that a lone request may lose the specialized single-stream draft algorithm. Measure that change explicitly. Keep the actual single-slot server on its current fast path.

Preserve the queue's request boundaries. Before removing a waiting item into a text batch, check that it belongs in that batch. If the next item uses another supported path, stop adding text requests, let active work finish and return to dispatch. Scoring requests such as `/v1/decisions` use the same engine under its mutex. They can reset slot zero and shared draft state through `eval_logits`. For the first implementation retire every concurrent chat record before a full reset, scoring call or other legacy operation that can perform a global write. Scoring can reset slot zero and zero draft rings for every slot. Blanket invalidation deliberately gives up hits in the remaining slots. A normal destination reset retires only that destination's records. Test both scopes separately. Do not offer a chat checkpoint to a scoring call.

Use one proposed opt-in launch option, `--prompt-reuse off|local|shared`, parsed in `crates/cli/src/main.rs` and passed through engine construction to the native runner. The current binary has no such option. For this experiment, `off` keeps existing multi-slot behavior, including duplicate grouping. `local` selects milestone A and `shared` selects milestone B. Start with the existing behavior as default until the qualification results are available. Keep the option scoped to multi-slot native Qwen4. For a controlled cold comparison inside the same route, force a miss in the test fixture while retaining the same assignments. This isolates numerical reuse from the change in how a lone greedy request is scheduled.

Map each returned `Admission` by original request index. Check that each assignment is unique and belongs to the reserved set, then store `reused_tokens` in the corresponding `cached_out` with release ordering before the first send or early stop. The HTTP writer loads that shared value with acquire ordering, the existing paired operations used to publish and observe the count. A single runner-wide last-hit field cannot report a batch where A hit zero and B hit eight.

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

At `k = 16,384` this is 174,407,680 bytes, about 166 MiB. Three followers require about 499 MiB of such copies, in addition to mutable snapshots. This is a byte count. A real transfer also consumes memory bandwidth and launch time. For a diagnostic run record CUDA events immediately before the first copy and after the final restore on the same stream. Wait for the second event, then read the elapsed device time. Compare it with the matching cold prefill time. Measure end-to-end client delay separately without the extra wait.

Four slots with 262,144 positions each would allocate approximately 10.4 GiB for the growing state alone. One GiB is 1,073,741,824 bytes. Separately budget model and draft weights, fixed per-slot state, the snapshot buffers, scratch, any host mappings and other processes. Use the actual byte lengths from `checkpoint_regions` after slicing draft rings. The proposed three records per slot are allocated lazily. Include the high-water mark when all records are populated. Device memory estimates cannot establish usable context or response quality. Confirm the effective capacity in `GET /v1/models`.

### Build the packed layout from the actual buffers

The following is the order to enumerate in `checkpoint_regions`. The current `copy_checkpoint` treats each region as raw bytes. Its packed offset starts at zero and advances by the previous region's length. There is no extra alignment between records in this packed byte copy. Typed access takes place in the original device allocations. Use the same enumerator in both directions to avoid computing two different layouts.

For the proposed four-slot profile, a chunk holds 2,048 rows and the context capacity is 262,144. The runner uses BF16 for the multi-slot recurrent matrices. Here are the bytes for one record when drafting is enabled.

| Packed order | Length calculation | Bytes |
|---|---|---:|
| Final hidden row | 2,048 BF16 values | 4,096 |
| Embedding history | 9 rows of 8,192 BF16 values | 147,456 |
| Each of 30 recurrent layers, matrix then convolution | 30 times (1,048,576 + 49,152) | 32,931,840 |
| Each of 10 raw index tails | 10 times 2,051 rows of 128 four-byte values | 10,501,120 |
| Five key slices then five value slices | 10 times 1,048,576 | 10,485,760 |
| **One complete snapshot** | Sum | **54,070,272** |

The embedding history uses the preceding three convolution steps times three token positions per step. The recurrent matrix holds 32 sets of 128 by 128 values. Its convolution buffer holds three rows of 8,192 values. Each index tail needs up to three old keys plus one whole chunk before the next pool update. See `crates/cuda/src/qwen4_config.rs` for `ple_hist_len`, `hc_dim` and `gdn_conv_dim`. Treat these dimensions as properties of the installed model.

### Compare two configurations

The target and draft files total about 44.4 GiB on disk. Some data is mapped from files. The operating system and GPU share physical memory, so adding file size and a process's CUDA allocation can count some bytes twice. Compare the listed runtime tensors separately. One MiB is 1,048,576 bytes.

| Estimated component, MiB | One slot, 32K | Four slots, 256K each |
|---|---:|---:|
| KV rows, scales and complete pools | 332.66 | 10,645.00 |
| Live recurrent, embedding, tail and draft regions | 91.56 | 206.25 |
| Packed copies if all records exist | 183.13 | 618.79 |
| Host ID payload upper bound | 0.25 | 12.00 |

The first column uses two records with 4,096-row chunks and the default single-slot 32-bit recurrent state. The second uses three records per slot. Run `python3 scripts/07-layout.py` in this ticket to reproduce the estimates. The calculations use the actual installed tensor dimensions. They exclude allocator padding, working buffers, host overhead and the loaded weights. Reserve room for optional records during capacity planning or skip individual saves when allocation fails. Measure actual peak usage after populating every record. No four-slot memory measurement is claimed.

A simple scan over resident records keeps token matching and ownership together. The runner caps the number of slots at 64. At four slots the proposed limit is twelve records. Measure the CPU cost of comparing long equal prefixes before adding a radix tree, a data structure that indexes shared initial runs of IDs. A tree would still need to locate a valid checkpoint at the requested position.

Copying lets each slot keep the contiguous arrays the existing kernels expect. Physically sharing those rows would require tracking which requests still reference each block, allocating private storage on a write and teaching the kernels to read through a block mapping. That would save storage for repeated prefixes. It would still require snapshots of the recurrent state. Begin with bounded copies and existing kernels.

## 10. Implementation sequence and acceptance tests

### Get a working baseline

Use the research checkout for the ticket scripts. A clone of the code-only branch omits the `ttmp` directory. The following commands assume Git, Python 3, a POSIX shell and a fresh directory. The file search examples use ripgrep.

```bash
git clone -b gb10-research \
  https://github.com/wesen/lunatic-local.git
cd lunatic-local
git rev-parse HEAD
python3 ttmp/2026/12/14/GB10-062--*/scripts/01-checkpoints.py
```

Pin a specific revision for a repeatable comparison. Commit `7def246` includes the simulation and the original teaching draft. The code revision in the introduction has the same runner. Keep this guide open if you inspect an earlier revision. The simulation requires no GPU or model files.

On the Spark use Rust with Cargo, an NVIDIA driver and CUDA 13 with an `nvcc` compiler that supports `sm_121a`. The build script `crates/cuda/build.rs` selects the architecture and compiles the CUDA kernels. The first command below restricts that build to the Spark. Run the build and subsequent test commands from the repository root.

```bash
export CUDA_ARCHS=sm_121a
cargo build --release --locked -p lunatic-local \
  --no-default-features --features cuda \
  --bin lunatic-local
```

For the real model, use the staged `q4` and `draft` directories on the lab Spark. On a fresh machine obtain the safetensors, tokenizer and configuration files for [RadixArk Qwen4-35B-A3B-NVFP4](https://huggingface.co/RadixArk/Qwen4-35B-A3B-NVFP4) and the [matching DFlash2 draft](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2). GB10-011, `scripts/02-fetch.py` and `scripts/sources` record the exact inventory. Use a reserved test machine or a maintenance window with room for another loaded model. Leave the production launcher and ports alone. The current `info` command estimates GGUF files. It cannot size this native directory. Use the budget above and inspect available memory before launching.

The `--draft` help in `crates/cli/src/lib.rs` mentions a one-slot constraint alongside Inkling, a different model. For native Qwen4 check the `Qwen4DFlash2` creation in `qwen4_runner.rs` and the actual draft slot count at startup before interpreting a multi-slot result.

Start this **baseline** in a dedicated tmux session on an unused loopback port. The test uses two slots to expose a possible second destination and the same context as the existing single-slot service. The process writes startup diagnostics to the tmux pane. In this example `lab` is the directory containing the two model directories.

```bash
lab=/home/manuel/data/lunatic-spark
tmux new-session -d -s q4-reuse \
  "$PWD/target/release/lunatic-local" serve \
  "$lab/q4" --draft "$lab/draft" \
  --tp 1 --slots 2 --ctx 32768 \
  --reasoning-effort none \
  --host 127.0.0.1 --port 18677
tmux capture-pane -pt q4-reuse
url=http://127.0.0.1:18677/v1
curl -fsS "$url/models"
```

Wait until the model endpoint reports `q4` and the effective context. The file `09-chat.json` in this ticket contains the request from section 1. From the research checkout submit it as follows.

```bash
curl -fsS "$url/chat/completions" \
  -H 'Content-Type: application/json' --data-binary @- \
  < ttmp/2026/12/14/GB10-062--*/scripts/09-chat.json
```

This checks connectivity and response shape. Three output tokens may produce an incomplete answer. One isolated greedy request can take the legacy fast path. To exercise the worker use the paired requests below. On a future implementation build run the same launcher once per policy, appending `--prompt-reuse off`, `--prompt-reuse local` or `--prompt-reuse shared`. Stop only the dedicated test session between runs with `tmux kill-session -t q4-reuse`.

### Start with a test you can write today

Find `native_qwen4_prefix_tracks_only_live_tokens` in the runner. It tests the current metadata without needing actual model weights. Put a new test next to it. Populate slot 0 with A's eight-token boundary and nine-token end, and slot 1 with B's corresponding records. Ask for B first and check that the planner chooses slot 1 without modifying slot 0. Reserve slot 1. Extend A and require an eight-token hit on slot 0. Inspect the IDs before and after the lookup. This catches an accidental call to the destructive lookup even when the chosen answer happens to be right.

The existing test constructs `PromptCache::default()` and fills the record ID vectors. Keep the planner pure by passing metadata describing ready records. Do not pass a fake device pointer to a real restore. Sketch the new test this way.

```text
A = [11,12,13,14,15,16,17,18,19]
B = [11,12,13,14,15,16,17,18,29]
slots = fake records with boundary 8 and end 9
free = [0,1]
before = copy of slots[0].record IDs
assert plan(B, slots, free) selects (1, 9)
assert slots[0].record IDs == before
reserve slot 1
assert plan(A + [30], slots, free) selects (0, 8)
```

The existing Rust unit test itself lives in the CUDA build. A metadata-only test can avoid device allocation while still requiring a CUDA toolchain to compile that crate. The Python exercise is the portable starting point.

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

The test can return early if CUDA initialization fails or no device is available. Check for the printed post-chat versus post-scoring diagnostic and verify the device. In the new hardware job make a missing device or zero executed comparisons fail qualification. Keep that job separate from ordinary host tests. Record the selected device, effective slot count, prompt lengths and number of numerical comparisons. Use a dedicated process for multi-slot configuration so parallel tests cannot change the slot count midway through another fixture.

Compare cold and reused execution at the same physical destination slot and batch shape. For local reuse compare a cold pass on slot 0 with restoration into slot 0. For a transfer from slot 0 to slot 1 the reference is a cold pass on slot 1. Repeat with the donor idle and with it already generating. Batch-size changes are a separate comparison. First compare two cold runs after the same preceding work. Then repeat with reuse and compare every logit before sampling. Where the cold reference is stable, require exact equality for the controlled replay. Otherwise locate the first differing layer and record the cold variation before drawing conclusions. The earlier [synthetic run](https://github.com/wesen/lunatic-local/blob/f5cb7a4/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/08-build5.txt) observed a maximum absolute cold logit difference of 0.0028719902 across *different* preceding workloads. That observation is not a tolerance for future tests.

Add a test-only observer immediately before `sample_logits_gpu` consumes the returned hidden row. Use the existing vocabulary projection and readback pattern in `eval_logits` on that row without calling `eval_logits` itself, because it can reset state. Record the full vector before sampling and compare with the matched reference. Also check the actual sampled or greedy token stream. Any unexplained discrepancy in the controlled pair blocks that case. If two cold controls differ, record the result as inconclusive and investigate it. A divergent first token cannot be accepted on the basis of a small numerical difference. A separate throughput run omits readback to avoid timing the test instrumentation.

Add cases whose expected outcome follows from the operation being tested.

- **Boundary and terminal.** Try lengths one below, at and one above a chunk boundary. Repeat, extend and edit at the first private ID. Choose a nontrivial last row to expose stale scratch offsets.
- **Pool completion.** Restore just before and just after a group of four keys completes. Inspect both the compressed data and its scales. Run past the tail's wrap point.
- **Interference.** Advance A beyond its published state, admit B from A, then continue A. Compare A with its uninterrupted control. Repeat with physical slots exchanged. Include a draft-enabled real model to exercise ring wrap.
- **Sampling and lifetime.** Try identical prompts with different seeds, a one-token output budget, stop at the first token, disconnect during prefill, a scoring call between waves and a new worker after idle. Compare seeded results against the corresponding cold request. Different seeds may choose the same token.
- **Negative controls.** Edit the first token, switch the engine, disable a checkpoint allocation and request an earlier position that was never retained. A hit requires both matching IDs and live state.

### Measure the actual service

Reuse the request construction in GB10-061, `scripts/01-matrix.py`, and the concurrent scheduling examples in GB10-037, `scripts/01-http.txt`. The first is a sequential client. The second is a recorded trace. The runnable paired driver is GB10-037, `scripts/01-seeds.py`. It uses a thread barrier, which holds each client until all are ready to send, and records the real admission order. Its old instrumentation is specific to that build. Use its scheduling pattern, then verify the worker's actual assignment rather than relying on simultaneous sends. A new concurrent harness must start independent clients together and also admit a late request during generation. Give each request a distinct marker in its private suffix. Never use another user's real conversation as test data.

```text
start one independent HTTP connection per prompt
wait at a barrier, then send both requests
read events on each connection until final usage
repeat with clients reversed
for a late arrival, start B after A's first event
join records with worker events by request ID
```

Before changing the worker, capture a same-wave exact duplicate. Count leader forward rows and follower copies at `prefill_ragged_slots`, then compare with HTTP usage. This establishes whether the existing zero counter hid a real clone. For a different test, let a sampled client join a greedy client and measure how long the conservative draft restriction lasts.

Record arrival, assignment, first visible text or reasoning event, completion, prompt length, reported reused length, rows actually executed, copied bytes, selected physical slot and completion digest. Include queue wait and prefill duration separately. A copy that saves prefill work can still delay an existing stream because the worker processes admissions between decode steps.

- Run A and B independently, together, in reverse order and after a complete drain. Compare a repeated prompt, an extension, an early edit and an unrelated prompt.
- Check that the sum of reported hits agrees with the avoided rows for admitted successful requests. A same-wave follower counts as reuse even if no older request contributed.
- Compare first-output latency, per-client gaps during decode, total output tokens divided by wall time, and peak memory. Use repeated paired runs, report the distribution and retain raw samples. A high aggregate decode rate alone cannot establish responsive agent sessions.

For the first deployment decision, require correct histories and usage before considering speed. If the copy policy saves rows but increases interactive delay, keep the local-only configuration while measuring the copy and queue costs. The existing single-slot build and configuration remain the operational fallback.

## 11. A source map for the first change

Read in this order. Paths below are relative to the repository root. The links point to the code-only baseline. Search for the symbols because line numbers change between revisions.

1. `crates/serve/src/http.rs` — `prepare_prompt`, `enqueue_prepared`, `chat_completions` and `sse_openai`. Follow [prompt preparation and enqueue](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/serve/src/http.rs#L794-L990) to [the response writers](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/serve/src/http.rs#L1500-L1715). Distinguish input token IDs from the index of a request in a wave.
2. `crates/serve/src/lib.rs` — `QueuedGenReq`, `drain_generation_queue` and `CudaGraph`. Compare [the single-request branch](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/serve/src/lib.rs#L1632-L1779) with [CUDA batch admission and decode](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/serve/src/lib.rs#L1894-L2062). Mark where a request obtains a destination and every place the worker releases it.
3. `crates/cuda/src/qwen4_runner.rs` — `SeqSlot`, `PromptCache`, `checkpoint_regions`, `begin_prompt` and `prefill_body`. Compare [record types](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/qwen4_runner.rs#L396-L463), [reset scope](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/qwen4_runner.rs#L1108-L1136) and [packing and prefill](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/qwen4_runner.rs#L2426-L2610). Identify the state that depends on a specific owner and the values that must be copied.
4. In the same file, compare `prefill_ragged_slots`, `clone_seq_slot`, `step_batched_slots` and `can_batched_spec`. Annotate each use of a row number versus a slot number in [duplicate cloning](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/qwen4_runner.rs#L3003-L3135) and [speculative stepping](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/qwen4_runner.rs#L3423-L3555).
5. `crates/cuda/src/qwen4_dflash2.rs` and `crates/cuda/cu/qwen4_qsa.cu` — check [ring offsets and shared state](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/src/qwen4_dflash2.rs#L510-L680) and [completed-pool indexing](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/cu/qwen4_qsa.cu#L195-L251) against the copy plan.
6. `crates/cuda/tests/tp2_qwen4_hf_parity.rs` — extend [the existing fixture](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/tests/tp2_qwen4_hf_parity.rs#L287-L323) after the planner passes the two-prompt paper example. For a separate example of a multi-slot test see [the Inkling test](https://github.com/wesen/lunatic-local/blob/159392efdc2f9d110ce442d092974adda6bf95f7/crates/cuda/tests/mtp_spec.rs#L409-L453) in `crates/cuda/tests/mtp_spec.rs`. It exercises another model and cannot qualify Qwen4.

## Later

- **Physical KV sharing.** Revisit if measured copy traffic or slot capacity makes contiguous private storage too expensive.
- **Multiple independent trust domains.** Introduce explicit isolation before permitting shared state across unrelated clients.
- **Other model families and tensor-parallel execution.** Map their actual mutable state and device ownership before reusing this design.
- **Long-context rollout.** Validate retrieval and prompt latency at the intended window separately from concurrent admission.
