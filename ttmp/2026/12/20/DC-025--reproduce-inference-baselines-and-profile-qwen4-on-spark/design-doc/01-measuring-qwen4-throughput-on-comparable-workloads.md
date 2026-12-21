---
Title: Measuring Qwen4 throughput on comparable workloads
Ticket: DC-025
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/gaps.rs
      Note: Instrumented runner
    - Path: repo://crates/cuda/src/round_timing.rs
      Note: Clock boundaries
    - Path: repo://tools/decoding-compiler/capture.py
      Note: HTTP client and operator control
    - Path: repo://ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/paired.py
      Note: Frozen panel and trial protocol
    - Path: repo://ttmp/2026/12/20/DC-024--compile-inference-programs-to-cuda-with-ctk/scripts/06-live.py
      Note: Counting fixture
ExternalSources: []
Summary: "Reproduce historical and current Qwen4 measurements under matching prompts, cache state and clocks. Locate the cost that a compiler change could remove."
LastUpdated: 2026-12-20T18:53:57.456720298-05:00
WhatFor: "Guide a new contributor through the current code, decisions and qualification for DC-025."
WhenToUse: "Use before running a new performance panel or attributing a throughput change."
---

# Measuring Qwen4 throughput on comparable workloads

Two tests of Qwen4 on the same DGX Spark reported 110.87 and 162.26 tokens per second. Did the new compiler make inference faster? An intern taking this ticket will build the comparison that can answer that question. The first task is to define one unit of work that both builds perform. A timer by itself cannot establish that the work was equivalent.

This chapter separates three activities. We can reproduce arithmetic from archived observations today. Reproducing the original experiment requires the same inputs and executable or a documented rebuild. Measuring a change requires running a matched pair of builds on the same machine. The offline experiment here accomplishes the first activity. The next two are implementation work.

## What a generated token costs

A tokenizer converts the input text into integer IDs. **Prefill** evaluates that prefix and prepares the model's reusable state. A **prefix hit** means the runner found state for some of those IDs. Reusing 43 of 43 prompt tokens removes much of the prefill work from the timed request. The first output token and the subsequent decode loop have different costs.

Ordinary decoding produces one target draw per step. In DFlash2 speculative decoding a smaller model proposes a sequence and Qwen4 evaluates several positions together. A verification round of width four evaluates a row for the current input token, called the anchor, and three proposed inputs. The first mismatch ends the matching prefix. With three matches the round can produce four outputs. The callback that sends IDs may deliver fewer if the caller reaches the output budget.

Consider the warm counting task from DC-024. It asked for integers separated by spaces and stopped after 32 output tokens. The engine made one first draw and eight width-four rounds. It matched all 24 draft candidates. The last round delivered three IDs. Evaluating 33 positions was sufficient to deliver 32 IDs. A harder completion can require many more target passes for the same output length.

### A diagram of the clocks

```text
client   send ------------------------------- complete
worker     queue | prefill | draw | submit .. fence
GPU                projection       [verification]
sends                         1                 2..5
                               repeat until output 32
```

A fence is the point at which the host waits for preceding GPU work to finish. The server can send several outputs immediately after one fence. A short gap between two arrivals says little about how long the model took to produce them.

- **HTTP throughput** pools the server's completion-token counts and divides by the sum of client request durations through stream completion. This is the historical single-request metric.
- **Worker throughput** uses the service interval. In the programmable API `queue_us` and `run_us` are distinct. A queue delay can lower client throughput with unchanged device work.
- **Post-first-send throughput** counts sends after the first and divides by the time from first to last send. A one-token response supplies no such interval. Report its first-token time separately.
- **Inter-token latency** uses adjacent sends within the same invocation. Keep client chunk gaps separate because one decoded text fragment may span tokens.

The first model comparison should use the same HTTP clock on both builds. A GPU-only comparison is useful after the client difference has been located.

## Recompute the evidence on a laptop

Source references below use `lunatic-local` at `5179ac4`. From the repository root run the ticket's analysis with Python 3.

```sh
s=$(echo ttmp/2026/12/20/DC-025*/scripts)
python3 "$s/01-clock-comparison.py"
```

The relative path `ttmp/2026/12/19/DC-011*/scripts/` contains the historical study, and `ttmp/2026/12/20/DC-024*/scripts/` contains the counting test. The script reads DC-011's `evaluations.jsonl` and DC-024's `graph.jsonl` in separate groups. It checks prompt hits and calculates two summaries of exactly the same historical rows. An **arm** is one policy under test. Each historical arm has 26 requests, comprising two orders over 13 held-out first turns.

| Historical arm | Pooled HTTP tokens/s | Mean of individual rates |
|---|---:|---:|
| Ordinary | 60.620 | 60.546 |
| Stock DFlash2 | 110.872 | 120.392 |
| Fitted width rule | 115.584 | 125.626 |
| Fitted rule with prior routing information | 113.826 | 123.771 |

Averaging rates moves the stock estimate by 9.52 tokens/s without changing the implementation. A short fast request has the same weight as a long slow request in that average. Pooling weights by elapsed time and answers how many tokens the whole serial run delivered per second. Use the latter for the historical comparison. Publish per-request measurements as well.

In the six paired scale tests in DC-024 the unchanged programmed sampler and the multiplier both matched 144 out of 144 proposals. Their median client rates were 162.246 and 162.255 tokens/s. Pooled worker rates were 163.753 and 163.592. The sign of this small apparent difference depends on the summary. The old and new studies also used different prompts, output budgets, width controllers and API paths. A quotient of their headline rates cannot identify a compiler effect.

### What counts as a real benchmark?

The best available mixed-workload evidence is the DC-011 held-out panel. It used single-user, greedy Qwen4 on GB10, seed 42, reasoning disabled and a 64-token output limit. Each policy delivered 1,554 tokens across the two orders. Four requests ended at a stop and 22 reached the limit. All 364 measured calls across the 14 arms had full prompt hits after priming. Server send gaps at the 95th percentile were 17.86 ms for ordinary decoding, 28.91 ms for stock DFlash2 and 28.41 ms for the fitted policy. Higher throughput can coexist with longer gaps because verification returns bursts.

The reducer also recomputes the following per-prompt HTTP rates. Each row represents one held-out first turn repeated in both orders. Treat the category name as a way to find the prompt. A single prompt cannot establish an average for a field like programming.

| Prompt | Stock DFlash2 | Fitted width |
|---|---:|---:|
| Writing | 77.69 | 76.32 |
| Coding | 168.22 | 171.17 |
| Extraction | 90.74 | 105.82 |
| Summarization | 107.25 | 117.51 |
| Retrieval augmented generation | 87.87 | 86.45 |

All 13 rows are in `scripts/02-results.txt`. The archive's family-paired 95 percent interval for the pooled gain of 4.25 percent runs from 0.95 to 8.17 percent. The fitted controller changes the requested width using features available at decision time. The result measures that policy on those prompts. It is not an official score for the full Spec-Bench suite or evidence of a gain from DC-024's generated score arithmetic.

## Decide which comparison to run

The primary domain is the single-device, single-slot GB10 Qwen4 HF target with the corresponding DFlash2 draft. Use the historical 4,096-position context and 512-token prefill chunks for those reproductions. Keep greedy generation, tokenizer, reasoning setting, template, stops, limits, graph policy and prefix state fixed within a pair. Seeded draws are a separately labeled repeatability check. Multi-user queue capacity and model quality need other experiments.

Run two distinct comparisons.

1. **Historical throughput.** Reproduce the DC-011 held-out protocol on its measured `65568f6` engine and on the candidate. The original pilot used a different revision. In `ttmp/2026/12/19/DC-011*/scripts/` read `03-protocol.md`, `schedule.json` and `evaluate-manifest.json` before building. Keep the selected IDs, paired orders and fitted definitions frozen. Do not train on the evaluation questions. Reproduce the original arms for historical reporting, including ordinary, stock, loaded equivalent and fitted variants.
2. **Marginal cost of generated code.** On the current build use `ttmp/2026/12/20/DC-024*/scripts/04-live.inference` and `06-live.py`. Match Program against Identity and Scaled. Program writes back the current temperature, retaining the same programmed sampler. Identity adds multiplication by one, which the compiler may remove. Scaled multiplies by one half. Compare the clamped example separately because it changes the sequence. For the mixed workload, run the same source modes on the frozen prompts through the same API for both arms.

The earlier engine lacks the new typed handler. Use the common historical chat endpoint to compare engine revisions and the current programmable endpoint to isolate the new handler. Implementing a translation layer on the old engine would change the baseline itself.

## Implementation sequence

### 1. Freeze inputs and preserve provenance

Create a fresh run directory under this ticket's `scripts/` for every acquisition. Use the existing frozen schedule as the authority. Record the model shard identities, tokenizer and configuration digests, source and submodule revisions, release binary digest, driver, graph options, clock source, launch flags and concurrent GPU activity. Configuration files alone cannot identify the weights. Keep access files and raw private prompts out of the evidence.

The original protocol pins the Spec-Bench question file and checks its bytes in `paired.py::questions`. Locate the exact input via `00-runbook.md`. Its smoke-test selection and the later held-out split serve different purposes. The commands below inspect the existing interface and run its local protocol tests.

```sh
p=$(echo ttmp/2026/12/19/DC-011*/scripts)
python3 -B "$p/paired.py" --help
python3 -B "$p/test_paired.py"
```

Use `freeze` to reconstruct fixed artifacts in a clean working directory. Compare the result against the archived schedule and artifact digests. Reuse the frozen fitted definitions when comparing releases. `probe` and `fit` belong to a new training experiment. If a rebuilt binary differs from the archive, label the result a rebuild and retain both identities.

### 2. Collect matched records

On the Spark, use a dedicated server in tmux. Check model fit and preserve the sidecar. Use the protocol's private program socket with no preexisting attachments and a loopback port. `paired.py::acquire` uses `Operator` and `chat` from `tools/decoding-compiler/capture.py`. Its `evaluate` command runs from the prepared working directory with the compiled definitions and question file. The script's `trial` installs a recorder and any policy, primes, replaces the same definitions for clean counters, measures, drains and detaches. Do not share that socket with an interactive workbench.

Extend the existing acquisition and report scripts in the new ticket by importing their reusable logic or extracting a shared entry point under `tools/decoding-compiler` for the historical and current trials. Keep the archived collectors unchanged as reproducible inputs. The following pseudocode specifies the pairing.

```text
for order in frozen_schedule:
    for question, policy in order:
        prime with the same question and policy
        collect the measured response to completion
        join token IDs, ordered rounds and usage
        record actual cache hits and all losses
        store under (question, order, policy, build)
        retain the first differing ID and position
```

The resulting data have two dimensions. For example, look up the key (coding question, forward, base) and read the old-build and new-build records side by side. That pair tests an engine change. Hold the new build fixed and compare base with the fitted policy for a policy change. The first pairing cannot tell us the effect of the fitted selector.

Add the build identity to the acquisition manifest. In the reducer, join builds on question, order and policy. A pair must agree on prompt IDs, requested parameters and the cache condition being studied. Compare finish reason, delivered IDs and usage before assigning a fixed-output speed change. Report unmatched, incomplete and divergent cases alongside the full panel. Do not silently remove the slow cases.

### 3. Attribute elapsed time

Start with the historical reducer in `estimate.py::report` and recompute the rate ratio from sums. Resample whole question families with both orders and every arm together, following the archived paired interval protocol. The repeated orders share the same question and cannot count as independent prompts. Publish the per-family effects to expose regressions hidden by the aggregate.

Then inspect `crates/cli/src/bin/perf_qwen4_cuda/gaps.rs`. The `--study-gaps` experiment uses `Qwen4Cuda::round_timeline` in `crates/cuda/src/round_timing.rs`. It separates host preparation, submission, stream events, callback and resolution time. Collect unmarked controls, marked runs and matched direct runs. Name cold compilation, module load, capture and upload separately using `execution.logit_map`. An event interval on a stream can overlap host work. Adding both intervals counts the overlap twice.

Use the DC-010 capture and reduction scripts for the exposed gap between the last producer and the next graph. For an observed total time T and removable portion H, eliminating H entirely at fixed work would give a relative gain H divided by (T minus H). This is a bound under the stated attribution, not a prediction.

### 4. Add a realistic Relay coding task

Use a separate service workload to answer a different question. How long does it take to receive a working artifact and then revise it in the same conversation? The previous Sudoku demonstration motivates a reproducible two-turn task. In an isolated Relay example project, request a self-contained Sudoku board with keyboard entry and validation. Then request pencil marks while preserving the existing interaction. Use synthetic inputs and save the exact messages, tool definitions, successful tool responses, model mode, budget and stop reasons. Use the same project snapshot for each trial and provide no access to a personal checkout.

For a **fixed-input replay**, send identical serialized conversation prefixes and tool results using `tools/decoding-compiler/infer.py::Client.infer`. Capture `tool.delta` times as well as text. Record the first visible code fragment, final tool call, completion and total delivered IDs. Record the actual context and output limits from the deployment used for that workload. For each turn start the timer at submission and end it at the last required tool or answer completion, retaining intermediate model clocks. Keep the initial cold run separate from any prime. Verify fit and report the actual prompt and output lengths. A 64-token microbenchmark cannot complete this task. For a **live quality check**, execute the turn loop in `workbench/server/turn.ts` with the same permission settings. Verify that a browser can open the artifact, edit a permitted cell, reject an illegal entry and retain pencil marks. Record failed and truncated runs. If tool calls differ, report task success and elapsed time without claiming equal model work.

Cross these inputs with two prefix conditions. Measure an initial request with no reusable prompt state and then an append-only follow-up retaining the preceding conversation. Record the actual cached token count rather than inferring it from the turn number. Keep model load, first compilation, prompt reuse and graph reuse as separate dimensions. The historical DC-011 recorder collects events at the end and its 64-token limit keeps the expected count within its 256-event queue. The short DC-024 fixture already uses streaming. Do not simply increase the historical recorder's token limit. For longer runs, drain streaming events during generation, reconcile final counters, and mark ID comparisons incomplete on any loss. Avoid sending private transcript data to the research archive.

## Review and handoff

An acceptable result contains the reproducible manifest, raw paired records, reducer, mismatches, timing breakdown and a decision for the next optimization. Demonstrate that the reducer flags a changed token, an unequal prefix hit and a missing completion. Verify that a repeated identical input gives a zero paired difference when the same recorded file is used as both sides.

The current script is a local diagnostic. It does not reproduce the GPU run. A negative performance result is useful when it identifies an expensive operation or eliminates an implausible explanation. DC-026 through DC-029 should each inherit this comparison protocol and state which interval their change could actually reduce.

## Later

- Concurrent service testing requires an arrival schedule and queue measurements independent of the one-slot comparison.
- Other GPU architectures need separate binaries and a new accounting of execution shapes.
- Retraining the controller needs a separate development split to preserve the held-out comparison.
