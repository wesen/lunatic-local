---
Title: Comparing one Spark across two public tests
Ticket: GB10-006
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/lib.rs
      Note: Renderer and reasoning effort
    - Path: repo://ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/01-types.py
      Note: Streaming client and literal prompt reader
    - Path: repo://ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/03-summary.py
      Note: Independent validation of clocks and digests
ExternalSources: []
Summary: Reproduce the single-user medians used in public GB10 reports and compare exact native output, including per-category variation.
LastUpdated: 2026-12-13T20:18:17.546990039-05:00
WhatFor: ""
WhenToUse: ""
---

# Measuring single-user Inkling throughput on DGX Spark

> [!summary]
> On a single NVIDIA GB10, Lunatic's native Inkling-2-Mini DFlash2 decoder scored 106.09 tokens per second under a published eight-category protocol. The 40 responses contained 7,773 tokens and took 91.67 seconds in total, giving a whole-request rate of 84.79 tokens per second. Both rates describe the same execution. The difference matters when comparing a client’s experience with public benchmark tables.

## What is the unit of measurement?

A request in this experiment supplies one user message to `POST /v1/chat/completions`. The server constructs a prompt, converts it to token IDs, runs the model and emits the completion through a stream of server-sent events. The number of visible characters per token varies. In speculative decoding the number of tokens made available after a single model call varies too. A timestamp on an HTTP event therefore identifies when the client could read some text. It does not identify an individual GPU operation.

The purpose of this study was to measure how much an existing inference optimization changes the observed duration of a request. The inference algorithm is described in [[PROJECT REPORT - GB10-005 - Native DFlash2 drafting for Inkling on DGX Spark|Native DFlash2 drafting for Inkling on DGX Spark]]. We hold the native target and its greedy choices fixed and vary the method used to propose future tokens. Public measurements provide two useful definitions of the request population and its aggregate score.

All local measurements in this report used one Spark, one CUDA device, one server slot and a context capacity of 32,768 tokens. The target was the [native Inkling-2-Mini checkpoint](https://huggingface.co/thinkingmachines/Inkling-2-Mini/tree/ed40e7da625f594fc9c4990f5f66be24873c22d7). The three conditions were sequential greedy decoding, its bundled DSpark proposer and the [Inco DFlash2 proposer](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/tree/4f9088ea66c21f2b99ed657d1941c306b03e84d2) with a full draft vocabulary. Temperature was zero. Each process loaded its weights before the measured requests. No measured request recorded a prompt-cache hit.

## Two public experiments

The [sxuff client](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py) makes three passes over the same code, prose and mathematics questions. It requests low reasoning effort and a fixed 160 generated tokens. A warmup precedes the three passes. Its reported rate for each request uses the first and last events containing content or reasoning. Every measured response in our runs reached 160 tokens. The public number is the median of the nine rates.

The [tonyd2wild client](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/blob/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a/bench/bench_inkling.py) samples a larger set of tasks. It defines eight categories with five prompts each. The client requests an upper bound of 1,024 tokens and sends template options for no thinking and reasoning effort none. Each response can end earlier. This protocol uses the arrival of the stream terminator as its endpoint and averages category medians.

| Property | Three-question protocol | Forty-question protocol |
|---|---|---|
| Distinct inputs | 3 | 40 |
| Measured requests in one launch | 9 | 40 |
| Effort requested | Low | None |
| Output limit | 160 | 1,024 |
| First timestamp | First nonempty text or reasoning | First nonempty text or reasoning |
| Last timestamp | Last nonempty text or reasoning | Stream completion |
| Aggregation | Median over nine | Mean of eight medians |

These choices answer different questions. Repeated requests help measure variation in the service time for the same input. A wider set of questions samples differences in output structure. Neither establishes a rate for arbitrary future workloads.

## A client-side clock

Let $N_i$ be the completion-token count in the usage record for request $i$. Let $s_i$, $f_i$, $l_i$ and $d_i$ be the times at request submission, first visible event, last visible event and stream completion. All four times come from the same client process and the same monotonic clock. The two decode statistics are

$$
R_{i,\mathrm{last}} = \frac{N_i-1}{l_i-f_i},
\qquad
R_{i,\mathrm{done}} = \frac{N_i-1}{d_i-f_i}.
$$

Times in these expressions use seconds. The client stores integer nanoseconds, so its code multiplies the numerator by $10^9$. The subtraction of one token follows the public convention. When the first event contains several tokens, or protocol markers enter usage before the first visible token, this convention only approximates a per-token interval. Keeping the raw event timestamps allows an independent calculation.

```mermaid
flowchart TD
    A["Submit HTTP request at s"] --> B["Render prompt and prefill"]
    B --> C["First nonempty delta at f"]
    C --> D["One or more draft and verify rounds"]
    D --> E["Last nonempty delta at l"]
    E --> F["Stop decision and usage record"]
    F --> G["Client reads DONE at d"]
    C -.-> H["First to last visible event"]
    E -.-> H
    C -.-> I["First event to stream completion"]
    G -.-> I
```

The simplest implementation would count stream records. That fails on two ordinary cases. A role announcement contains no token text, and a single event may contain an entire accepted block. The measurement uses the usage record for $N_i$ and the event stream for timing. The client also retains a digest over the reasoning field, a zero byte and the answer field. The separator makes a change in channel assignment detectable even when concatenated visible text agrees.

The [local client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/01-types.py) reads the pinned prompt file as Python syntax. It extracts literal strings, string additions and the small set of named text fragments used by the questions. This allows us to reuse the original prompt bytes without executing an external test driver or generated solutions. We record the prompt hash, response digest, finish reason, token counts, first answer timestamp, all nonempty deltas and the end timestamp. This study tests speed and agreement with the local greedy decoder. It makes no claim about how many generated programs would pass a grader.

## Reproducing the category score

The forty-question protocol gives each category the same weight. It rounds each individual rate to one decimal place before computing the category median. For five sorted rates, the third supplies the median. Averaging those eight values gives the reported score.

```text
for each category in the published order
    observations = []
    for each of its five prompts
        stream = complete_one_request(prompt)
        elapsed = stream.done - stream.first_nonempty
        observations.append(round((stream.count - 1) / elapsed, 1))
    medians.append(median(observations))
score = sum(medians) / len(medians)
```

The following values come from the [per-category calculation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/05-all.txt). Each row gives the same five questions to each local condition. The final two columns give the amount of local work and an external comparison. The number of completion tokens is summed over the five responses, and the final column gives the corresponding published DFlash2 category result from [TensorFold on a Spark](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/blob/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a/README.md).

| Category | Plain | DSpark | DFlash2 | Local tokens | Published TensorFold DFlash2 |
|---|---:|---:|---:|---:|---:|
| Coding | 47.7 | 127.3 | 140.6 | 807 | 99.4 |
| Mathematics | 47.4 | 89.9 | 121.7 | 882 | 109.1 |
| JSON | 46.8 | 104.2 | 127.3 | 197 | 114.0 |
| HTML | 47.3 | 109.7 | 113.2 | 1,178 | 98.7 |
| Prose | 47.7 | 57.0 | 61.5 | 911 | 90.8 |
| Narrative | 47.6 | 53.0 | 57.6 | 1,326 | 91.9 |
| Summary | 46.6 | 66.7 | 63.5 | 677 | 88.2 |
| Counting | 47.7 | 98.3 | 163.3 | 1,795 | 152.2 |
| **Mean of medians** | **47.35** | **88.2625** | **106.0875** | **7,773 total** | **105.5375** |

The local answers in all three columns have equal response digests, usage and stop reasons on all 40 prompts. Their sequential rates span just 1.1 tokens per second across category medians. The larger variation in speculative rates therefore requires an explanation in the proposal and verification work. DFlash2 improves the category median in seven categories. DSpark retains a small lead on summarization.

### What one verification round buys

A round begins with a token already chosen by the target. The draft model adds possible continuations. A target pass checks several positions, accepts the longest agreeing prefix and emits the target’s next token at the first disagreement or after a fully accepted prefix. A round that accepts more guesses usually advances the sequence by more positions. It can also take longer if it verifies more rows or uses a more expensive draft network.

For the 40 questions, each method must account for 7,733 output tokens after the first token of each response. The native engine exposes counters for scheduled guesses, accepted guesses, rounds and time in the verification loop. A terminal block can contain work past the visible answer, so progress is calculated directly from usage and the observed number of rounds.

| Local metric | DSpark | DFlash2 |
|---|---:|---:|
| Verification rounds | 2,543 | 1,969 |
| Guesses checked | 9,983 | 9,160 |
| Guesses accepted | 5,323 | 5,876 |
| Milliseconds per round | 37.19 | 43.18 |
| Visible positions after first token per round | 3.041 | 3.927 |
| Seconds inside verification | 94.5824 | 85.0265 |

The larger drafter adds about six milliseconds to an average round. It saves 574 rounds. That leaves 9.56 fewer seconds in verification. The corresponding whole-request saving measured at the client is 9.35 seconds. The agreement in those differences identifies the principal source of the improvement in this experiment. It also shows why a faster isolated draft operation can be a poor predictor of request time.

## What happens if we change only the arithmetic?

The [clock sensitivity experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/06-clock.py) recomputes several rates from the same 120 measured streams. Holding the actual responses fixed eliminates run-to-run timing, cache and token-selection changes. The first two rows below differ only in the endpoint. The third changes the weighting of questions. The fourth weights individual rates by their decode durations. The fifth charges for the entire request.

| Rate in tokens/s | Plain | DSpark | DFlash2 |
|---|---:|---:|---:|
| Mean category median, first through DONE | 47.350 | 88.263 | 106.088 |
| Mean category median, first through last delta | 47.763 | 88.288 | 106.213 |
| Median of all 40, first through DONE | 47.450 | 90.250 | 105.850 |
| Total decode tokens divided by total decode time | 47.461 | 81.678 | 90.727 |
| Total completions divided by total request time | 45.927 | 76.942 | 84.793 |

For the last row, the calculation is

$$
R_{\mathrm{requests}}=\frac{\sum_i N_i}{\sum_i (d_i-s_i)}.
$$

We exclude model startup, warmup and intervals between requests. The entire set of 40 questions took 169.246 seconds with plain decoding, 101.024 seconds with DSpark and 91.670 seconds with DFlash2. A user running this exact queue sequentially would see a 1.85-fold speedup relative to plain. Dividing the two category scores yields 2.24 instead. The difference follows from assigning a short JSON response the same influence within the final score as a long narrative, together with the cost of reaching the first visible event.

The last-event rule changes the DFlash2 category score by 0.125 tokens per second on these same streams. Individual cases are more sensitive. The median delay from last visible event to DONE was 0.085 ms for DFlash2 and the largest was 50.32 ms. A terminal token can be produced in the last visible block or require one more forward pass. The [recalculated statistics](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/06-clock.txt) preserve both cases.

## Why the public ordering can change

With the three-question low-effort client the two native DFlash2 server launches had medians of 72.93 and 71.68. Pooling the 18 requests gives 72.40 tokens per second. DSpark gives 66.03. The [public DFlash2 recipe](https://github.com/sxuff/inkling-2-mini-spark/tree/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2) reports 83.34. With the broader suite the native DFlash2 category score is 106.09 and the printed TensorFold medians give 105.54. These results do not establish a reversal of engine efficiency.

To see why, follow `Engine::render_chat_inkling_effort` in `crates/serve/src/lib.rs`. When the requested effort is zero the native server inserts a completed thought containing `Respond directly.` and opens the answer channel. At low effort it opens the thinking channel. Another implementation may supply only a completed user message, allowing the model to generate its own channel markers. Both servers can accept the same JSON body and give the target different token histories.

An independent same-device control in GB10-009 made that distinction measurable. The public vLLM configuration counted eight fewer prompt tokens on every one of the 40 inputs. It produced 23,684 completion tokens, of which the reasoning text occupied 63,095 characters. Eleven responses reached the length limit. The native zero-effort version produced 7,773 completion tokens with no separate reasoning characters and no length-limit stops. Matching the checkpoint template in a disposable build brought the total to 24,184 tokens and the category score to 102.875. The number of prompt tokens then agreed on all 40 questions. Only one complete response digest agreed across the engines. The [controlled comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/06-matched.txt) includes output lengths and finish counts.

A useful test of a kernel improvement fixes a reference target, verifies identical completions and compares elapsed time over repeated runs. A useful test of a deployed service can instead ask which experience it delivers for a given request. The second question must account for reasoning, truncation and answer quality. Publishing both the clocks and the output accounting allows a reader to choose an appropriate measure.

## Reproduction and review

1. Read the [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/reference/02-experiment-log-and-numerical-results.md) for checkpoint paths, revisions, source digests, command lines and the time of each run. Target verification was fixed in `1017fb0`. The Inco integration was measured at `1d37473`.
2. Use [the source check](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/00-source.sh) and inspect the 40 ordered prompt hashes in [the manifest](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/00-source.txt). The server launcher is [15-serve.sh](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh). Start only one server at a time. The flags `--no-draft`, the default model directory and `--draft` select the three conditions.
3. Inspect the [plain](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/02-plain.txt), [DSpark](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/02-dspark.txt) and [DFlash2](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/02-df2.txt) logs. Each contains two warmups and 40 measurements. From the ticket directory run `python3 scripts/03-summary.py 02-plain.txt 02-dspark.txt 02-df2.txt`. The verifier recomputes rates from integer timestamps and checks the response identities.
4. Run `python3 scripts/06-clock.py` for the endpoint sensitivity calculation. Compare the separate [low-effort results](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/15-check.txt) only with runs using the same output length and aggregation.

## Later

- Evaluate solution correctness separately with an isolated grader. Matching a plain decoder establishes fidelity to that decoder.
- Repeat with many distinct prompts per task to estimate variability over future requests. Five observations per category give a descriptive result for the pinned set.
- Measure concurrent serving separately. A single active stream cannot estimate the throughput or queueing delay of eight occupied slots.
