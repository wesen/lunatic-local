---
Title: Sample ownership and scheduling for simultaneous CUDA generation
Ticket: GB10-037
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http.rs
      Note: Seed parsing
    - Path: repo://crates/serve/src/lib.rs
      Note: Shared conversion and CUDA queue
ExternalSources: []
Summary: Keep the caller's RNG seed when assigning a request to a CUDA slot, and distinguish seeded sampling from floating-point batch effects.
LastUpdated: 2026-12-14T12:06:44.681042294-05:00
WhatFor: ""
WhenToUse: ""
---

# Who owns the random seed in a batched CUDA inference server

> [!summary]
> A client submitted a sampling seed of 37. The CUDA scheduler passed 13,787,848,793,156,543,966 to its first slot and 3,424,207,214,817,525,576 to the next. A request's neighbors could change the random stream. Correcting the conversion preserved all 28 requested seeds across Qwen4 and Inkling on a DGX Spark. Reversing a pair subsequently preserved both answers in every tested pair. Comparing one active row with two exposed a separate source of variation in Qwen4.

## What reproducibility means for an inference request

Consider two simultaneous requests to `POST /v1/chat/completions`. They contain the same prompt, sampling parameters and seed. They arrive at a service configured for two concurrent generations. Each request needs its own key and value cache, token count and connection. Each also needs the sampling stream specified by the caller. Whether the two responses agree depends on at least three computations.

First, the server parses the seed and transports it to the sampler. Second, the model computes scores over its vocabulary. Third, the sampler uses those scores and the random stream to make a choice. The selected token becomes input to the next model evaluation. An error in any of these steps can change the rest of the response.

The distinction matters when comparing decoding speeds. Suppose one run produces a short JSON response and another generates a long explanation. The different lengths affect the timing. A speculative decoder may accept different numbers of proposed tokens as well. A performance study that holds the HTTP body constant can still be measuring different work. Our earlier study of [[PROJECT REPORT - GB10-026 - Deterministic top-k sampling on the Spark and the first unequal token|deterministic top-k sampling]] describes how to isolate the first unequal choice. Here we start one step earlier, at the service boundary.

The relevant contract is narrow. We consider an explicit integer seed accepted by the existing request parser, finite positive temperature and the CUDA chat paths exercised below. Admission must preserve the initial seed and sampling controls. The test does not specify how every implementation rounds a matrix product, how different engines enumerate tied candidates or whether a model will produce identical answers across devices.

## From a JSON field to the first draw

The HTTP parser in [`crates/serve/src/http.rs`](file:///home/manuel/code/others/llms/lunatic-local/crates/serve/src/http.rs) calls `sample_of`. For a sampled request it builds a pair. The first element is the model's `SampleCfg` containing the temperature, top-k, top-p, minimum probability and presence penalty. The second is a 64-bit seed. If a caller leaves the seed unspecified, this implementation can derive it from the time. That case is outside the explicit-seed experiment. Greedy requests take the unsampled branch.

The queued request retains this pair while the scheduler waits for a free slot. A **slot** identifies persistent state on the device. Its lifetime spans multiple token steps. A **batch row** identifies a particular request within a launch. Its index can change when other requests terminate or enter the batch. The implementation also processes sets of newly admitted requests together so that prompts of different lengths can share a prefill. The index within that admission set is a third quantity.

```mermaid
flowchart TD
    A["HTTP JSON, seed 37"] --> B["sample_of returns configuration and seed"]
    B --> C{"CUDA execution path"}
    C --> D["Single request"]
    C --> E["Queued request"]
    E --> F["Allocate slot and assemble prefill rows"]
    F --> G["cuda_sample copies configuration and preserves seed"]
    D --> G
    G --> H["First sampled token from prefill"]
    H --> I["Advance the request seed by one position"]
    I --> J["Decode another token from the active row"]
    J --> K{"Continue this request?"}
    K -->|Yes| I
    K -->|No| L["Release its slot"]
```

The first output token is selected from the last prompt row. It already consumes a random draw. The first ordinary decoding step then consumes the next draw. In the current queue, if the initial seed is $s$, the seed associated with output position $j$ advances according to

$$
s_j=(s+j\,\mathtt{0x9E3779B97F4A7C15})\bmod 2^{64}.
$$

This describes the counter supplied to the sampler. The pseudo-random transformation that converts the counter to a draw is another operation. For example, the Qwen4 runner computes the position-dependent value in `sample_seed`. A verifier considering several possible continuation tokens must assign the position of each candidate consistently. See [[PROJECT REPORT - GB10-024 - Seeded target verification with DFlash2 on Qwen4|the seeded DFlash2 verification study]] for the relationship between speculative positions and committed positions.

## The change that made order observable

The previous implementation had separate conversions to `CudaSampleCfg`. The single-request path passed the original seed. The CUDA queue added a deterministic offset based on the physical slot and the request's enumeration index in the new admission set. With all integer arithmetic wrapping at 64 bits the expression was equivalent to the following pseudocode.

```text
a = (slot + 1) XOR (admission_index * 0x9E3779B9)
device_seed = request_seed + a * 0xBF58476D1CE4E5B9
```

For a single new arrival placed in slot zero, the offset is already nonzero. Consequently a quiet two-slot server could disagree with the direct path even when no other request was active. Repeated trials that always obtained the same slot and index could reproduce exactly the same answer while using the wrong seed.

| Requested seed | Slot | Index in the admission set | Previously passed | After correction |
|---:|---:|---:|---:|---:|
| 37 | 0 | 0 | 13,787,848,793,156,543,966 | 37 |
| 37 | 1 | 1 | 3,424,207,214,817,525,576 | 37 |
| 37 | 1 | 0 | 9,128,953,512,603,536,279 | 37 |
| 37 | 0 | 1 | 17,400,893,056,476,548,637 | 37 |

The table comes from a [host test of the original and corrected expressions](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-037--honor-user-seeds-independently-of-cuda-slot-assignment/scripts/00-host.txt). The mixed assignments in the last two rows ensure that the arithmetic really depends on two variables. The live test below separately observes which assignments occurred.

In commit `62c176a` we introduced one conversion in [`crates/serve/src/lib.rs`](file:///home/manuel/code/others/llms/lunatic-local/crates/serve/src/lib.rs) named `cuda_sample`. It converts the five configuration fields and returns the supplied seed unchanged. The direct branch and `drain_generation_queue` both call that function. The latter constructs views for `CudaEngine::prefill_ragged_slots`, matches the returned first token with the original request, and advances the request counter when the stream remains active. Subsequent `step_batched_slots` calls retain that progression.

Deleting the addition on its own would correct the arithmetic. Sharing the conversion also removes a second copy of every sampling field, making future changes easier to test. Assigning a fixed slot per seed would preserve the original offset and restrict which requests could run together. Serializing work would conceal the dependence and prevent a useful two-row test. Neither approach supplies the seed that the caller requested.

## How the experiment separates order from width

We ran two service revisions on a single GB10. Each revision loaded native Qwen4-35B-A3B and Inkling-2-Mini in turn. Each service had two slots, an 8,192-token context and no draft model. Requests were buffered and limited to 64 output tokens. The client set temperature to 0.6, top-k to 20, top-p to 0.95 and minimum probability to zero. A local diagnostic recorded the submitted and converted seeds together with prompt length, slot and admission index. It ran in a disposable build and has no place in a production response.

Three request identities were sufficient to distinguish the cases. A was a code prompt with seed 37. B reused the prompt with the largest unsigned 64-bit seed. C used prose and seed zero. The final two seeds exercise the boundaries of the unsigned representation and its wrapping addition.

| Wave | Requests | Comparison made possible |
|---:|---|---|
| 0–2 | A, B and C individually | Establish a separate control for each identity |
| 3 | A alongside A | Compare duplicate requests within one launch |
| 4–5 | A with B, then B with A | Reverse rows with identical prompts and different seeds |
| 6–7 | A with C, then C with A | Reverse rows whose prompt lengths and seeds differ |
| 8 | A individually | Check that the isolated result survives slot reuse |

A barrier coordinated the client threads. A delay equal to half the service's two-millisecond polling period biased the intended admission order. Actual admissions, recorded by the service, determined whether the test achieved that order. Client completion order cannot establish slot assignment. All five pairs in each of the four arms arrived as two-row admissions in the intended order.

The [analysis program](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-037--honor-user-seeds-independently-of-cuda-slot-assignment/scripts/01-analyze.py) compares request hashes and associates outputs by identity. For A alongside A, both entries have the same identity, so the program compares the two digests directly. In a reversal it compares A with A and its partner with that same partner. Each reversal contributes two comparisons. For the single-row comparison there are fourteen observations less the three individual controls, leaving eleven repeats.

## What changed on the Spark

| Model and revision | Exact seed at admission | Duplicate outputs equal | Same output after reversal | Repeat equals isolated control |
|---|---:|---:|---:|---:|
| Qwen4, previous | 0/14 | 0/1 | 0/4 | 1/11 |
| Qwen4, corrected | 14/14 | 1/1 | 4/4 | 1/11 |
| Inkling, previous | 0/14 | 1/1 | 2/4 | 9/11 |
| Inkling, corrected | 14/14 | 1/1 | 4/4 | 11/11 |

The direct instrumentation answers the original engineering question. All 28 corrected admissions preserved the seed. The duplicate and reversal tests add evidence about observable behavior. The original Inkling duplicate matched despite its two different admitted seeds. That single observation illustrates why a text comparison can miss this bug.

The Qwen4 results require more care. After the correction, A appeared six times in paired requests. All six digests were the same. The paired answer first differed from its isolated counterpart at character offset 23 in the decoded text. The final isolated A again matched the original isolated result. A character offset in decoded text does not identify a model token or the underlying operator. All these facts are compatible with a computation that depends on the number of active rows while being insensitive to row order.

A useful follow-up holds the prior token IDs fixed, varies the batch width and records the first divergent score vector. It then compares projection and reduction paths with the same activations. That work belongs to [GB10-031's Qwen4 batch investigation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-031--reconcile-native-qwen4-cuda-decoding-across-request-slots/reference/02-experiment-log-and-numerical-results.md). The Inkling run also predates the independent correction to its learned attention scales. The seed findings concern the scheduler and do not establish numerical fidelity of either historical model implementation.

## Reproducing the measurements

Use the [numerical record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-037--honor-user-seeds-independently-of-cuda-slot-assignment/reference/02-experiment-log-and-numerical-results.md) to rebuild both revisions in a disposable checkout. The [server harness](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-037--honor-user-seeds-independently-of-cuda-slot-assignment/scripts/01-run.sh) inserts observation at admission. The [client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-037--honor-user-seeds-independently-of-cuda-slot-assignment/scripts/01-seeds.py) reuses the original stream-test request construction. All 56 requests remain in the [raw service record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-037--honor-user-seeds-independently-of-cuda-slot-assignment/scripts/01-http.txt) and the [reduced table](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-037--honor-user-seeds-independently-of-cuda-slot-assignment/scripts/01-summary.txt) records each wave. The parser handles adjacent JSON values written by two threads without modifying their contents.

A new test should preserve all three comparisons. Inspect the seed that reaches CUDA. Repeat the same request in both positions of a pair. Finally compare across batch sizes. Each step answers a different question. A service can satisfy the first two and still have numerical work to do on the third.

## Later

- Establish the numerical source of Qwen4's single-row versus paired differences under fixed histories in GB10-031.
- Repeat the request-order suite after future changes to ragged admission or sampling state. This experiment covers the two tested model revisions on one GPU.
