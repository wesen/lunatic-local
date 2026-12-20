---
Title: Measuring verification width and the cost of previous expert observations
Ticket: DC-011
Status: active
Topics:
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Paired greedy HTTP trials with fixed-shape probes and independently fitted width selectors."
WhatFor: "Repeat the measured width and route comparisons on one GB10."
WhenToUse: "Use with the exact revision, weights and server settings in the run record."
---

# Measuring verification width and the cost of previous expert observations

This experiment concerns one Qwen4 DFlash2 request at a time. A controller can request four or eight verification rows once an ordinary block is ready. The question is whether the cost of the preceding expert dispatch helps choose between them. During diagnostics the controller can see the preceding footprint, and a separate observer records the current dispatch after it resolves. At deployment each action must depend only on facts available when the action runs.

The comparison is diagnostic. The DC-013 cross-prefill control found different continuations on this backend. Even exact agreement between an arm and its paired ordinary token sequence does not qualify the underlying state handoff.

## Which measurements belong together

Use the [pinned Spec-Bench file](https://github.com/hemingkx/Spec-Bench/tree/fd2c1cd7d2201ef71db4c5f4e455008f017967bf). Check its byte digest before extracting any prompts. `schedule.json` names one ordinary development example, one tuning example and one evaluation example in each of the 13 raw categories. Keep all turns of a question together. Use its first turn for inference.

The first example in each category belongs to the original pilot. Sort the remaining IDs by SHA-256 of their decimal form, then use the first for tuning and second for evaluation. The selection uses no observed latencies. The 39 chosen IDs have distinct first-turn text. Related subject matter can still occur across questions. Eight categories come from MT-Bench, so an average over these categories does not estimate the full benchmark mix.

The paired pilot measured 156 HTTP calls in 92.47 seconds. It provides a planning estimate of 432 seconds for the new 364 measurements and their 364 immediate primes. Compute a pilot effect per family by combining both passes before taking each rate ratio. The observed sample standard deviations in percentage points were 0.435 for loaded relative time, 4.511 for confidence throughput over stock and 1.048 for group throughput over confidence. With 13 independent families the approximate half-widths of a normal 95% interval would be 0.24, 2.45 and 0.57 percentage points respectively. The calculation uses `1.96 * sd / sqrt(13)`. One question per category with both orders therefore gives an economical diagnostic at the scale of the proposed 1%, 5% and 3% thresholds. These estimates do not imply sufficient precision for every category or every new strategy.

## Freeze, collect, fit and evaluate

Run authoring commands from the repository root on the machine with the parser dependencies documented in `tools/decoding-compiler/PROGRAMS.md`. The estimator was exercised with Python 3.11 and NumPy 1.26.4. The server-side Python process uses only the standard library and the existing DC-012 helpers.

```sh
ticket=$(echo ttmp/2026/12/19/DC-011*/scripts)
run=/tmp/dc11-frozen
python3 -B "$ticket/paired.py" freeze \
  /tmp/dc011-heldout-questions.jsonl "$run"
python3 -B "$ticket/test_paired.py"
```

Start with an empty run directory. The freeze command writes the schedule, the source and digest of each fixed program, and artifacts compiled by the repository's existing TypeScript parser. Use [the original runbook](00-runbook.md) for the input revision, model directory layout and service arguments. On the Spark, copy the fixed JSON files, `paired.py`, `tools/decoding-compiler/capture.py` and `tools/decoding-compiler/observatory.py` into the dedicated working directory alongside the current CUDA executable. Provide `dc11-questions.jsonl` and `dc11-weights.txt`, containing the public questions and the operator's weight, draft and tokenizer identity list respectively.

Use a single-slot, greedy server on port 18764 with context 4096, prefill chunk 512 and private socket `private/operator11.sock`. The operator registry must be empty. Execute the client in a separate tmux session. The client keeps a single HTTP request in flight.

```sh
python3 -B paired.py probe
```

This collects 52 measured probes, covering each of 26 questions at both caps. Prime each measured request immediately with the same policy. Replacing both revisions between prime and measurement discards their instrumentation counters while preserving the server's prefix cache. The client saves actual cache hits, completion metadata and timings. It validates revision identity, queue accounting, token order, round advancement and the position and width of each expert record. The prompt text stays outside the results. Token IDs can reconstruct public model outputs, so use this trusted diagnostic only on the declared public workload.

Copy `probes.jsonl` and `probe-manifest.json` back to the frozen directory on the authoring host. Run the following from the repository root.

```sh
python3 -B "$ticket/paired.py" fit "$run"
```

Keep `fit.json` on the authoring host. Copy `fit-programs.json` and the new `dc11-{lookahead,no-route,route,shuffled}.json` artifacts into the Spark working directory. Use the same model, driver, binary and operator settings. Each new phase opens fresh files exclusively. Archive failed attempts before rerunning.

```sh
python3 -B paired.py evaluate
```

Copy `evaluations.jsonl` and `evaluate-manifest.json` back to the run directory. Reduce from the repository root.

```sh
python3 -B "$ticket/paired.py" report "$run" \
  > "$run/report.json"
```

## Interpret the policies

The schedule rotates the initial arm by question and then runs the same question in reverse order. Every arm includes the same per-request recorder. Time for attaching the program, replacing the priming revision and draining the queue falls outside the measured HTTP interval.

| Arm | Measured intervention |
| --- | --- |
| plain | Ordinary proposer |
| base | Native DFlash2, recorder only |
| compiled | Select the generated Rust plan through the loaded selector |
| loaded and emit | Evaluate the native rule without and with a diagnostic event |
| four through sixteen | Largest available menu entry within a fixed cap |
| confidence | Original accumulated confidence score |
| lookahead | Cutoff on the minimum confidence of the first four proposals |
| no-route | Fitted decision from confidence, recent matches, position and previous shape |
| route | Same fit with the preceding launch's distinct expert count |
| shuffled | Same live fields with the training feature reassigned inside matched strata |

The lookahead condition is a block adaptation. It can save verification work but all seven proposals already exist at the decision. [Mamou and colleagues](https://proceedings.mlr.press/v262/mamou24a.html) study stopping a sequential proposer. A speedup in this experiment cannot establish the savings from avoiding further proposal calls. Likewise, the marginal-cost predictor examines linear prefixes. [EcoSpec](https://arxiv.org/html/2607.12696v1) considers a draft tree whose alternatives have different scheduling costs.

## Derive the label and score

Pair probe rounds by question, position, effective widths four and eight, availability of the unextended block and equality of every delivered ID through the anchor. Count differences in current confidence and the expert footprint of the first four rows. Equal token prefixes need not imply equal numerical state. Both observed histories contribute a feature view of the same paired outcome. These two views are dependent. The estimator reports the number of paired rounds explicitly.

Let Y be visible outputs from the round, truncated at actual publication, and T its recorded duration in microseconds. Fit least-squares predictors of `Y8 - Y4` and `T8 - T4` on the tuning views. The ordinary four-row tuning rate `v = sum(Y4) / sum(T4)` converts micros into output counts. Choose eight when the predicted value of `(Y8 - Y4) - v * (T8 - T4)` is positive. This linear comparison uses the observed baseline rate in place of a per-step estimate of that rate. It fits the verified arithmetic instruction set and keeps exactly the same decision rule across feature sets. The full HTTP run measures the cost of collecting those features. Extended ready blocks use the same preference for sixteen and twelve in every fitted arm.

The no-route program stores the clamped previous width in request-local state at `round_end`. The route variant also consumes the preceding distinct-expert count. For the shuffled training control, permute that count only within a previous-width and context chunk, using the server's 512-row chunk and the existing seed 42. All trials have one slot. During live inference both programs use the real preceding dispatch. This tests whether the association in the training data matters. It preserves acquisition cost and avoids any need for a future observation at runtime.

The retrospective oracle can access the final expert footprint of the eight-row verification. The absolute predictor uses `distinct8`. The marginal predictor uses `distinct8 - distinct4` from that same launch. Each token routes to eight distinct experts. At widths up to eight, no expert receives more than eight assignments, so every touched expert occupies one eight-row group. This is why groups supply no independent predictor here. The retrospective scores use paired round timings on held-out states. They cannot predict how a changed controller would alter the set of visited states.

## Read the report

- The HTTP numerator comes from server usage and the denominator covers the streaming request through the final response. The service rate counts sends and uses request lifetime. The separate decode rate spans the first through last sends and excludes the first token.
- Compute the callback p95 from adjacent server sends within each request. Client timing measures nonempty text chunks. Both are in milliseconds. A missing or zero denominator leaves the ratio undefined.
- Each relative result lists the estimate and the bounds of a 95% percentile interval in percent. Draw whole families with replacement and keep both passes and every policy together. With a tail probability of 0.025, 3,900 bootstrap replicates limit the binomial Monte Carlo standard deviation of the tail probability to one tenth of that tail. The seed is the frozen workload seed.
- The route and shuffled arms use no-route as reference. The remaining arms use base. `time` is the change in HTTP duration. `different_widths` compares the ordered position, requested and actual width with base. The report retains every divergent request in its denominator, the first differing token, and warnings for cache or priming disagreement.
- Only an E1-qualified backend with matching outputs should be considered for adoption. Under the proposal, equivalent-policy time overhead must stay below 1%, adaptive gain must reach 5%, and adding route information must contribute 3% while callback p95 increases by at most 5% in each primary workload. The aggregate diagnostic here cannot establish every condition.
