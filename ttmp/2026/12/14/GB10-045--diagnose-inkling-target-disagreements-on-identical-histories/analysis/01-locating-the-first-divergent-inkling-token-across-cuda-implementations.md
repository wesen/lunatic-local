---
Title: Locating the first divergent Inkling token across CUDA implementations
Ticket: GB10-045
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: Benchmark injection point
    - Path: repo://crates/cuda/src/runner.rs
      Note: Teacher-forced position and logits
    - Path: repo://crates/cuda/src/weights.rs
      Note: Optional dense and output projection conversions
ExternalSources: []
Summary: Check how often and why Inkling targets differ when both engines consume precisely the same tokens.
LastUpdated: 2026-12-14T13:32:36.841657798-05:00
WhatFor: ""
WhenToUse: ""
---

# How to compare Inkling decoders when the reference also changes its answer

> [!summary]
> A faster Inkling decoder sometimes chose a different token from a published vLLM configuration. On identical prefixes, ordinary and speculative vLLM also made different choices. An independent calculation from the checkpoint then exposed a real defect in the native attention path. Correcting the order of scaling and clipping raised native agreement with the FP32 reference from 752 to 816 of 860 distinct histories, with almost no measured change in single-token speed.

## Define a comparison that can identify a cause

The question arose during [[PROJECT REPORT - GB10-009 - Why the same Inkling prompts give different speculative decoding rates|matched DGX Spark inference measurements]]. Two implementations of Inkling-2-Mini had different generation rates and produced different strings even with temperature zero. Should the faster one be considered less accurate? That depends on the quantity being compared and on what can serve as an independent reference.

A language model produces a vector of logits $z(h)$ for the next token given a history $h$. Greedy decoding selects the largest component. If two implementations select different tokens, the very next call receives different histories. Counting equal tokens at corresponding positions of two completed answers therefore confounds numerical differences in the target with changes of input. Conversely, agreement on a few completed answers can conceal changes in the score distribution on other histories.

There are three measurements worth keeping separate.

- A **free run** lets the engine append its own predictions. Its common prefix with a second run identifies the first divergence that both engines evaluated on the same input.
- A **forced history** supplies the exact sequence of token IDs preceding the position of interest. Every engine receives the same input even if it would have generated a different continuation.
- An **independent arithmetic calculation** evaluates the stored checkpoint using a separately implemented numerical path. It tests fidelity to the specified computation, with its own precision assumptions. It cannot establish whether a paragraph or mathematical argument is correct.

This experiment uses single-request, greedy inference on a DGX Spark with one GB10. It concerns the particular Inkling-2-Mini checkpoint and numeric configurations recorded in the ticket. It does not rank all implementations of vLLM or determine which runtime should serve a different workload.

## Reconstruct the inputs at the token boundary

The reference checkpoint was `thinkingmachines/Inkling-2-Mini` at revision `ed40e7da625f594fc9c4990f5f66be24873c22d7`. The original 19,526,019,168-byte shard has a recorded SHA-256. It contains quantized expert weights and BF16 dense tensors. Optional conversions at load or execution time can change the arithmetic even when the input files are identical.

The [fixture builder](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/00-fixture.py) reconstructs the prompt IDs and two sets of 160 generated IDs for each of three prompts covering code, mathematics and prose. It checks the archived counts and digests, then writes [a JSON record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/00-fixed.json) and the corresponding Rust slices. Working from numbers avoids converting an output string back through a tokenizer. A whitespace change or an automatically inserted special token would change all later histories.

The external comparison uses the same pinned image, weights, source overlays and serving configuration in both modes. The speculative configuration enables a DFlash draft with seven proposed tokens. The ordinary control removes that option. The [client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/02-client.py) submits raw token arrays to `POST /v1/completions`. It sets `temperature=0`, `top_p=1`, `add_special_tokens=false` and requests token IDs. The fixed-length probes ignore the end-of-sequence token so each observed sequence contains the requested number of decisions. These are controlled diagnostic requests.

```mermaid
flowchart TD
  I["Same prompt IDs"] --> A["Archived speculative continuation"]
  I --> B["Archived native continuation"]
  A --> C["Enumerate histories before each output"]
  B --> C
  C --> D["Native single-row target"]
  C --> E["External prompt scores"]
  C --> F["External last-row requests"]
  C --> G["Independent checkpoint calculation"]
  D --> H["Join by exact token history"]
  E --> H
  F --> H
  G --> H
```

The first free-run check asks each external mode for IDs with and without score collection. All 480 IDs in each mode stayed unchanged. Enabling the draft, however, changed the common prefix length.

| Prompt | Speculative vs archived speculative | Ordinary vs speculative | Speculative vs original native | Ordinary vs original native |
|---|---:|---:|---:|---:|
| Code | 160 | 50 | 50 | 53 |
| Math | 160 | 29 | 4 | 4 |
| Prose | 160 | 43 | 43 | 44 |

The archived external and native continuations have 97 equal initial generated tokens across the three prompts. Each prompt also contributes a shared history immediately before the first disagreement. Thus the two sets of 480 histories have 100 duplicates, leaving 860 distinct inputs. Counting the same prefix twice would give extra weight to positions before the runs diverged.

## Observe one next-token decision in two ways

A server can score the tokens in a supplied prompt or generate the next token after that prompt. In the first method, the score for an existing token comes from the state immediately before it. In the second, the desired history ends at the final supplied token. A single long prompt can provide hundreds of scores. A last-row comparison requires a separate request for each history.

```text
for continuation in [external, native]:
    sequence = prompt + continuation
    scores = prompt_logprobs(sequence)
    for i in 0 .. length(continuation):
        history = sequence[0 : length(prompt) + i]
        supplied = scores[length(history)]
        generated = completions(history, max_tokens=1, logprobs=2)
        save history, supplied, generated, continuation[i]
```

The prompt and last-row methods are mathematically related, but serving software can choose different execution shapes for them. We observed 472 equal winners out of 480 on the external histories and 467 of 480 on the native histories. On the external set the two procedures agreed with the original speculative choices 458 and 457 times respectively. A second full run reproduced every reported decision and aggregate count in the reduction. It added evidence of repeatability, without adding any new histories.

The distinction is especially clear at zero-based math position four. The two leading alternatives encode the text ` asks` and ` wants`, including the leading space.

| Request submitted to ordinary vLLM | Log probability of ` asks` | Log probability of ` wants` | Winner |
|---|---:|---:|---|
| Original free run | −0.451097 | −1.013536 | asks |
| One next token after 48 IDs | −0.612952 | −0.780503 | asks |
| Score that row inside a 49-ID prompt | −0.759844 | −0.630993 | wants |
| Score inside the complete archived continuation | −0.504738 | −0.925978 | asks |

This table compares recorded scores for the same predecessor history. It demonstrates sensitivity to the method of evaluation. It does not identify a specific external kernel or prove that later tokens were read by a causal layer.

## Test precision choices before changing production code

The native experiment used four binary choices. Bit zero selected dense input conversions, bit one the attention output weights, bit two the vocabulary projection and bit three the key/value cache. All sixteen combinations were tested against the external forced histories. The fastest original policy enabled all four. Eliminating every optional conversion was the simplest candidate for increasing agreement.

| Native mask | Matches to 480 external decisions | Mismatches |
|---|---:|---:|
| 15, original fast policy | 433 | 47 |
| 0, optional conversions disabled | 434 | 46 |
| 6, most matches in this panel | 443 | 37 |
| 12 | 432 | 48 |

Removing all conversions recovered just one net match. More importantly, choosing mask six on these counts alone would optimize for the behavior of one external execution path. Among the original 47 disagreements the ordinary external last-row procedure favored the speculative winner 34 times, the native winner eight times and another token five times. The [[PROJECT REPORT - GB10-046 - Evaluating Inkling directly from its quantized checkpoint on DGX Spark|independent FP32 calculation]] gave counts of 37, six and four. At the first code and prose disagreements, the original native target and the ordinary external path both chose the independent winner. At the first math disagreement, native chose the other candidate.

The [[PROJECT REPORT - GB10-048 - Tracing native Inkling activations to the first numerical divergence|activation-level investigation]] isolated an incorrect order of operations in [the fused native attention calculation](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/cu/inkling2_attn.cu). The learned scale changes the vector whose norm controls clipping. Clipping that vector before applying the scale can leave a magnitude different from the intended one. Applying the scale before the clipping decision increased the number of FP32 winners reproduced by the native fast path from 752 to 816 of the 860 distinct histories. The full-sequence external prompt procedure reproduced 827. The remaining differences justify retaining tests on multiple execution shapes.

## Interpret speed and quality with their original denominators

On separate paired timing runs the original and corrected ordinary native paths measured 47.477466 and 47.480300 steps per second. That change of 0.006% was much smaller than the observed spread across the four pairs. The measured prompt rate rose from 1,309.616088 to 1,322.353106 tokens per second. The score-collection runs above transfer additional data and make many short requests. Their total elapsed time cannot estimate interactive decoding speed.

A further limitation is that an API returning the top two alternatives does not expose the probability of every possible target. Only 473 of 480 external labels and 461 of 480 native labels were present in those last-row results. Averaging negative log probability over only the labels that happened to appear can systematically omit unlikely tokens. The [[PROJECT REPORT - GB10-049 - How to measure Inkling precision and throughput on DGX Spark|full-distribution follow-up]] therefore evaluated 768 additional histories using full vectors. Against its FP32 reference the external prompt, external last row and native default selected the leading token on 754, 757 and 755 histories respectively. They differed on distributional scores as well. In the same follow-up disabling all four conversions reduced the measured step rate by about 33%.

The evidence supports repairing the arithmetic and retaining the fast conversions as the ordinary operating point. A task that places greater value on a particular distributional error measure may make a different choice. A raw match count against one speculative server is insufficient to make that decision.

## Reproduction and remaining scope

Start with the [running experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/reference/02-experiment-log-and-numerical-results.md) for image digests, input checksums, launch commands and the failed probes. The [comparison program](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/04-contrast.py) checks history alignment and verifies that a reported maximum agrees with the emitted ID. Compare the [first complete reduction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/04-full.txt) and [replication](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/05-full.txt). Only the two raw stream hashes changed.

## Later

- Use task-specific grading on independently selected prompts to measure correctness of answers. The experiments here measure a numerical model property.
- Inspect the external execution schedule if the cause of the prompt-length reversal matters for deployment. The current observations establish where it occurs.
