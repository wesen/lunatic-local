---
Title: Testing greedy Inkling answers across native CUDA and vLLM
Ticket: GB10-047
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/runner.rs
      Note: Native generation and stop callback
    - Path: repo://ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/00-cases.json
      Note: Frozen independent keys
    - Path: repo://ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/02-score.py
      Note: Primary and secondary metrics
ExternalSources: []
Summary: Compare completed answers on deterministic tasks where correctness is independent of either inference runtime.
LastUpdated: 2026-12-14T13:39:56.976532639-05:00
WhatFor: ""
WhenToUse: ""
---

# When two Inkling decoders disagree on tokens and agree on the answer

> [!summary]
> On one DGX Spark, two vLLM configurations returned identical final answers on forty greedy Inkling-2-Mini tasks. Their generated token lists matched on seven. The corrected native CUDA runtime matched its own speculative decoder on all forty lists. Both native paths missed one sum. The arithmetic error, the numerical fidelity of the implementation and the agreement between decoders each require a separate test.

## Three questions about the same generation

Suppose a developer changes an attention kernel and observes a different completion. A useful first question is whether both programs received the same input IDs. A second is whether they assign different probabilities to the same next token given the same history. A third is whether the returned answer still satisfies the request. This chapter describes an experiment on the third question with enough instrumentation to connect it to the first two.

Inkling-2-Mini can generate an internal reasoning message before it generates the assistant text returned to a client. For a greedy decoder, let $x$ be the prompt IDs, $z_i$ the generated ID at position $i$, and $f$ the numerical implementation of the model. At each step the program chooses

\[
z_i = \operatorname{argmax}_{j} f(x,z_0,\ldots,z_{i-1})_j.
\]

The first unequal choice occurs under identical input histories. After that choice, even implementations with the same arithmetic will receive different conditional inputs. Counting every later mismatch as an independent numerical error would systematically overstate the evidence. Conversely, two different continuations can satisfy a uniquely checkable instruction. Both properties matter when investigating results from [[PROJECT REPORT - GB10-009 - Why the same Inkling prompts give different speculative decoding rates|the earlier Inkling speed comparison]].

For this experiment I fixed four definitions.

- **Complete equality** requires the two generated ID vectors to have the same length and the same entry at every index, including the stop token.
- **Answer equality** compares the assistant text. An additional check compares its underlying ID vector.
- **Format validity** checks that the answer has the requested type, spelling or structure.
- **Task success** requires a complete generation with the correct value and format. A matching value inside a truncated response does not pass.

Two programs can agree on an incorrect answer. The evaluation therefore needs an answer key constructed independently of either model output.

## Building a small evaluation with an independent key

The [case generator](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/00-cases.py) uses a fixed random seed. Its inputs and expected results were committed before inference. The main reasons to keep this panel small were to make every missed answer auditable and to reuse the forty-request scale of the earlier application experiment. Each family has ten examples. Ten permits two instances of five arithmetic operations and one lookup in each successive tenth of a list.

| Family | Construction | Required result |
|---|---|---|
| Arithmetic | Generate operands and evaluate a precise expression with integer operations | One base-ten integer |
| JSON | Generate twelve objects and ensure a unique largest count in one group | Two keys, a string ID and an integer count |
| Copy | Choose one of six mixed-case, hyphenated fields | Exact characters from the requested field |
| Retrieval | Place a unique six-digit value in a ledger of 100 records | Six digits belonging to the queried record |

These tests cover computation, short structured output, literal transcription and retrieval past the model's 1,024-token local window. The retrieval prompts have at most 1,248 tokens. No claim about retrieval at 32,768 tokens follows from these examples. Prompts and keys are available in the [frozen evaluation set](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/00-cases.json). The inference runner sees only a [separate file of prompts, limits and keys identifying the cases](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/00-input.json).

The [grader](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/02-score.py) accepts surrounding whitespace, compares complete strings for the three scalar families and parses JSON structurally. Object key order has no significance. Duplicate keys fail. A floating-point value such as `24.0` fails the integer type check even if conversion to a number would yield the expected value. A secondary diagnostic allows a single Markdown fence. It changed no scores.

Before running the model, the grader checked the forty answers themselves, forty fenced variants and 160 malformed or contaminated strings. These fixtures catch a common scoring mistake in which the presence of the correct digits in a longer explanation earns a pass.

## Establishing a common prompt and a common output channel

The native [instrumented runner](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/03-native.rs) calls `render_chat_inkling_effort` with low reasoning effort. The native renderer ordinarily appends two assistant markers. The harness removes those two markers to match the checkpoint's low-effort template, then encodes the text, resets the runner and calls `CudaEngine::generate_stream` without a sampling object. The callback stops when ID 200006 appears.

The [vLLM client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/04-client.py) submits a single user message to `POST /v1/chat/completions` with `temperature=0`, `top_p=1`, `reasoning_effort="low"`, `max_tokens=1024` and `return_token_ids=true`. This gives us the actual model inputs and the generated tokens in addition to the assistant content. Every prompt vector matched across the six runs. Each run used 18,000 input IDs, with individual lengths from 39 through 1,248. The longest response used 230 IDs, well within the chosen cap.

```mermaid
flowchart TD
    A["40 prompt strings and separate answer keys"] --> B["Native chat renderer with matched prefix"]
    A --> C["vLLM chat API with returned IDs"]
    B --> D["Assert equality of all prompt IDs per case"]
    C --> D
    D --> E["Greedy completion through end of sampling"]
    E --> F["Compare full ID list including control tokens"]
    E --> G["Decode assistant text channel only"]
    G --> H["Check completion, type and value against frozen key"]
    G --> I["Compare to HTTP content where available"]
```

The [common decoder](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/01-answer.py) loads the checkpoint tokenizer and verifies the control IDs before it reads a row. In this panel every completion had a model marker, a thinking marker, a message boundary, a second model marker, an assistant text marker, a message boundary and an end-of-sampling marker. The decoder processes channel transitions in sequence.

```text
phase = inactive
for id in generated_ids:
    if id is model_start, message_end or sampling_end:
        phase = inactive
    else if id is thinking_start:
        phase = thinking
    else if id is text_start:
        phase = text
    else if phase == text:
        append id to answer_ids
return checkpoint_tokenizer.decode(answer_ids)
```

All 80 HTTP answers matched the decoded text exactly. All 240 generations ended with the expected stop ID. The common decoder lets us grade the native direct runner and the HTTP responses with one procedure. These timings have different start and end points and cannot support a speed comparison.

## Results on the six conditions

Four configurations were planned initially. A separate layer-by-layer investigation then discovered that native CUDA applied a learned scale on the wrong side of a clipped normalization. The original runs remain in the record. I added the corrected ones as an explicit follow-up using the same frozen inputs. The code change is `cd83701`. Both native speculative runs used the Inco DFlash2 draft.

| Configuration | Correct answers | Format valid | Reasoning IDs | Assistant text IDs | Total generated IDs |
|---|---:|---:|---:|---:|---:|
| Native original, direct | 40 | 40 | 3236 | 357 | 3873 |
| Native original, speculative | 40 | 40 | 3236 | 357 | 3873 |
| vLLM ordinary | 40 | 40 | 3446 | 357 | 4083 |
| vLLM speculative | 40 | 40 | 3611 | 357 | 4248 |
| Native corrected, direct | 39 | 40 | 3501 | 357 | 4138 |
| Native corrected, speculative | 39 | 40 | 3501 | 357 | 4138 |

Each total also includes 280 control IDs, seven for each request. The largest difference in total generation length is 375 IDs, exactly the difference in reasoning length. Thus a benchmark with a natural stop condition can show different completion times even when both implementations have identical tokens per second. Reporting both response time and the number of generated IDs makes that effect visible.

| Pair | Equal complete ID lists | Equal answer ID lists |
|---|---:|---:|
| Native original direct and speculative | 40 | 40 |
| Native corrected direct and speculative | 40 | 40 |
| vLLM ordinary and speculative | 7 | 40 |
| Corrected direct and vLLM ordinary | 5 | 39 |
| Corrected direct and vLLM speculative | 3 | 39 |
| Original direct and corrected direct | 0 | 39 |

In the 33 cases with different vLLM reasoning, the median shared prefix within the reasoning message was 15 tokens. The range was 2 through 78. These measurements locate the divergence within the response. Distinguishing a different numerical path for batched verification from an incorrect acceptance decision requires a fixed-prefix replay or an instrumented verification round.

The corrected native proposal path accepted 3,305 out of 5,381 drafted IDs over 862 reported rounds. Its exact match with the direct run is meaningful because the engine actually used proposals. These forty cases supply a regression test for this particular greedy configuration. Other contexts, draft models and sampling policies remain separate domains.

## Examining the arithmetic error

Case `arithmetic4` asks for the sum of the multiples of 13 in the closed interval from 42 to 389. The first multiplier is $\lceil 42/13\rceil=4$ and the last is $\lfloor 389/13\rfloor=29$. The terms run from 52 to 377. The key generator enumerates them. An independent closed-form check gives

\[
S = \frac{(29-4+1)(52+377)}{2} = 5577.
\]

Both corrected native runs returned 5616. The difference is 39, which is also the preceding multiple of thirteen. This is consistent with a lower-bound mistake. The final value alone cannot identify the computation that produced it. The format passed, the generation stopped normally and both native decoders agreed exactly. The task still failed.

For the comparison between corrected direct and ordinary vLLM there is one discordant prompt. Conditioning on one discordance, a symmetric sign model assigns probability one half to each direction. The exact two-sided probability is one. These hand-constructed cases support neither a declaration of equivalence nor a reliable ranking of general task quality. Repeating the same deterministic input in a second decoding mode would double-count the observation.

## What should be kept in the implementation

The normalization repair implements the checkpoint equation. The old program scoring one additional task correctly is insufficient grounds to retain the old equation. Check [the activation traces and isolated reproducer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/reference/02-experiment-log-and-numerical-results.md) to review that decision. For an inference implementation, the tests have distinct roles.

1. Verify the mathematical operator on inputs that distinguish the two candidate equations.
2. Compare probability distributions on identical histories to estimate numerical differences.
3. Exercise direct and speculative decoding with the same runtime and compare complete ID lists.
4. Grade independently verifiable answers, retaining each counterexample even when the numerical implementation improves.

The [experiment log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/reference/02-experiment-log-and-numerical-results.md) lists commands, hashes, time windows and working directories. The [per-case scores](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/05-results.txt), [channel checks](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/06-check.txt) and [token accounting](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-047--compare-inkling-answer-correctness-with-independent-task-checks-on-gb10/scripts/07-locations.txt) can be regenerated from the six compressed logs without running either model. Commit `1f2783d` records the measured outputs alongside both analysis programs.

## Later

- Evaluate a new set of interval sums with systematically varied endpoints to measure whether this error generalizes.
- Test naturally sampled completions with a probability-based method. Exact greedy ID equality does not describe a sampling distribution.
- Measure the service's default prompt rendering separately to quantify the effect of the two assistant markers.
